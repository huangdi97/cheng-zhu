"""简历检索化：简历进 KB 索引 + FTS 可检索 + 幂等/清空语义。"""
from __future__ import annotations

from services.kb import resume as resume_mod
from services.kb.store import KBStore


def _store(tmp_path) -> KBStore:
    store = KBStore(str(tmp_path / "kb.sqlite"))
    store.init_schema()
    return store


def test_sections_split_on_markdown_headings():
    secs = resume_mod.sections_from_text(
        "# 项目经历\n订单系统用 Kafka 削峰，QPS 从 800 提升到 5000\n\n# 技能\nPython / Go"
    )
    assert [s.section_path for s in secs] == ["简历/项目经历", "简历/技能"]
    assert "Kafka" in secs[0].text


def test_sync_indexes_resume_into_fts_and_is_idempotent(tmp_path):
    store = _store(tmp_path)
    text = "# 项目经历\n订单系统用 Kafka 削峰，QPS 从 800 提升到 5000。"

    first = resume_mod.sync_if_changed(text, store=store, kb_dir=str(tmp_path))
    assert first["status"] == "indexed"
    assert first["chunks"] >= 1
    assert any(d["path"] == resume_mod.RESUME_DOC_PATH for d in store.list_docs())

    hits = store.fts_search('"Kafka"', limit=5)
    assert hits, "简历切片应进入 FTS 索引"
    assert hits[0]["path"] == resume_mod.RESUME_DOC_PATH
    assert "Kafka" in hits[0]["text"]

    again = resume_mod.sync_if_changed(text, store=store, kb_dir=str(tmp_path))
    assert again["status"] == "unchanged"
    assert again["chunks"] == first["chunks"]


def test_sync_clears_resume_when_empty(tmp_path):
    store = _store(tmp_path)
    resume_mod.sync_if_changed("订单系统用 Kafka 削峰", store=store, kb_dir=str(tmp_path))
    out = resume_mod.sync_if_changed("   ", store=store, kb_dir=str(tmp_path))
    assert out == {"status": "empty", "chunks": 0}
    assert not any(d["path"] == resume_mod.RESUME_DOC_PATH for d in store.list_docs())
    assert store.fts_search('"Kafka"', limit=5) == []
