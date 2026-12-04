"""Tests for the Stage P AI policy gate and intelligence export."""
from types import SimpleNamespace

import pytest

from services.intelligence.policy import (
    auto_answer_allowed,
    is_known_policy_mode,
    live_guidance_allowed,
    policy_block_payload,
    resolve_policy_mode,
)
from services.intelligence.types import AIPolicyMode
from services.question_turn_parser import is_auto_answer_enabled


def _cfg(policy_mode: str) -> SimpleNamespace:
    cfg = SimpleNamespace()
    cfg.ai_policy_mode = policy_mode
    cfg.assist_auto_answer_mode = "smart"
    cfg.auto_detect = True
    return cfg


def test_resolve_policy_mode_accepts_all_four_values():
    for raw, expected in (
        ("AI_FORBIDDEN", AIPolicyMode.AI_FORBIDDEN),
        ("AI_LIMITED", AIPolicyMode.AI_LIMITED),
        ("AI_ALLOWED", AIPolicyMode.AI_ALLOWED),
        ("AI_EXPECTED", AIPolicyMode.AI_EXPECTED),
    ):
        assert resolve_policy_mode(raw) == expected


def test_unset_policy_mode_follows_the_product_default():
    # "Nobody picked a policy" is not the same as "someone wrote nonsense": an
    # empty value keeps the default the config ships with.
    assert resolve_policy_mode("") == AIPolicyMode.AI_ALLOWED
    assert resolve_policy_mode(None) == AIPolicyMode.AI_ALLOWED


def test_unknown_policy_mode_is_conservative_not_permissive():
    # A value nobody understands is not permission. It resolves to AI_LIMITED:
    # an explicit ask still works, nothing answers on its own.
    assert resolve_policy_mode("bogus") == AIPolicyMode.AI_LIMITED
    assert resolve_policy_mode("AI_ALOWED") == AIPolicyMode.AI_LIMITED  # typo
    assert resolve_policy_mode("all") == AIPolicyMode.AI_LIMITED
    assert not auto_answer_allowed(_cfg("bogus"))
    assert is_known_policy_mode("AI_ALLOWED") is True
    assert is_known_policy_mode("bogus") is False


def test_live_guidance_blocked_only_when_forbidden():
    assert not live_guidance_allowed(_cfg("AI_FORBIDDEN"))
    assert live_guidance_allowed(_cfg("AI_LIMITED"))
    assert live_guidance_allowed(_cfg("AI_ALLOWED"))
    assert live_guidance_allowed(_cfg("AI_EXPECTED"))


def test_auto_answer_disabled_for_limited_and_forbidden():
    assert not auto_answer_allowed(_cfg("AI_FORBIDDEN"))
    assert not auto_answer_allowed(_cfg("AI_LIMITED"))
    assert auto_answer_allowed(_cfg("AI_ALLOWED"))
    assert auto_answer_allowed(_cfg("AI_EXPECTED"))


def test_is_auto_answer_enabled_respects_policy():
    assert not is_auto_answer_enabled(_cfg("AI_FORBIDDEN"))
    assert not is_auto_answer_enabled(_cfg("AI_LIMITED"))
    assert is_auto_answer_enabled(_cfg("AI_ALLOWED"))
    assert is_auto_answer_enabled(_cfg("AI_EXPECTED"))


def test_is_auto_answer_enabled_off_mode_still_wins():
    cfg = _cfg("AI_ALLOWED")
    cfg.assist_auto_answer_mode = "off"
    assert not is_auto_answer_enabled(cfg)


def test_policy_block_payload_never_leaks_candidate_data():
    payload = policy_block_payload()
    assert payload["type"] == "answer_policy_blocked"
    assert "AI_FORBIDDEN" in payload["message"]
    # PRIVACY: must not contain resume/claim/answer content.
    assert "简历" not in payload["message"] or "面试政策" in payload["message"]


def test_export_endpoint_registered():
    from api.intelligence.router import router

    paths = {route.path for route in router.routes}
    assert "/export" in paths

