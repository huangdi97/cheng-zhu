"""Interview AI policy awareness (canonical Stage P / section 47).

Semantics per policy mode:
- AI_FORBIDDEN: Prepare/Mock/Review keep working (they never call the live
  answer path), but realtime live AI guidance is disabled by default.
- AI_LIMITED: live guidance allowed, auto-answer off (transcription only).
- AI_ALLOWED / AI_EXPECTED: full realtime guidance.

 INVARIANT:
  - This gate is enforced in the answer path itself (server-side), never by
    hiding a button in the UI.
  - The frozen session pack is authoritative. A config value edited mid-session
    cannot widen it.
  - An unknown policy state is not permission. Reading it fails closed.

The one deliberate exception is an *unset* value: a session with no policy at all
follows the product default (AI_ALLOWED, which is also the config default), because
demanding a policy for every practice run would just train people to ignore it.
An unrecognised value is different from an unset one - someone wrote something we
do not understand - and resolves to AI_LIMITED: an explicit ask still works, but
nothing answers on its own.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Optional

from services.intelligence.types import AIPolicyMode

_ALIASES = {
    "AI_FORBIDDEN": AIPolicyMode.AI_FORBIDDEN,
    "AI_LIMITED": AIPolicyMode.AI_LIMITED,
    "AI_ALLOWED": AIPolicyMode.AI_ALLOWED,
    "AI_EXPECTED": AIPolicyMode.AI_EXPECTED,
}

#: Value used when no policy was ever set (product default, matches config).
DEFAULT_POLICY_MODE = AIPolicyMode.AI_ALLOWED
#: Value used when a policy was set to something we cannot interpret.
UNKNOWN_POLICY_MODE = AIPolicyMode.AI_LIMITED
#: Modes that may answer without being asked.
AUTO_ANSWER_MODES = frozenset({AIPolicyMode.AI_ALLOWED, AIPolicyMode.AI_EXPECTED})

#: A frozen pack is read at most this often for the auto-answer decision.
#: Partial ASR results arrive several times a second; a policy read per partial
#: would be a query per partial. Two seconds is short enough that freezing or
#: tightening a policy takes effect while the sentence is still being spoken.
LIVE_POLICY_CACHE_SEC = 2.0


def resolve_policy_mode(raw: str | None) -> AIPolicyMode:
    """Normalize a policy string to the enum.

    Unset -> the product default. Unrecognised -> the conservative mode, so a typo
    can never grant more than the person meant to grant.
    """
    value = str(raw or "").strip().upper()
    if not value:
        return DEFAULT_POLICY_MODE
    return _ALIASES.get(value, UNKNOWN_POLICY_MODE)


def is_known_policy_mode(raw: str | None) -> bool:
    """True when this exact string is one of the four canonical modes."""
    return str(raw or "").strip().upper() in _ALIASES


def live_guidance_allowed(cfg) -> bool:
    """Whether realtime AI guidance may run for the current session config."""
    return resolve_policy_mode(getattr(cfg, "ai_policy_mode", "")) != AIPolicyMode.AI_FORBIDDEN


def _pack_read_failed(pack: Optional[Any]) -> bool:
    """A frozen pack we could not read is not permission to widen the policy."""
    if pack is None:
        return False
    payload = getattr(pack, "payload", None)
    return bool(isinstance(payload, dict) and payload.get("pack_read_failed"))


def live_guidance_allowed_for_pack(pack, cfg) -> bool:
    """R2: a frozen InterviewPack carries the session's AI policy and is
    authoritative; an unfrozen session falls back to the config value.

    A pack that failed to load is refused rather than silently downgraded to the
    config value: otherwise a transient storage error would be an escalation path.
    """
    if _pack_read_failed(pack):
        return False
    if pack is not None and getattr(pack, "frozen", False):
        return resolve_policy_mode(getattr(pack, "ai_policy", "")) != AIPolicyMode.AI_FORBIDDEN
    return live_guidance_allowed(cfg)


def auto_answer_allowed_for_pack(pack, cfg) -> bool:
    """Auto-answer needs the *session's* permission, not the config's.

    AI_LIMITED keeps transcription and manual asks but never answers on its own,
    so the pack decides whenever there is one.
    """
    if _pack_read_failed(pack):
        return False
    if pack is not None and getattr(pack, "frozen", False):
        return resolve_policy_mode(getattr(pack, "ai_policy", "")) in AUTO_ANSWER_MODES
    return auto_answer_allowed(cfg)


_live_pack_cache: dict[str, tuple[float, Any]] = {}
_live_pack_lock = threading.Lock()


def live_pack_for_policy() -> tuple[Optional[Any], bool]:
    """The frozen pack for the current live session, with a short cache.

    Returns ``(pack, ok)``. ``ok`` is False when the pack could not be read: the
    caller must then treat the policy as unknown rather than fall back to config.
    """
    try:
        from core.session import session_id

        sid = str(session_id() or "")
    except Exception:  # noqa: BLE001 - no session context at all
        return None, False
    if not sid:
        return None, False
    now = time.monotonic()
    with _live_pack_lock:
        cached = _live_pack_cache.get(sid)
    if cached is not None and now - cached[0] < LIVE_POLICY_CACHE_SEC:
        return cached[1], True
    try:
        from services.intelligence.interview_pack import load_frozen_pack

        pack = load_frozen_pack(sid)
    except Exception:  # noqa: BLE001 - unreadable pack fails closed
        with _live_pack_lock:
            _live_pack_cache.pop(sid, None)
        return None, False
    with _live_pack_lock:
        _live_pack_cache[sid] = (now, pack)
    return pack, True


def reset_live_pack_cache() -> None:
    """Forget cached packs (freeze / unfreeze / tests)."""
    with _live_pack_lock:
        _live_pack_cache.clear()


HUMAN_POLICIES = ("HUMAN_FORBIDDEN", "HUMAN_PRACTICE_ONLY", "HUMAN_ALLOWED")


def resolve_human_policy(raw: str | None) -> str:
    """Unknown values fall back to the conservative default."""
    value = str(raw or "").strip().upper()
    return value if value in HUMAN_POLICIES else "HUMAN_PRACTICE_ONLY"


def human_coach_allowed(human_policy: str | None, *, session_kind: str) -> bool:
    """Human assistance is a separate axis from AI policy.

    session_kind: "practice" (Mock / Rehearse / coaching) or "live".
    AI_ALLOWED never implies HUMAN_ALLOWED; only the human policy decides.
    """
    policy = resolve_human_policy(human_policy)
    if policy == "HUMAN_FORBIDDEN":
        return False
    if policy == "HUMAN_PRACTICE_ONLY":
        return session_kind == "practice"
    return True


def auto_answer_allowed(cfg) -> bool:
    """Whether auto-answer (without explicit ask) may run; AI_LIMITED and
    AI_FORBIDDEN disable the smart auto-path."""
    return resolve_policy_mode(getattr(cfg, "ai_policy_mode", "")) in AUTO_ANSWER_MODES


def auto_answer_allowed_live(cfg) -> bool:
    """Auto-answer for the current live session: the frozen pack wins.

    Unreadable pack, no session context or a policy-module problem all deny: an
    automatic answer is the one thing a user did not ask for.
    """
    pack, ok = live_pack_for_policy()
    if not ok:
        return False
    return auto_answer_allowed_for_pack(pack, cfg)


def policy_block_payload() -> dict:
    """Broadcast payload when live guidance is policy-blocked.

    PRIVACY: never leaks candidate data; the message states only the policy
    state so a misconfigured AI_FORBIDDEN session is understandable.
    """
    return {
        "type": "answer_policy_blocked",
        "message": "当前会话标记为 AI_FORBIDDEN：实时 AI 引导已按策略关闭，请确认面试政策后重试。",
    }
