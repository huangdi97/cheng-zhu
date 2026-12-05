import base64
import os
import sqlite3
import sys

import pytest

from services.privacy import at_rest, exposure


@pytest.fixture()
def data_root(tmp_path, monkeypatch):
    """Point the scan at a temp profile instead of the developer's real one."""
    from services.storage import resume_history as rh

    monkeypatch.setattr(exposure, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(rh, "DB_PATH", str(tmp_path / "resume_history.db"))
    uploads = tmp_path / "resume_uploads"
    uploads.mkdir()
    monkeypatch.setattr(rh, "_uploads_dir", lambda: str(uploads))
    return tmp_path, rh, uploads


@pytest.fixture(autouse=True)
def _clean_failure_log():
    """Protection failures are process-wide; no test may inherit another one's."""
    at_rest.reset_failures()
    yield
    at_rest.reset_failures()


@pytest.fixture()
def platform_ok(monkeypatch):
    """A machine where DPAPI exists and the disk is encrypted.

    Keeps the assertions about this profile's *data* independent of the OS the
    suite happens to run on.
    """
    monkeypatch.setattr(exposure, "_disk_encryption", lambda: {"checked": True, "protected": True, "source": "test"})
    monkeypatch.setattr(
        at_rest,
        "status",
        lambda: {
            "available": True,
            "scheme": "test",
            "magic": base64.b64encode(at_rest.MAGIC).decode("ascii"),
            "covers": ["resume uploads", "resume text columns"],
            "asset_policy": dict(at_rest.ASSET_POLICY),
            "failures": at_rest.failures(),
            "does_not_cover": [],
        },
    )


@pytest.fixture()
def envelopes(monkeypatch):
    """Deterministic envelopes: the matrix must give the same answers everywhere.

    `seal(b"text")` writes a real marker; `seal(b"locked")` is a marker that cannot
    be opened here; `seal(b"elsewhere")` is one protected by another machine.
    """

    def seal(payload: bytes) -> str:
        return base64.b64encode(at_rest.MAGIC + payload).decode("ascii")

    def verify(value, purpose="resume"):
        raw = at_rest.envelope_bytes(value)
        if raw is None or not at_rest.is_protected(raw):
            return at_rest.VERIFY_FAILED
        payload = raw[len(at_rest.MAGIC):]
        if payload == b"locked":
            return at_rest.VERIFY_FAILED
        if payload == b"elsewhere":
            return at_rest.VERIFY_UNSUPPORTED
        return at_rest.VERIFY_OK

    monkeypatch.setattr(at_rest, "verify_text", verify)
    return seal


def _insert_row(rh, summary, preview):
    with rh._conn() as conn:  # noqa: SLF001 - fixture setup
        conn.execute(
            "INSERT INTO resume_entries (original_filename, stored_basename, file_size, created_at,"
            " last_used_at, parsed_ok, preview, parse_error, resume_summary)"
            " VALUES (?, ?, 1, 0, 0, 1, ?, NULL, ?)",
            ("resume.pdf", f"{summary}-{preview}.pdf", preview, summary),
        )


# ── The defect this matrix exists for ───────────────────────────────────────
# Two columns are two payloads. The previous implementation decoded
# f"{summary}{preview}" as one base64 string, so the answer depended on how long
# the text inside happened to be: sometimes "protected", sometimes "plaintext",
# for identical protection.


def test_two_envelopes_are_counted_per_column_not_as_one_payload(data_root, platform_ok, envelopes):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, envelopes(b"summary of resume"), envelopes(b"preview text"))

    rows = exposure._resume_rows()  # noqa: SLF001

    assert rows["total"] == 1
    assert rows["protected"] == 1
    assert rows["exposed"] == 0
    assert rows["status"] == exposure.STATE_PROTECTED
    assert rows["fields"]["resume_summary"][exposure.FIELD_PROTECTED] == 1
    assert rows["fields"]["preview"][exposure.FIELD_PROTECTED] == 1


@pytest.mark.parametrize("padding", [0, 1, 2, 3, 7, 11])
def test_the_answer_does_not_depend_on_text_length(data_root, platform_ok, envelopes, padding):
    """Regression: padding used to make the joined string undecodable."""
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, envelopes(b"x" * padding), envelopes(b"y" * padding))

    rows = exposure._resume_rows()  # noqa: SLF001

    assert rows["status"] == exposure.STATE_PROTECTED
    assert rows["protected"] == 1


