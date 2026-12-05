"""把简历当作 KB 里的一等知识源（简历检索化）。

背景：答案生成此前把简历以 `<resume_context>` 注入，但 `prompts.py` 里是
**硬截断前 1800 字符**，且是否携带由一张关键词表决定 —— 于是长简历的项目细节
根本进不了提示词，面试官换个说法问技术选型就用不上简历。

本模块让简历进入已有的 FTS5 检索池（与用户上传的 md/txt/docx/pdf 同一套索引）：
按 markdown 标题 / 空行分节切片，段落级命中后由既有检索路径 (answer_worker 的
`kb_hits`) 自然进入提示词，替换「整段硬截断」。

设计约束：
- 影子文档路径固定 ``resume:current``，不落在用户 kb 目录里（用户删文件不会误删）。
- ``sync_if_changed`` 用 sha1 比对，内容没变时零开销（每问一次调用也安全）。
- 只依赖 ``store`` / ``chunker`` 的既有能力，不改 schema。
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional

from .chunker import chunk_doc
from .types import RawDoc, RawSection

RESUME_DOC_PATH = "resume:current"
RESUME_TITLE = "简历"


def _state_file(kb_dir: Optional[str]) -> Path:
    base = Path(kb_dir) if kb_dir else Path("data/kb")
    return base / ".resume_sync.json"


def _read_state(kb_dir: Optional[str]) -> dict[str, Any]:
    try:
        return json.loads(_state_file(kb_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(kb_dir: Optional[str], payload: dict[str, Any]) -> None:
    path = _state_file(kb_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def sections_from_text(text: str) -> list[RawSection]:
    """按 markdown 标题（``#``）或空行分节；标题作为 section_path 前缀。"""
    body = (text or "").replace("\r\n", "\n").strip()
    if not body:
        return []

    sections: list[RawSection] = []
    heading = ""
    buf: list[str] = []

    def flush() -> None:
        nonlocal buf
        chunk = "\n".join(buf).strip()
        buf = []
        if chunk:
            sections.append(
                RawSection(
                    section_path=f"{RESUME_TITLE}/{heading}" if heading else RESUME_TITLE,
                    text=chunk,
                )
            )

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            flush()
            heading = stripped.lstrip("#").strip()
            continue
        if not stripped:
            flush()
            continue
        buf.append(line)
    flush()
    return sections or [RawSection(section_path=RESUME_TITLE, text=body)]


def build_doc(text: str) -> RawDoc:
    return RawDoc(
        path=RESUME_DOC_PATH,
        title=RESUME_TITLE,
        loader="resume",
        sections=sections_from_text(text),
    )


def sync_if_changed(
    text: Optional[str],
    *,
    store: Any = None,
    kb_dir: Optional[str] = None,
    max_chars: int = 800,
) -> dict[str, Any]:
    """把最新简历同步进 KB 索引；返回 ``{"status", "chunks"}``。

    ``store`` 只用于测试注入；生产走 ``indexer._get_store()`` 单例。
    ``kb_dir`` 只决定 sha1 状态文件位置。
    """
    body = (text or "").strip()
    digest = hashlib.sha1(body.encode("utf-8")).hexdigest() if body else ""
    state = _read_state(kb_dir)
    if store is None:
        from .indexer import _get_store  # 延迟导入，避免测试时触发全局 config

        store = _get_store()

    docs = {d["path"] for d in store.list_docs()}
    if not body:
        if RESUME_DOC_PATH in docs:
            store.delete_doc(RESUME_DOC_PATH)
        _write_state(kb_dir, {"sha1": "", "chunks": 0})
        return {"status": "empty", "chunks": 0}

    if state.get("sha1") == digest and RESUME_DOC_PATH in docs:
        return {"status": "unchanged", "chunks": int(state.get("chunks") or 0)}

    doc_id = store.upsert_doc(
        RESUME_DOC_PATH,
        mtime=time.time(),
        size=len(body.encode("utf-8")),
        loader="resume",
        title=RESUME_TITLE,
    )
    chunks = chunk_doc(build_doc(body), max_chars=max_chars)
    store.replace_chunks(doc_id, chunks)
    _write_state(kb_dir, {"sha1": digest, "chunks": len(chunks)})
    return {"status": "indexed", "chunks": len(chunks)}


__all__ = ["RESUME_DOC_PATH", "build_doc", "sections_from_text", "sync_if_changed"]
