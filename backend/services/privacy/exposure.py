"""What is actually readable on this machine, right now.

The privacy copy tells users what to expect; this endpoint answers the question
directly from the filesystem instead of from intent: which stores hold data, which
of them are protected, and whether the disk itself is encrypted.

It is deliberately a *report*, not a promise. Every field says where its answer came
from, and `None` means "could not determine here" rather than "fine". A store whose
state is unknown is reported as unknown: it is never folded into "clean", and it is
never folded into a plaintext count either.

Each stored column is classified on its own. Two columns are two envelopes; joining
them and decoding the join would make the answer depend on the length of the text
inside, which is exactly the kind of report no one can act on.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from typing import Any, Optional

from services.privacy import at_rest
from services.storage.paths import data_dir

_UPLOAD_DIR = "resume_uploads"
_TEXT_FIELDS = ("resume_summary", "preview")

# Per-column classification. "unknown" is never folded into "fine".
FIELD_EMPTY = "empty"
FIELD_PROTECTED = "protected"
FIELD_UNVERIFIABLE = "protected_unverifiable"
FIELD_UNDECRYPTABLE = "undecryptable"
FIELD_DAMAGED = "damaged"
FIELD_PLAINTEXT = "plaintext"
FIELD_UNREADABLE = "unreadable"

# Row states, in the order they are decided.
ROW_EMPTY = "empty"
ROW_EXPOSED = "exposed"
ROW_PROTECTED = "protected"
ROW_UNVERIFIED = "unverified"
ROW_DAMAGED = "damaged"

# Aggregate states.
STATE_PROTECTED = "PROTECTED"
STATE_PARTIAL = "PARTIAL"
STATE_EXPOSED = "EXPOSED"
STATE_UNKNOWN = "UNKNOWN"
STATE_EMPTY = "EMPTY"
STATE_NOT_PRESENT = "NOT_PRESENT"
STATE_UNREADABLE = "UNREADABLE"


# ── Disk ─────────────────────────────────────────────────────────────────────


def _disk_encryption() -> dict[str, Any]:
    """Best effort per platform; `protected: null` means undetermined."""
    if sys.platform == "win32":
        return _bitlocker()
    if sys.platform == "darwin":
        return _filevault()
    return {"checked": False, "protected": None, "source": None, "note": "此平台未实现检测"}


def _volume_root(path: str) -> str:
    """The volume that actually holds the data — not a guess at the system drive."""
    try:
        drive, _rest = os.path.splitdrive(os.path.abspath(path))
    except Exception:  # noqa: BLE001 - a report must never fail on a path
        drive = ""
    if drive:
        return drive + os.sep
    return os.sep


def _run(cmd: list[str], timeout: float = 8.0) -> Optional[str]:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except Exception:  # noqa: BLE001 - detection must never fail the request
        return None
    text = (out.stdout or "") + (out.stderr or "")
    return text or None


def _bitlocker() -> dict[str, Any]:
    # The data directory can live on any volume; asking about C: would answer a
    # question nobody asked.
    volume = _volume_root(data_dir())
    text = _run(["manage-bde", "-status", volume])
    base = {"source": "bitlocker", "volume": volume}
    if not text:
        return {**base, "checked": True, "protected": None, "note": "无法读取 BitLocker 状态"}
    lowered = text.lower()
    if "protection on" in lowered or "保护已打开" in text or "保护状态: 已打开" in text:
        return {**base, "checked": True, "protected": True}
    if "protection off" in lowered or "保护已关闭" in text:
        return {**base, "checked": True, "protected": False}
    return {**base, "checked": True, "protected": None, "note": "输出无法解析"}


def _filevault() -> dict[str, Any]:
    text = _run(["fdesetup", "status"])
    if not text:
        return {"checked": True, "protected": None, "source": "filevault", "note": "无法读取 FileVault 状态"}
    if "FileVault is On" in text:
        return {"checked": True, "protected": True, "source": "filevault"}
    if "FileVault is Off" in text:
        return {"checked": True, "protected": False, "source": "filevault"}
    return {"checked": True, "protected": None, "source": "filevault", "note": "输出无法解析"}


# ── Resume documents on disk ─────────────────────────────────────────────────


def _uploads() -> dict[str, Any]:
    directory = os.path.join(data_dir(), _UPLOAD_DIR)
    report = {
        "total": 0,
        "protected": 0,
        "plaintext": 0,
        "unreadable": 0,
        "status": "missing",
        "directory": directory,
        "note": None,
    }
    try:
        names = os.listdir(directory)
        report["status"] = "ok"
    except FileNotFoundError:
        report["note"] = "本机还没有上传过简历文件"
        return report
    except OSError as exc:
        report["status"] = "unreadable"
        report["note"] = f"无法列出目录：{type(exc).__name__}"
        return report

    for name in names:
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        report["total"] += 1
        try:
            with open(path, "rb") as handle:
                if at_rest.is_protected(handle.read(len(at_rest.MAGIC))):
                    report["protected"] += 1
                else:
                    report["plaintext"] += 1
        except OSError:
            # Counted as neither protected nor plaintext: we could not read it.
            report["unreadable"] += 1
    return report


# ── Resume text columns ──────────────────────────────────────────────────────


def _classify_field(value: Any) -> str:
    """One column, one answer."""
    if value is None:
        return FIELD_EMPTY
    if not isinstance(value, str):
        return FIELD_UNREADABLE
    if value == "":
        return FIELD_EMPTY
    if at_rest.looks_protected_text(value):
        verdict = at_rest.verify_text(value)
        if verdict == at_rest.VERIFY_OK:
            return FIELD_PROTECTED
        if verdict == at_rest.VERIFY_UNSUPPORTED:
            # Marker is there but this machine cannot prove it opens: not "safe",
            # not "plaintext" either.
            return FIELD_UNVERIFIABLE
        return FIELD_UNDECRYPTABLE
    if at_rest.looks_damaged_text(value):
        return FIELD_DAMAGED
    return FIELD_PLAINTEXT


def _row_state(fields: dict[str, str]) -> str:
    values = [v for v in fields.values() if v != FIELD_EMPTY]
    if not values:
        return ROW_EMPTY
    if FIELD_PLAINTEXT in values:
        return ROW_EXPOSED
    if all(v == FIELD_PROTECTED for v in values):
        return ROW_PROTECTED
    if all(v in (FIELD_PROTECTED, FIELD_UNVERIFIABLE) for v in values):
        return ROW_UNVERIFIED
    return ROW_DAMAGED


def _empty_field_counts() -> dict[str, int]:
    return {
        FIELD_EMPTY: 0,
        FIELD_PROTECTED: 0,
        FIELD_UNVERIFIABLE: 0,
        FIELD_UNDECRYPTABLE: 0,
        FIELD_DAMAGED: 0,
        FIELD_PLAINTEXT: 0,
        FIELD_UNREADABLE: 0,
    }


def _resume_rows() -> dict[str, Any]:
    """Per-field protection status for every stored resume, and the reasons why."""
    from services.storage import resume_history as rh

    path = str(getattr(rh, "DB_PATH", ""))
    report: dict[str, Any] = {
        "db_path": path,
        "db_present": False,
        "db_readable": False,
        "total": 0,
        "protected": 0,
        "partial": 0,
        "exposed": 0,
        "unverified": 0,
        "damaged": 0,
        "empty": 0,
        "fields": {name: _empty_field_counts() for name in _TEXT_FIELDS},
        "status": STATE_UNKNOWN,
        "note": None,
    }

    try:
        report["db_present"] = os.path.isfile(path)
    except OSError:
        report["db_present"] = False
    if not report["db_present"]:
        # "There is no such database" and "I cannot reach the database" are
        # different answers and must not collapse into "0 plaintext rows".
        report["status"] = STATE_NOT_PRESENT
        report["note"] = "本机还没有简历历史库，尚无可报告的简历文本"
        return report

    try:
        conn = sqlite3.connect(path)
        try:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(resume_entries)").fetchall()}
            selected = [name for name in _TEXT_FIELDS if name in columns]
            if not selected:
                report["db_readable"] = True
                report["status"] = STATE_UNKNOWN
                report["note"] = "数据库中没有可识别的简历文本列"
                return report
            rows = conn.execute(f"SELECT {', '.join(selected)} FROM resume_entries").fetchall()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - unreadable is a finding, not a crash
        report["status"] = STATE_UNREADABLE
        report["note"] = f"无法读取简历历史库：{type(exc).__name__}"
        return report

    report["db_readable"] = True
    for row in rows:
        fields = {name: FIELD_EMPTY for name in _TEXT_FIELDS}
        for index, name in enumerate(selected):
            fields[name] = _classify_field(row[index])
        for name, verdict in fields.items():
            report["fields"][name][verdict] += 1
        report["total"] += 1
        report[_row_state(fields)] += 1

    if report["total"] == 0:
        report["status"] = STATE_EMPTY
        return report
    if report["exposed"] == report["total"]:
        report["status"] = STATE_EXPOSED
    elif report["exposed"]:
        report["status"] = STATE_PARTIAL
    elif report["damaged"] or report["unverified"]:
        report["status"] = STATE_PARTIAL
    else:
        report["status"] = STATE_PROTECTED
    return report


# ── Other stores ─────────────────────────────────────────────────────────────


def _databases() -> dict[str, Any]:
    """Database files in the data directory, with the failure mode kept visible.

    WAL/SHM files are pages of the same database: they inherit its protection, and
    they are listed so the size of what is on disk is not understated.
    """
    directory = data_dir()
    report: dict[str, Any] = {"status": "ok", "files": [], "note": None}
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        report["status"] = "missing"
        report["note"] = "数据目录尚不存在"
        return report
    except OSError as exc:
        report["status"] = "unreadable"
        report["note"] = f"无法列出数据目录：{type(exc).__name__}"
        return report

    for name in names:
        if not name.endswith(".db"):
            continue
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        entry: dict[str, Any] = {"name": name}
        try:
            entry["bytes"] = os.path.getsize(path)
        except OSError:
            entry["bytes"] = None
        for suffix, key in (("-wal", "wal_bytes"), ("-shm", "shm_bytes")):
            try:
                entry[key] = os.path.getsize(path + suffix)
            except OSError:
                entry[key] = 0
        report["files"].append(entry)
    return report


# ── Report ───────────────────────────────────────────────────────────────────


def scan() -> dict[str, Any]:
    uploads = _uploads()
    rows = _resume_rows()
    encryption = _disk_encryption()
    databases = _databases()
    at_rest_status = at_rest.status()

    gaps: list[str] = []
    unknowns: list[str] = []

    if uploads["plaintext"]:
        gaps.append(f"{uploads['plaintext']} 个简历原件未加密")
    if uploads["unreadable"]:
        unknowns.append(f"{uploads['unreadable']} 个简历原件无法读取，未计入统计")
    if uploads["status"] == "unreadable":
        unknowns.append(uploads["note"] or "无法读取简历上传目录")

    if rows["exposed"]:
        gaps.append(f"{rows['exposed']} 条简历文本仍为明文")
    if rows["partial"]:
        gaps.append(f"{rows['partial']} 条简历文本只有部分字段受保护")
    if rows["damaged"]:
        gaps.append(f"{rows['damaged']} 条简历文本带有加密标记但无法解密，可能无法打开")
    if rows["status"] == STATE_UNREADABLE:
        unknowns.append(rows["note"] or "无法读取简历历史库，保护状态未知")
    if rows["unverified"]:
        unknowns.append(f"{rows['unverified']} 条简历文本已加密，但当前平台无法验证可解密")

    if encryption["protected"] is False:
        gaps.append("磁盘未开启加密")
    elif encryption["protected"] is None:
        unknowns.append("无法确定磁盘加密状态")
    if not at_rest_status["available"]:
        gaps.append(f"当前平台没有静态加密实现（{sys.platform}）")
    if at_rest_status.get("failures", {}).get("count"):
        gaps.append(f"本次运行中有 {at_rest_status['failures']['count']} 次加密失败，相关写入留在明文")

    if databases["status"] in ("unreadable", "missing"):
        unknowns.append(databases["note"] or "无法列出数据目录")

    if gaps:
        verdict = STATE_EXPOSED
    elif unknowns:
        verdict = STATE_UNKNOWN
    else:
        verdict = STATE_PROTECTED

    return {
        "data_dir": data_dir(),
        "platform": sys.platform,
        "at_rest": at_rest_status,
        "databases": databases,
        "resume_uploads": uploads,
        "resume_rows": rows,
        "disk_encryption": encryption,
        "gaps": gaps,
        "unknowns": unknowns,
        "verdict": verdict,
    }