def test_both_columns_sealed_end_to_end_on_this_platform(data_root, platform_ok):
    """No fake envelopes: whatever the real storage layer writes must read as safe."""
    _root, rh, _uploads = data_root
    rh.init_db()
    rh.add_upload("简历：负责 RAG 检索链路，用 Redis 管理 session state。".encode(), "real.txt")

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["total"] == 1
    if at_rest.available():
        assert rows["status"] == exposure.STATE_PROTECTED
        assert rows["exposed"] == 0
        assert result["verdict"] == exposure.STATE_PROTECTED
    else:
        assert rows["status"] == exposure.STATE_EXPOSED
        assert result["verdict"] == exposure.STATE_EXPOSED


def test_only_summary_protected_is_named_as_partial(data_root, platform_ok, envelopes):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, envelopes(b"summary"), "明文预览")

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["exposed"] == 1
    assert rows["protected"] == 0
    assert rows["fields"]["resume_summary"][exposure.FIELD_PROTECTED] == 1
    assert rows["fields"]["preview"][exposure.FIELD_PLAINTEXT] == 1
    assert result["verdict"] == exposure.STATE_EXPOSED
    assert any("明文" in gap for gap in result["gaps"])


def test_only_preview_protected_is_named_as_partial(data_root, platform_ok, envelopes):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, "明文全文", envelopes(b"preview"))

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["exposed"] == 1
    assert rows["fields"]["resume_summary"][exposure.FIELD_PLAINTEXT] == 1
    assert rows["fields"]["preview"][exposure.FIELD_PROTECTED] == 1
    assert result["verdict"] == exposure.STATE_EXPOSED


def test_both_columns_plaintext_is_exposed(data_root, platform_ok):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, "明文全文", "明文预览")

    rows = exposure._resume_rows()  # noqa: SLF001

    assert rows["status"] == exposure.STATE_EXPOSED
    assert rows["exposed"] == 1
    assert rows["protected"] == 0


def test_empty_columns_are_not_an_exposure_and_not_a_pass(data_root, platform_ok):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, None, None)

    rows = exposure._resume_rows()  # noqa: SLF001

    assert rows["total"] == 1
    assert rows["empty"] == 1
    assert rows["exposed"] == 0
    assert rows["protected"] == 0
    assert rows["status"] == exposure.STATE_PROTECTED


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, exposure.FIELD_EMPTY),
        ("", exposure.FIELD_EMPTY),
        (b"\xff", exposure.FIELD_UNREADABLE),
        ("明文简历", exposure.FIELD_PLAINTEXT),
        # Valid base64, but not our envelope: still readable text.
        (base64.b64encode(b"just base64 text").decode(), exposure.FIELD_PLAINTEXT),
        # Damaged envelope: the marker prefix is there, the payload is gone.
        (at_rest.ENVELOPE_PREFIX + "####", exposure.FIELD_DAMAGED),
    ],
)
def test_single_column_classification(value, expected, envelopes):
    assert exposure._classify_field(value) == expected  # noqa: SLF001


def test_damaged_envelope_is_neither_clean_nor_plaintext(data_root, platform_ok, envelopes):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, at_rest.ENVELOPE_PREFIX + "###", envelopes(b"preview"))

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["fields"]["resume_summary"][exposure.FIELD_DAMAGED] == 1
    assert rows["damaged"] == 1
    assert result["verdict"] == exposure.STATE_EXPOSED
    assert any("无法解密" in gap for gap in result["gaps"])


def test_marker_that_cannot_be_opened_is_reported_as_such(data_root, platform_ok, envelopes):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, envelopes(b"locked"), envelopes(b"locked"))

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["fields"]["resume_summary"][exposure.FIELD_UNDECRYPTABLE] == 1
    assert rows["fields"]["preview"][exposure.FIELD_UNDECRYPTABLE] == 1
    assert rows["damaged"] == 1
    assert rows["protected"] == 0
    assert result["verdict"] == exposure.STATE_EXPOSED
    assert any("无法解密" in gap for gap in result["gaps"])


def test_envelope_from_another_machine_is_unknown_not_clean(data_root, platform_ok, envelopes):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, envelopes(b"elsewhere"), envelopes(b"elsewhere"))

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["fields"]["resume_summary"][exposure.FIELD_UNVERIFIABLE] == 1
    assert rows["unverified"] == 1
    assert rows["protected"] == 0
    # Not a gap (nothing is readable in plaintext) but not a pass either.
    assert result["verdict"] == exposure.STATE_UNKNOWN
    assert any("无法验证" in note for note in result["unknowns"])


