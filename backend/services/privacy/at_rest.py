"""At-rest protection for the documents a user would least want copied.

Windows uses DPAPI (`CryptProtectData`): the key is the current Windows user's
credential, so a blob copied to another account, another machine or a backup cannot
be turned back into the document. That is the threat this closes — a resume sitting
readable in a synced folder, a copied profile, an uploaded support bundle.

It is explicitly **not** a replacement for disk encryption and does not stop a
process already running as the same user: that process can call
`CryptUnprotectData` too. Other platforms have no implementation here; `protect()`
returns `None`, callers keep the original bytes, and `status()` says "unsupported"
instead of pretending the feature exists.

Format: `MAGIC` + DPAPI blob. `unprotect()` leaves anything without the magic
untouched, so plaintext written by an older build still reads correctly and a
partially migrated directory stays usable.

One stored column is one envelope. Two columns are two envelopes; they are never
concatenated, because base64 padding does not survive concatenation and the
boundary between them is not recoverable afterwards.
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import hashlib
import sys
import threading
from dataclasses import dataclass
from typing import Any, Optional

MAGIC = b"CZHDPAPI1\n"

_CRYPTPROTECT_UI_FORBIDDEN = 0x1

# Outcomes of one protection attempt. A caller can distinguish "nothing to do",
# "this platform cannot", "it worked" and "it failed" — silence is not success.
PROTECTED = "PROTECTED"
UNSUPPORTED = "UNSUPPORTED"
FAILED = "FAILED"
EMPTY = "EMPTY"

# Which asset classes this module covers, and how strictly. Anything absent from
# this map is NOT covered: the audit layer reads this instead of a prose promise.
REQUIRED_PROTECTION = "REQUIRED_PROTECTION"
BEST_EFFORT_PROTECTION = "BEST_EFFORT_PROTECTION"

ASSET_POLICY = {
    "resume uploads": REQUIRED_PROTECTION,
    "resume text columns": REQUIRED_PROTECTION,
}

VERIFY_OK = "ok"
VERIFY_FAILED = "failed"
VERIFY_UNSUPPORTED = "unsupported"

ENVELOPE_PREFIX = base64.b64encode(MAGIC).decode("ascii")[:12]

_failure_lock = threading.Lock()
_failure_reasons: dict[str, int] = {}
_last_failure: Optional[str] = None


class AtRestError(RuntimeError):
    """Raised when a protected blob cannot be unwrapped."""


@dataclass(frozen=True)
class Protection:
    """Outcome of one protection attempt: never a bool, never a guess."""

    status: str
    data: Optional[bytes] = None
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.status == PROTECTED


@dataclass(frozen=True)
class TextProtection:
    """Outcome of protecting one SQLite text column."""

    status: str
    text: str
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.status == PROTECTED


def is_protected(data: bytes) -> bool:
    return bool(data) and data.startswith(MAGIC)


def available() -> bool:
    return sys.platform == "win32"


def _entropy(purpose: str) -> bytes:
    return hashlib.sha256(("chengzhu:" + purpose).encode("utf-8")).digest()


if sys.platform == "win32":  # pragma: no cover - exercised on Windows only

    class _BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    def _blob(data: bytes) -> "_BLOB":
        buffer = ctypes.create_string_buffer(data, len(data))
        return _BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))

    def _call(fn, data: bytes, entropy: bytes) -> bytes:
        src = _blob(data)
        ent = _blob(entropy)
        out = _BLOB()
        ok = fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out))
        if not ok:
            raise AtRestError(f"DPAPI call failed: {ctypes.GetLastError()}")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)


def _record_failure(reason: str) -> None:
    """Remember that a write we wanted to protect went out unprotected."""
    global _last_failure
    with _failure_lock:
        _failure_reasons[reason] = _failure_reasons.get(reason, 0) + 1
        _last_failure = reason


def failures() -> dict[str, Any]:
    """Protection attempts that did not succeed in this process."""
    with _failure_lock:
        return {
            "count": sum(_failure_reasons.values()),
            "reasons": dict(_failure_reasons),
            "last": _last_failure,
        }


def reset_failures() -> None:
    global _last_failure
    with _failure_lock:
        _failure_reasons.clear()
        _last_failure = None


def protect_outcome(data: bytes, purpose: str = "resume") -> Protection:
    """Protect bytes and say what happened, including when it did not work."""
    if not data:
        return Protection(EMPTY)
    if not available():
        return Protection(UNSUPPORTED)
    try:
        blob = _call(ctypes.windll.crypt32.CryptProtectData, data, _entropy(purpose))
    except Exception as exc:  # noqa: BLE001 - a failed protect is reported, never faked
        reason = f"{type(exc).__name__}: {exc}"
        _record_failure(reason)
        return Protection(FAILED, None, reason)
    return Protection(PROTECTED, MAGIC + blob)


def protect(data: bytes, purpose: str = "resume") -> Optional[bytes]:
    """Return MAGIC + protected bytes, or None when this platform cannot protect."""
    return protect_outcome(data, purpose).data


def unprotect(data: bytes, purpose: str = "resume") -> bytes:
    """Return the original bytes. Plaintext input is returned unchanged."""
    if not is_protected(data):
        return data
    if not available():
        raise AtRestError("protected payload on a platform without DPAPI")
    blob = data[len(MAGIC):]
    return _call(ctypes.windll.crypt32.CryptUnprotectData, blob, _entropy(purpose))


def protect_text_outcome(value: str, purpose: str = "resume") -> TextProtection:
    """Protect one text column and keep the outcome visible to the caller."""
    if not value:
        return TextProtection(EMPTY, value)
    outcome = protect_outcome(value.encode("utf-8"), purpose)
    if outcome.status != PROTECTED or outcome.data is None:
        return TextProtection(outcome.status, value, outcome.error)
    return TextProtection(PROTECTED, base64.b64encode(outcome.data).decode("ascii"))


def protect_text(value: str, purpose: str = "resume") -> str:
    """Protect a SQLite text column. Returns the value unchanged when it cannot."""
    return protect_text_outcome(value, purpose).text


def unprotect_text(value: str, purpose: str = "resume") -> str:
    """Inverse of protect_text; tolerates plaintext written by an older build."""
    if not value:
        return value
    raw = envelope_bytes(value)
    if raw is None or not is_protected(raw):
        return value
    return unprotect(raw, purpose).decode("utf-8")


def envelope_bytes(value: Any) -> Optional[bytes]:
    """Decoded payload for one stored column, or None when it is not base64."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except Exception:  # noqa: BLE001 - not our envelope
        return None