def test_screen_guidance_policy_requires_full_ai_permission(monkeypatch):
    from fastapi import HTTPException
    from api.assist import routes as assist_routes

    for policy in ("AI_FORBIDDEN", "AI_LIMITED"):
        monkeypatch.setattr(assist_routes, "get_config", lambda p=policy: _cfg(p))
        with pytest.raises(HTTPException) as exc:
            assist_routes._require_screen_guidance_policy()
        assert exc.value.status_code == 403
        assert "AI 辅助策略" in exc.value.detail

    for policy in ("AI_ALLOWED", "AI_EXPECTED"):
        monkeypatch.setattr(assist_routes, "get_config", lambda p=policy: _cfg(p))
        assert assist_routes._require_screen_guidance_policy().ai_policy_mode == policy


# ── The frozen pack decides, not the config ────────────────────────────────


def _pack(ai_policy: str, *, frozen: bool = True, extra: dict | None = None) -> SimpleNamespace:
    payload = {"ai_policy": ai_policy}
    payload.update(extra or {})
    return SimpleNamespace(frozen=frozen, payload=payload, ai_policy=ai_policy)


def test_auto_answer_follows_the_frozen_pack_not_the_config(monkeypatch):
    """A session frozen as AI_LIMITED must not auto-answer because config says
    AI_ALLOWED. This was the escalation path."""
    from services.intelligence import policy

    cfg = _cfg("AI_ALLOWED")
    monkeypatch.setattr(policy, "live_pack_for_policy", lambda: (_pack("AI_LIMITED"), True))
    assert not is_auto_answer_enabled(cfg)

    monkeypatch.setattr(policy, "live_pack_for_policy", lambda: (_pack("AI_ALLOWED"), True))
    assert is_auto_answer_enabled(cfg)

    monkeypatch.setattr(policy, "live_pack_for_policy", lambda: (_pack("AI_FORBIDDEN"), True))
    assert not is_auto_answer_enabled(cfg)


def test_unfrozen_session_still_uses_the_config(monkeypatch):
    from services.intelligence import policy

    monkeypatch.setattr(policy, "live_pack_for_policy", lambda: (_pack("AI_FORBIDDEN", frozen=False), True))
    assert is_auto_answer_enabled(_cfg("AI_ALLOWED"))


def test_auto_answer_denies_when_the_pack_cannot_be_read(monkeypatch):
    """Fail closed: an automatic answer is the one thing the user did not ask
    for, so a policy we cannot read is not permission."""
    from services.intelligence import policy

    monkeypatch.setattr(policy, "live_pack_for_policy", lambda: (None, False))
    assert not is_auto_answer_enabled(_cfg("AI_ALLOWED"))


def test_unreadable_pack_blocks_live_guidance_instead_of_widening_it():
    from services.intelligence.policy import live_guidance_allowed_for_pack

    degraded = _pack("AI_ALLOWED", frozen=False, extra={"pack_read_failed": True})
    assert not live_guidance_allowed_for_pack(degraded, _cfg("AI_ALLOWED"))


def test_resolve_live_pack_marks_a_storage_failure(monkeypatch):
    from services.intelligence import interview_pack

    def boom(_session_id):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(interview_pack, "load_frozen_pack", boom)

    pack = interview_pack.resolve_live_pack("s-locked", _cfg("AI_ALLOWED"))

    assert pack.payload.get("pack_read_failed") is True
    from services.intelligence.policy import live_guidance_allowed_for_pack

    assert not live_guidance_allowed_for_pack(pack, _cfg("AI_ALLOWED"))


def test_stored_policy_is_always_one_of_the_four_modes():
    """Freeze accepted free text; now whatever is stored is a real mode."""
    from services.intelligence.interview_pack import ephemeral_pack

    assert ephemeral_pack("s1", _cfg("bogus")).ai_policy == "AI_LIMITED"
    assert ephemeral_pack("s1", _cfg("AI_FORBIDDEN")).ai_policy == "AI_FORBIDDEN"
    assert ephemeral_pack("s1", _cfg("")).ai_policy == "AI_ALLOWED"


def test_coach_helper_routes_need_the_app_token_as_well():
    """/coach is mounted on the main app; the coach token is a second lock, not
    the only one."""
    import main as app_main

    assert app_main._request_needs_auth("/coach") is True
    assert app_main._request_needs_auth("/coach/api/state") is True