def test_historical_plaintext_still_reads_and_is_still_flagged(data_root, platform_ok):
    """Plaintext written by an older build must stay usable and stay visible."""
    _root, rh, _uploads = data_root
    rh.init_db()
    marker = "老版本明文简历-AI平台"
    with rh._conn() as conn:  # noqa: SLF001 - fixture setup
        conn.execute(
            "INSERT INTO resume_entries (original_filename, stored_basename, file_size, created_at,"
            " last_used_at, parsed_ok, preview, parse_error, resume_summary)"
            " VALUES ('old.pdf', 'old.pdf', 1, 0, 0, 1, '明文预览', NULL, ?)",
            (marker,),
        )

    assert marker in (rh.get_entry_detail(1).get("summary") or "")
    rows = exposure._resume_rows()  # noqa: SLF001
    assert rows["exposed"] == 1


def test_missing_database_is_not_clean_and_not_zero_rows_of_proof(data_root, platform_ok):
    _root, rh, _uploads = data_root
    rh.init_db()
    rh.DB_PATH = str(_root / "absent.db")

    rows = exposure._resume_rows()  # noqa: SLF001

    assert rows["db_present"] is False
    assert rows["status"] == exposure.STATE_NOT_PRESENT
    assert rows["total"] == 0
    assert rows["note"]


def test_unreadable_database_is_unknown_not_clean(data_root, platform_ok):
    root, rh, _uploads = data_root
    rh.init_db()
    # A file that exists but is not a database: "unreachable", not "empty".
    bad = root / "resume_history.db"
    bad.write_bytes(b"this is not sqlite")
    rh.DB_PATH = str(bad)

    rows = exposure._resume_rows()  # noqa: SLF001
    result = exposure.scan()

    assert rows["db_present"] is True
    assert rows["db_readable"] is False
    assert rows["status"] == exposure.STATE_UNREADABLE
    assert result["verdict"] != exposure.STATE_PROTECTED
    assert any("无法读取简历历史库" in note for note in result["unknowns"])


def test_database_without_text_columns_is_unknown(data_root, platform_ok):
    root, rh, _uploads = data_root
    path = root / "resume_history.db"
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE resume_entries (id INTEGER PRIMARY KEY, original_filename TEXT)")
        conn.commit()
    finally:
        conn.close()
    rh.DB_PATH = str(path)

    rows = exposure._resume_rows()  # noqa: SLF001

    assert rows["status"] == exposure.STATE_UNKNOWN
    assert rows["note"]


def test_unreadable_upload_file_is_not_counted_as_protected(data_root, platform_ok, monkeypatch):
    _root, rh, uploads = data_root
    rh.init_db()
    (uploads / "locked.pdf").write_bytes(b"%PDF-1.4 plain text resume")
    real_open = open

    def deny(path, *args, **kwargs):
        if str(path).endswith("locked.pdf"):
            raise PermissionError("locked")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", deny)

    uploads_report = exposure._uploads()  # noqa: SLF001
    result = exposure.scan()
    assert uploads_report["total"] == 1
    assert uploads_report["protected"] == 0
    assert uploads_report["plaintext"] == 0
    assert uploads_report["unreadable"] == 1
    assert any("无法读取" in note for note in result["unknowns"])


# ── Top-level verdict ───────────────────────────────────────────────────────


def test_scan_reports_clean_profile(data_root, platform_ok):
    root, rh, uploads = data_root
    rh.init_db()
    rh.add_upload("简历：RAG 检索链路，Redis session state。".encode(), "clean.txt")
    (root / "product.db").write_bytes(b"SQLite format 3\x00")

    result = exposure.scan()

    assert result["databases"]["files"][0]["name"] == "product.db"
    assert result["resume_uploads"]["total"] == 1
    if at_rest.available():
        assert result["resume_uploads"]["protected"] == 1
        assert result["resume_uploads"]["plaintext"] == 0
        assert result["resume_rows"]["protected"] == result["resume_rows"]["total"]
        assert result["verdict"] == exposure.STATE_PROTECTED
        assert result["gaps"] == []
        assert result["unknowns"] == []
    else:
        assert result["resume_uploads"]["plaintext"] == 1
        assert result["verdict"] == exposure.STATE_EXPOSED
        assert any("未加密" in gap for gap in result["gaps"])