def looks_protected_text(value: Any) -> bool:
    """True when this single stored column carries our marker."""
    return is_protected(envelope_bytes(value) or b"")


def looks_damaged_text(value: Any) -> bool:
    """True when a column was clearly meant to be an envelope but no longer is."""
    return (
        isinstance(value, str)
        and bool(value)
        and not looks_protected_text(value)
        and value.startswith(ENVELOPE_PREFIX)
    )


def verify_text(value: Any, purpose: str = "resume") -> str:
    """Can this stored envelope actually be opened here, right now?

    A marker is a claim; this is the check behind it.
    """
    raw = envelope_bytes(value)
    if raw is None or not is_protected(raw):
        return VERIFY_FAILED
    if not available():
        return VERIFY_UNSUPPORTED
    try:
        unprotect(raw, purpose)
    except Exception:  # noqa: BLE001 - an unopenable envelope is a finding, not a crash
        return VERIFY_FAILED
    return VERIFY_OK


def status() -> dict[str, Any]:
    return {
        "available": available(),
        "scheme": "windows-dpapi" if available() else "none",
        "magic": base64.b64encode(MAGIC).decode("ascii"),
        "covers": ["resume uploads", "resume text columns"],
        "asset_policy": dict(ASSET_POLICY),
        "failures": failures(),
        "does_not_cover": [
            "knowledge base and other stores",
            "a process already running as this user",
            "a compromised OS account",
        ],
        "note": "绕过文件拷贝和同步目录，不替代磁盘加密，也不阻止同用户进程解密。",
    }