def test_scan_calls_out_plaintext_rows(data_root, platform_ok):
    _root, rh, _uploads = data_root
    rh.init_db()
    _insert_row(rh, "明文全文", "明文预览")

    result = exposure.scan()

    assert result["resume_rows"]["total"] == 1
    assert result["resume_rows"]["protected"] == 0
    assert any("简历文本" in gap for gap in result["gaps"])
    assert result["verdict"] == exposure.STATE_EXPOSED


def test_undetermined_disk_encryption_is_not_a_pass(data_root, monkeypatch):
    _root, rh, _uploads = data_root
    rh.init_db()
    monkeypatch.setattr(
        exposure,
        "_disk_encryption",
        lambda: {"checked": True, "protected": None, "source": "test", "note": "未实现"},
    )

    result = exposure.scan()

    # None means "unknown": it must not be reported as a gap, and it must not be
    # reported as protection either.
    assert result["disk_encryption"]["protected"] is None
    assert not any("磁盘" in gap for gap in result["gaps"])
    assert any("磁盘" in note for note in result["unknowns"])
    assert result["verdict"] != exposure.STATE_PROTECTED


def test_undetermined_encryption_is_reported_as_unknown(data_root, platform_ok, monkeypatch):
    _root, rh, _uploads = data_root
    rh.init_db()
    monkeypatch.setattr(
        exposure,
        "_disk_encryption",
        lambda: {"checked": True, "protected": None, "source": "test"},
    )

    result = exposure.scan()

    assert result["gaps"] == []
    assert result["verdict"] == exposure.STATE_UNKNOWN


def test_protection_failures_in_this_process_are_not_silent(data_root, platform_ok, monkeypatch):
    _root, rh, _uploads = data_root
    rh.init_db()

    def boom(fn, data, entropy):
        raise RuntimeError("DPAPI unavailable")

    monkeypatch.setattr(at_rest, "_call", boom, raising=False)
    monkeypatch.setattr(at_rest, "available", lambda: True)

    outcome = at_rest.protect_text_outcome("秘密简历")
    result = exposure.scan()

    assert outcome.status == at_rest.FAILED
    assert outcome.text == "秘密简历"
    assert at_rest.failures()["count"] == 1
    assert any("加密失败" in gap for gap in result["gaps"])


# ── Parsers ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text,expected",
    [
        ("BitLocker Drive Encryption: Protection On", True),
        ("Protection Status: Protection Off", False),
        ("", None),
    ],
)
def test_bitlocker_parser(monkeypatch, text, expected):
    monkeypatch.setattr(exposure, "_run", lambda *a, **k: text or None)
    assert exposure._bitlocker()["protected"] is expected  # noqa: SLF001


@pytest.mark.skipif(sys.platform != "win32", reason="volume roots are a Windows path shape")
def test_bitlocker_asks_about_the_volume_that_holds_the_data(monkeypatch, tmp_path):
    """The data directory is not always on the system drive."""
    calls = []
    monkeypatch.setattr(exposure, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(exposure, "_run", lambda cmd, **k: calls.append(cmd) or None)
    monkeypatch.setattr(exposure, "_volume_root", lambda path: "D:\\")

    exposure._bitlocker()  # noqa: SLF001

    assert calls == [["manage-bde", "-status", "D:\\"]]


def test_volume_root_follows_the_data_directory(monkeypatch):
    # The drive comes from the data path; the separator is the platform's, so the
    # expectation follows os.sep instead of hard-coding a Windows backslash.
    monkeypatch.setattr(exposure.os.path, "splitdrive", lambda p: ("Z:", "\\data"))
    assert exposure._volume_root(r"Z:\data") == "Z:" + os.sep


def test_filevault_parser(monkeypatch):
    monkeypatch.setattr(exposure, "_run", lambda *a, **k: "FileVault is On.")
    assert exposure._filevault()["protected"] is True  # noqa: SLF001


def test_endpoint_returns_the_report(data_root, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    root, rh, _uploads = data_root
    rh.init_db()
    monkeypatch.setattr(
        exposure,
        "_disk_encryption",
        lambda: {"checked": True, "protected": None, "source": "test"},
    )
    app = importlib.import_module("main").app

    response = TestClient(app).get("/api/privacy/exposure")

    assert response.status_code == 200
    body = response.json()
    assert body["data_dir"] == str(root)
    assert set(body) >= {"gaps", "unknowns", "verdict", "resume_uploads", "resume_rows", "disk_encryption"}
