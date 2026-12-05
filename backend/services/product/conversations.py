"""v2.0 Personal Conversation Intelligence product service.

This is the first real runtime path for Conversation Profile.  It is additive
to the v1 Interview product: no Interview table is renamed or rewritten.

Truth rules:
- AI extraction is a candidate, never agreement.
- Decision AGREED requires source + explicit review.
- Commitment/Task COMMITTED requires owner + source + explicit review.
- proactive guidance is allowed to return SILENT/suppressed.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from services import build_provenance as runtime_build_provenance
from services.product import conversation_connectors, conversation_integrations, conversation_screen, materials
from services.product.future_profile import (
    AssistanceMode,
    ConversationItemState,
    ConversationItemType,
    ExpressionAction,
    GuidanceKind,
    OpportunityScore,
)
from services.storage import product as store


SPACE_PROFILES = {
    "PROJECT_SYNC": {
        "label": "项目同步",
        "default_mode": "BALANCED",
        "guidance": ["RECALL", "QUESTION", "RISK", "CONTRIBUTION_OPPORTUNITY", "TALKING_POINT"],
    },
    "DESIGN_REVIEW": {
        "label": "设计评审",
        "default_mode": "BALANCED",
        "guidance": ["RECALL", "TALKING_POINT", "QUESTION", "RISK", "CONTRIBUTION_OPPORTUNITY"],
    },
    "PRESENTATION_QA": {
        "label": "演示 / Q&A",
        "default_mode": "PRESENTATION",
        "guidance": ["ANSWER_CUE", "RECALL", "QUESTION", "DELIVERY"],
    },
    "ONE_ON_ONE": {
        "label": "1:1",
        "default_mode": "ONE_ON_ONE",
        "guidance": ["RECALL", "QUESTION", "TALKING_POINT", "RISK"],
    },
    "CLIENT_CALL": {
        "label": "客户会",
        "default_mode": "BALANCED",
        "guidance": [k.value for k in GuidanceKind],
    },
    "NEGOTIATION": {
        "label": "谈判",
        "default_mode": "QUIET",
        "guidance": ["RECALL", "TALKING_POINT", "QUESTION", "RISK", "CONTRIBUTION_OPPORTUNITY"],
    },
}
ASSISTANCE_MODES = {m.value for m in AssistanceMode}
CAPTURE_MODES = {"TRANSCRIPT", "NOTES_ONLY", "NO_CAPTURE"}
PROCESSING_MODES = {"LOCAL", "CLOUD", "OFF"}
RETENTION_PRESETS: dict[str, dict[str, Any]] = {
    "MINIMUM": {
        "preset": "MINIMUM",
        "transcript_days": 0,
        "guidance_days": 7,
        "draft_days": 7,
        "confirmed_items": "KEEP",
        "audio_retention": "OFF",
    },
    "STANDARD": {
        "preset": "STANDARD",
        "transcript_days": 30,
        "guidance_days": 30,
        "draft_days": 30,
        "confirmed_items": "KEEP",
        "audio_retention": "OFF",
    },
}

AI_ASSISTANCE_POLICIES = {"AI_FORBIDDEN", "AI_LIMITED", "AI_ALLOWED", "AI_EXPECTED"}
HUMAN_ASSISTANCE_POLICIES = {"HUMAN_FORBIDDEN", "HUMAN_PRACTICE_ONLY", "HUMAN_ALLOWED"}
SCREEN_CONTEXT_POLICIES = {"OFF", "MANUAL", "AUTO"}
SHARE_PRIVACY_POLICIES = {"OFF", "PRIVATE_OVERLAY"}
EXTERNAL_WRITEBACK_POLICIES = {"OFF", "REVIEW_REQUIRED"}
PARTICIPANT_CONSENT_STATUSES = {"NOT_RECORDED", "USER_REPORTS_ALLOWED", "USER_REPORTS_CONSENTED", "NOT_APPLICABLE"}
PARTICIPANT_TRANSPARENCY_PLANS = {
    "NOT_RECORDED",
    "USER_WILL_NOTIFY_VERBALLY",
    "USER_WILL_NOTIFY_IN_CHAT",
    "USER_REPORTS_ALREADY_NOTIFIED",
    "NOT_APPLICABLE",
}
DEFAULT_SESSION_POLICY: dict[str, Any] = {
    "transcript_retention": "SPACE_POLICY",
    "screen_context": "OFF",
    "ai_assistance": "AI_ALLOWED",
    "human_assistance": "HUMAN_PRACTICE_ONLY",
    "share_privacy": "OFF",
    "external_writeback": "REVIEW_REQUIRED",
    "participant_consent_status": "NOT_RECORDED",
    "participant_transparency_plan": "NOT_RECORDED",
    "connector_permissions": [],
    "speaker_biometric_identity": "OFF",
    "emotion_sentiment_profiling": "OFF",
    "hidden_intent_claims": "OFF",
}

TIME_AMBIGUITY_STATES = {"EXACT", "AMBIGUOUS", "UNSPECIFIED_TIMEZONE", "NOT_PARSED", "NOT_APPLICABLE"}


def _normalize_time_semantics(
    raw: Optional[dict[str, Any]],
    *,
    original_text: str = "",
    normalized_datetime: str = "",
    timezone: str = "",
    ambiguity: str = "",
) -> dict[str, str]:
    source = dict(raw or {})
    original = str(source.get("original_text") or original_text or "")[:1200]
    normalized = str(source.get("normalized_datetime") or normalized_datetime or "")[:160]
    zone = str(source.get("timezone") or timezone or "")[:120]
    state = str(source.get("ambiguity") or ambiguity or "").upper().strip()
    if not state:
        if not original and not normalized:
            state = "NOT_APPLICABLE"
        elif normalized and zone:
            state = "EXACT"
        elif normalized:
            state = "UNSPECIFIED_TIMEZONE"
        else:
            state = "AMBIGUOUS"
    if state not in TIME_AMBIGUITY_STATES:
        raise ValueError("时间歧义状态不支持")
    return {
        "original_text": original,
        "normalized_datetime": normalized,
        "timezone": zone,
        "ambiguity": state,
    }


def _time_semantics_resolved(value: Optional[dict[str, Any]]) -> bool:
    ts = _normalize_time_semantics(value)
    return bool(
        ts["ambiguity"] == "EXACT"
        and ts["normalized_datetime"]
        and ts["timezone"]
    )




def _normalize_session_policy(raw: Optional[dict[str, Any]], base: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    source = {**DEFAULT_SESSION_POLICY, **dict(base or {}), **dict(raw or {})}
    source["screen_context"] = _require_choice(str(source.get("screen_context") or "OFF"), SCREEN_CONTEXT_POLICIES, "屏幕上下文")
    source["ai_assistance"] = _require_choice(str(source.get("ai_assistance") or "AI_ALLOWED"), AI_ASSISTANCE_POLICIES, "AI Assistance")
    source["human_assistance"] = _require_choice(str(source.get("human_assistance") or "HUMAN_PRACTICE_ONLY"), HUMAN_ASSISTANCE_POLICIES, "Human Assistance")
    source["share_privacy"] = _require_choice(str(source.get("share_privacy") or "OFF"), SHARE_PRIVACY_POLICIES, "Share Privacy")
    source["external_writeback"] = _require_choice(str(source.get("external_writeback") or "REVIEW_REQUIRED"), EXTERNAL_WRITEBACK_POLICIES, "外部写回")
    source["participant_consent_status"] = _require_choice(
        str(source.get("participant_consent_status") or "NOT_RECORDED"),
        PARTICIPANT_CONSENT_STATUSES,
        "参与者同意状态",
    )
    source["participant_transparency_plan"] = _require_choice(
        str(source.get("participant_transparency_plan") or "NOT_RECORDED"),
        PARTICIPANT_TRANSPARENCY_PLANS,
        "参与者透明告知计划",
    )
    source["transcript_retention"] = str(source.get("transcript_retention") or "SPACE_POLICY")[:80]
    source["connector_permissions"] = [str(x)[:160] for x in (source.get("connector_permissions") or [])][:50]
    # These three policy guarantees are deliberately not user-relaxable in v2.
    source["speaker_biometric_identity"] = "OFF"
    source["emotion_sentiment_profiling"] = "OFF"
    source["hidden_intent_claims"] = "OFF"
    return source


SHARE_PRIVACY_RUNTIME_PROOF = "ELECTRON_CONTENT_PROTECTION_ACTIVE"


def share_privacy_runtime_status(
    session: dict[str, Any],
    runtime_proof: str = "",
) -> dict[str, Any]:
    """Resolve the desktop runtime needed by the Session Share Privacy policy.

    PRIVATE_OVERLAY is Electron's best-effort setContentProtection on the
    Chengzhu windows.  It reduces accidental exposure on supported capture
    paths; it is not a security / stealth / undetectability guarantee.
    """
    policy = _normalize_session_policy(session.get("policy"))
    requested = str(policy.get("share_privacy") or "OFF")
    if requested == "OFF":
        return {
            "requested": "OFF",
            "available": True,
            "requires_desktop": False,
            "proof_required": False,
            "verified": True,
            "runtime": "OFF",
            "proof_kind": "",
            "note": "本场未请求 Share Privacy。",
        }

    verified = str(runtime_proof or "") == SHARE_PRIVACY_RUNTIME_PROOF
    return {
        "requested": "PRIVATE_OVERLAY",
        "available": True,
        "requires_desktop": True,
        "proof_required": True,
        "verified": verified,
        "runtime": "ELECTRON_SET_CONTENT_PROTECTION",
        "proof_kind": SHARE_PRIVACY_RUNTIME_PROOF,
        "note": (
            "Electron content protection 只用于降低成竹窗口在受支持屏幕共享/录制路径中的意外暴露；"
            "不同 OS / 捕获方式行为不同，这不是安全或“不可检测”保证。"
        ),
    }


def resolved_ai_behavior(policy: dict[str, Any]) -> dict[str, Any]:
    level = str(policy.get("ai_assistance") or "AI_ALLOWED")
    automatic = level in {"AI_ALLOWED", "AI_EXPECTED"}
    manual = level != "AI_FORBIDDEN"
    return {
        "policy": level,
        "manual_ask": manual,
        "manual_guidance": manual,
        "automatic_transcript_guidance": automatic,
        "automatic_candidate_extraction": automatic,
        "expected_by_user_report": level == "AI_EXPECTED",
        "engine": "LOCAL_DETERMINISTIC",
    }


def processing_runtime_status(session: dict[str, Any], *, include_self_mic: bool = False) -> dict[str, Any]:
    """Resolve whether the shared STT transport satisfies this Session policy.

    LOCAL is fail-closed because the mature shared pipeline may auto-open
    Doubao streaming when credentials exist even when stt_provider=whisper.
    Capture start calls this again so a config change after Preflight cannot
    silently violate the frozen policy.
    """
    from core.config import get_config

    cfg = get_config()
    mode = str(session.get("processing_mode") or "LOCAL").upper()
    capture_mode = str(session.get("capture_mode") or "NOTES_ONLY").upper()
    policy = _normalize_session_policy(session.get("policy"))
    provider = str(getattr(cfg, "stt_provider", "whisper") or "whisper").strip().lower()
    has_doubao = bool(
        getattr(cfg, "doubao_stt_api_key", "")
        or getattr(cfg, "doubao_stt_access_token", "")
    )
    main_remote_possible = provider in {"doubao", "generic"} or (provider == "whisper" and has_doubao)

    candidate_provider = str(getattr(cfg, "candidate_stt_provider", "whisper") or "whisper").strip().lower()
    candidate_remote_enabled = bool(getattr(cfg, "candidate_remote_stt_enabled", False))
    self_mic_remote_possible = include_self_mic and (
        candidate_remote_enabled or candidate_provider in {"doubao", "generic"}
    )

    blockers: list[str] = []
    if mode == "OFF":
        if capture_mode == "TRANSCRIPT":
            blockers.append("Processing=OFF 时不能启用 TRANSCRIPT")
        if policy["ai_assistance"] != "AI_FORBIDDEN":
            blockers.append("Processing=OFF 时 AI Assistance 必须为 AI_FORBIDDEN")
    elif mode == "LOCAL":
        if capture_mode == "TRANSCRIPT" and main_remote_possible:
            blockers.append(
                "Local Processing 要求主音频 STT 确定留在设备；当前共享 STT 配置存在远程路径"
            )
        if self_mic_remote_possible:
            blockers.append(
                "Local Processing 下所选自麦路径存在远程 ASR；请关闭远程候选人 ASR 或改用本地 Whisper"
            )

    if capture_mode == "TRANSCRIPT":
        capture_path = "LOCAL_DEVICE_CAPTURE"
        stt_path = "REMOTE_POSSIBLE" if main_remote_possible else "LOCAL_ONLY"
    elif capture_mode == "NO_CAPTURE":
        capture_path = "NO_CAPTURE"
        stt_path = "NOT_USED"
    else:
        capture_path = "STRUCTURED_NOTES_ONLY"
        stt_path = "NOT_USED"

    # Current Conversation reasoning/arbiter/manual retrieval is deterministic
    # inside the local backend. No LLM provider is invoked by this v2 runtime
    # path. If/when cloud inference is introduced, this field must change based
    # on the resolved provider rather than the requested policy label.
    inference_path = "LOCAL_DETERMINISTIC"

    retention_path = "LOCAL_PRODUCT_DB"
    if policy["external_writeback"] == "OFF":
        writeback_path = "DISABLED"
        external_execution_path = "DISABLED"
    else:
        # Reviewing a DraftAction is always local. Any provider side effect is a
        # separate, explicit second-step execution against one exact connected
        # account. Keep these two paths distinct so Preflight/Session Pulse do
        # not imply that APPROVED already means externally written.
        writeback_path = "LOCAL_REVIEWED_DRAFT"
        external_execution_path = "EXPLICIT_SECOND_STEP_PROVIDER"

    return {
        "mode": mode,
        "capture_mode": capture_mode,
        "configured_stt_provider": provider,
        "main_audio_remote_possible": main_remote_possible,
        "self_mic_remote_possible": self_mic_remote_possible,
        "data_path": {
            "capture": capture_path,
            "stt": stt_path,
            "inference": inference_path,
            "retention": retention_path,
            "writeback": writeback_path,
            "external_execution": external_execution_path,
            "audio_retention": "OFF",
            "transcript_retention": policy["transcript_retention"],
        },
        "blockers": blockers,
    }


def _expression_profile() -> dict[str, Any]:
    """Reuse the user's existing '我的表达' preferences for Conversation.

    This is intentionally the same profile Interview uses; Conversation does
    not create a second voice/style truth store.
    """
    row = intelligence_store.get_voice_profile("local")
    profile = (row or {}).get("profile") if row else {}
    if not isinstance(profile, dict):
        return {}
    prefs = profile.get("explicit_preferences") or {}
    return dict(prefs) if isinstance(prefs, dict) else {}


def _counterparty_state(
    *,
    explicit_priority: str = "",
    explicit_concern: str = "",
    stated_position: str = "",
    decision_authority: str = "",
    relationship_context: str = "",
    source_refs: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    explicit = {
        "priority": str(explicit_priority or "")[:800],
        "concern": str(explicit_concern or "")[:1200],
        "stated_position": str(stated_position or "")[:1600],
        "decision_authority": str(decision_authority or "")[:500],
        "relationship_context": str(relationship_context or "")[:800],
    }
    known = {k: v for k, v in explicit.items() if v}
    refs = list(source_refs or [])[:20]
    if known and not refs:
        refs = [{"kind": "USER_INPUT", "excerpt": "用户明确录入的 Counterparty State"}]
    return {
        "known_explicit": known,
        "source_refs": refs,
        "confidence": 1.0 if known else 0.0,
        "temporary_inferences": [],
        "unknown": [key for key, value in explicit.items() if not value],
    }

ITEM_TYPES = {t.value for t in ConversationItemType}
ITEM_STATES = {s.value for s in ConversationItemState}
REVIEW_STATUSES = {"AI_EXTRACTED", "USER_CONFIRMED", "USER_EDITED", "USER_REJECTED", "SOURCE_CONFIRMED"}
EPISTEMIC_STATUSES = {"OBSERVED", "USER_CONFIRMED", "SOURCE_CONFIRMED", "INFERRED", "UNKNOWN"}


def templates() -> list[dict[str, Any]]:
    return [{"key": key, **value} for key, value in SPACE_PROFILES.items()]


def _require_choice(value: str, allowed: set[str], label: str) -> str:
    value = str(value or "").upper()
    if value not in allowed:
        raise ValueError(f"{label} 不支持：{value}")
    return value


def require_space(space_id: str) -> dict[str, Any]:
    row = store.get("conversation_space", space_id)
    if not row:
        raise ValueError("对话空间不存在")
    return row


def require_session(session_id: str) -> dict[str, Any]:
    row = store.get("conversation_session", session_id)
    if not row:
        raise ValueError("对话会话不存在")
    return row


def require_item(item_id: str) -> dict[str, Any]:
    row = store.get("conversation_item", item_id)
    if not row:
        raise ValueError("对话事项不存在")
    return row


def create_space(
    title: str,
    profile: str = "PROJECT_SYNC",
    *,
    description: str = "",
    default_goal: str = "",
    default_mode: str = "",
    project_id: str = "",
    relationship_key: str = "",
    selected_source_ids: Optional[list[str]] = None,
    selected_quick_note_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    title = str(title or "").strip()
    if not title:
        raise ValueError("对话空间名称不能为空")
    profile = str(profile or "").upper()
    if profile not in SPACE_PROFILES:
        raise ValueError(f"对话模板不支持：{profile}")
    mode = (default_mode or SPACE_PROFILES[profile]["default_mode"]).upper()
    _require_choice(mode, ASSISTANCE_MODES, "帮助方式")
    ts = store.now()
    row = {
        "id": store.new_id("cs_"),
        "profile": profile,
        "title": title[:160],
        "description": str(description or "")[:4000],
        "status": "ACTIVE",
        "project_id": str(project_id or "")[:200],
        "relationship_key": str(relationship_key or "")[:200],
        "default_goal": str(default_goal or "")[:1000],
        "default_mode": mode,
        "selected_source_ids": list(selected_source_ids or []),
        "selected_quick_note_ids": list(selected_quick_note_ids or []),
        "retention_policy": dict(RETENTION_PRESETS["STANDARD"]),
        "created_at": ts,
        "updated_at": ts,
    }
    store.insert("conversation_space", row)
    if row["default_goal"]:
        create_goal(row["id"], row["default_goal"])
    return require_space(row["id"])


def list_spaces(status: str = "ACTIVE") -> list[dict[str, Any]]:
    where = ""
    params: tuple[Any, ...] = ()
    if status:
        where, params = "status = ?", (status.upper(),)
    return store.select("conversation_space", where=where, params=params, order="updated_at DESC")


def list_space_summaries(status: str = "") -> list[dict[str, Any]]:
    rows = list_spaces(status)
    now = store.now()
    out: list[dict[str, Any]] = []
    for space in rows:
        upcoming = store.select(
            "conversation_session",
            where="space_id = ? AND status = 'UPCOMING' AND scheduled_at IS NOT NULL AND scheduled_at >= ?",
            params=(space["id"], now),
            order="scheduled_at ASC",
            limit=1,
        )
        recent = store.select(
            "conversation_session",
            where="space_id = ?",
            params=(space["id"],),
            order="COALESCE(ended_at, started_at, scheduled_at, created_at) DESC",
            limit=1,
        )
        open_commitments = int(store.scalar(
            "SELECT COUNT(*) FROM conversation_item WHERE space_id = ? "
            "AND type IN ('Commitment','Task') AND state NOT IN ('DONE','SUPERSEDED')",
            (space["id"],),
        ) or 0)
        open_questions = int(store.scalar(
            "SELECT COUNT(*) FROM conversation_item WHERE space_id = ? "
            "AND type = 'OpenQuestion' AND state NOT IN ('DONE','SUPERSEDED')",
            (space["id"],),
        ) or 0)
        out.append({
            **space,
            "next_session": upcoming[0] if upcoming else None,
            "last_session": recent[0] if recent else None,
            "open_commitments_count": open_commitments,
            "open_questions_count": open_questions,
        })
    return out


def update_space(space_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    current = require_space(space_id)
    allowed = {
        "title", "description", "status", "project_id", "relationship_key", "default_goal",
        "default_mode", "selected_source_ids", "selected_quick_note_ids", "retention_policy",
    }
    clean = {k: v for k, v in patch.items() if k in allowed}
    if "title" in clean:
        clean["title"] = str(clean["title"] or "").strip()[:160]
        if not clean["title"]:
            raise ValueError("对话空间名称不能为空")
    if "default_mode" in clean:
        clean["default_mode"] = _require_choice(str(clean["default_mode"]), ASSISTANCE_MODES, "帮助方式")
    if "status" in clean:
        clean["status"] = str(clean["status"]).upper()
        if clean["status"] not in {"ACTIVE", "ARCHIVED"}:
            raise ValueError("对话空间状态不支持")
    if "retention_policy" in clean:
        raw_policy = clean["retention_policy"] if isinstance(clean["retention_policy"], dict) else {}
        preset = str(raw_policy.get("preset") or "CUSTOM").upper()
        if preset in RETENTION_PRESETS:
            clean["retention_policy"] = dict(RETENTION_PRESETS[preset])
        else:
            def _days(key: str, default: int) -> int:
                try:
                    return max(0, min(3650, int(raw_policy.get(key, default))))
                except (TypeError, ValueError):
                    return default
            clean["retention_policy"] = {
                "preset": "CUSTOM",
                "transcript_days": _days("transcript_days", 30),
                "guidance_days": _days("guidance_days", 30),
                "draft_days": _days("draft_days", 30),
                "confirmed_items": "KEEP",
                "audio_retention": "OFF",
            }
    clean["updated_at"] = store.now()
    if clean:
        store.update("conversation_space", space_id, clean)
    return require_space(space_id) if clean else current


def delete_space(space_id: str) -> bool:
    require_space(space_id)
    return store.delete("conversation_space", space_id)


def create_goal(space_id: str, title: str, outcome_definition: str = "", priority: int = 50) -> dict[str, Any]:
    require_space(space_id)
    title = str(title or "").strip()
    if not title:
        raise ValueError("对话目标不能为空")
    row = {
        "id": store.new_id("cg_"),
        "space_id": space_id,
        "title": title[:240],
        "outcome_definition": str(outcome_definition or "")[:2000],
        "status": "ACTIVE",
        "priority": max(0, min(100, int(priority))),
        "source": {"kind": "USER"},
        "created_at": store.now(),
        "resolved_at": None,
    }
    store.insert("conversation_goal", row)
    return store.get("conversation_goal", row["id"]) or row


def add_participant(
    space_id: str,
    *,
    display_name: str = "",
    role: str = "",
    organization: str = "",
    session_id: str = "",
    identity_source: str = "USER",
) -> dict[str, Any]:
    require_space(space_id)
    if session_id:
        require_session(session_id)
    ts = store.now()
    row = {
        "id": store.new_id("cp_"),
        "space_id": space_id,
        "session_id": session_id or None,
        "display_name": str(display_name or "")[:160],
        "role": str(role or "")[:160],
        "organization": str(organization or "")[:160],
        "identity_confidence": 1.0 if display_name else 0.0,
        "identity_source": str(identity_source or "USER")[:80],
        "visibility": "PRIVATE",
        "observations": [],
        "created_at": ts,
        "updated_at": ts,
    }
    store.insert("conversation_participant", row)
    return store.get("conversation_participant", row["id"]) or row


def create_session(
    space_id: str,
    *,
    title: str = "",
    goal_ids: Optional[list[str]] = None,
    scheduled_at: Optional[float] = None,
    capture_mode: str = "NOTES_ONLY",
    processing_mode: str = "LOCAL",
    assistance_mode: str = "",
    consent_ack: bool = False,
) -> dict[str, Any]:
    space = require_space(space_id)
    capture = _require_choice(capture_mode, CAPTURE_MODES, "记录方式")
    processing = _require_choice(processing_mode, PROCESSING_MODES, "处理方式")
    mode = _require_choice(assistance_mode or space["default_mode"], ASSISTANCE_MODES, "帮助方式")
    ts = store.now()
    row = {
        "id": store.new_id("cv_"),
        "space_id": space_id,
        "goal_ids": list(goal_ids or []),
        "template": space["profile"],
        "title": (str(title or "").strip() or space["title"])[:200],
        "scheduled_at": scheduled_at,
        "started_at": None,
        "ended_at": None,
        "capture_mode": capture,
        "processing_mode": processing,
        "assistance_mode": mode,
        "consent_ack": bool(consent_ack),
        "pack_id": "",
        "status": "UPCOMING",
        "state": {"current_topic": "", "open_threads": [], "last_guidance_id": ""},
        "source_calendar_event": {},
        "created_at": ts,
        "updated_at": ts,
    }
    store.insert("conversation_session", row)
    return require_session(row["id"])


def list_sessions(space_id: str) -> list[dict[str, Any]]:
    require_space(space_id)
    return store.select(
        "conversation_session", where="space_id = ?", params=(space_id,),
        order="COALESCE(started_at, scheduled_at, created_at) DESC",
    )


def _pack_inputs(space: dict[str, Any]) -> dict[str, Any]:
    """Resolve the exact Ready sources and existing Quick Notes a new pack would freeze."""
    selected_sources: list[dict[str, Any]] = []
    skipped_sources: list[dict[str, str]] = []
    for source_id in space.get("selected_source_ids") or []:
        ready = materials.ready_text(str(source_id))
        if ready:
            selected_sources.append(ready)
        else:
            raw = store.get("material", str(source_id))
            skipped_sources.append({
                "id": str(source_id),
                "title": str((raw or {}).get("title") or ""),
                "reason": "NOT_READY_OR_MISSING",
            })

    selected_notes: list[dict[str, Any]] = []
    missing_note_ids: list[str] = []
    for note_id in space.get("selected_quick_note_ids") or []:
        note = store.get("quick_note", str(note_id))
        if note:
            selected_notes.append({
                "id": note["id"],
                "title": note.get("title", ""),
                "content": note.get("content", ""),
                "kind": "USER_NOTE",
            })
        else:
            missing_note_ids.append(str(note_id))
    return {
        "sources": selected_sources,
        "skipped_sources": skipped_sources,
        "quick_notes": selected_notes,
        "missing_quick_note_ids": missing_note_ids,
    }


def _preflight_context_fingerprint(
    session: dict[str, Any],
    space: dict[str, Any],
    pack_inputs: dict[str, Any],
    policy: dict[str, Any],
    processing_runtime: dict[str, Any],
    screen_runtime: dict[str, Any],
) -> str:
    """Hash every mutable input that can materially change the eventual Pack.

    This is a TOCTOU guard, not a security signature. The user-facing Preview
    and Start must refer to the same context revision; if any relevant input
    changes after Preview, Start asks the user to run Preflight again.
    """
    goals = _goals_for_session(session)
    participants = store.select(
        "conversation_participant",
        where="space_id = ?",
        params=(space["id"],),
        order="created_at ASC",
    )
    confirmed = _confirmed_context_items(space["id"])
    threads = store.select(
        "conversation_open_thread",
        where="space_id = ? AND status = 'OPEN'",
        params=(space["id"],),
        order="created_at DESC",
    )
    prepared = prepare_space(space["id"])
    snapshot = {
        "session": {
            "id": session["id"],
            "title": session.get("title") or "",
            "scheduled_at": session.get("scheduled_at"),
            "goal_ids": list(session.get("goal_ids") or []),
            "capture_mode": session.get("capture_mode"),
            "processing_mode": session.get("processing_mode"),
            "assistance_mode": session.get("assistance_mode"),
            "consent_ack": bool(session.get("consent_ack")),
            "policy": policy,
        },
        "space": {
            "id": space["id"],
            "profile": space.get("profile"),
            "title": space.get("title"),
            "selected_source_ids": list(space.get("selected_source_ids") or []),
            "selected_quick_note_ids": list(space.get("selected_quick_note_ids") or []),
            "retention_policy": dict(space.get("retention_policy") or {}),
        },
        "goals": [
            {
                "id": g.get("id"),
                "title": g.get("title"),
                "outcome_definition": g.get("outcome_definition"),
                "priority": g.get("priority"),
                "status": g.get("status"),
                "updated_at": g.get("updated_at"),
            }
            for g in goals
        ],
        "sources": [
            {
                "material_id": s.get("material_id"),
                "version_id": s.get("version_id"),
                "content_hash": s.get("content_hash"),
                "text": s.get("text"),
            }
            for s in pack_inputs.get("sources") or []
        ],
        "skipped_sources": list(pack_inputs.get("skipped_sources") or []),
        "quick_notes": list(pack_inputs.get("quick_notes") or []),
        "missing_quick_note_ids": list(pack_inputs.get("missing_quick_note_ids") or []),
        "participants": participants,
        "confirmed_items": confirmed,
        "open_threads": threads,
        "expression_profile": _expression_profile(),
        "prepared": {
            "agenda": list(prepared.get("agenda") or []),
            "expected_questions": list(prepared.get("expected_questions") or []),
            "contribution_candidates": list(prepared.get("contribution_candidates") or []),
        },
        "processing_runtime": processing_runtime,
        "screen_runtime": screen_runtime,
    }
    raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def preflight(session_id: str, *, record_fingerprint: bool = True) -> dict[str, Any]:
    session = require_session(session_id)
    space = require_space(session["space_id"])
    blockers: list[dict[str, str]] = []
    if session["capture_mode"] == "TRANSCRIPT" and not session["consent_ack"]:
        blockers.append({"key": "consent", "label": "转写确认", "message": "开启转写前，请确认当前场景允许记录/转写。"})

    policy = _normalize_session_policy(session.get("policy"))
    ai_behavior = resolved_ai_behavior(policy)
    retention = dict(space.get("retention_policy") or RETENTION_PRESETS["STANDARD"])
    processing_runtime = processing_runtime_status(session)
    for message in processing_runtime["blockers"]:
        blockers.append({
            "key": "processing_runtime",
            "label": "处理方式",
            "message": message,
        })

    screen_runtime = conversation_screen.vision_runtime_status(session)
    for message in screen_runtime["blockers"]:
        blockers.append({
            "key": "screen_context_runtime",
            "label": "屏幕上下文",
            "message": message,
        })

    connector_ok = not bool(policy.get("connector_permissions"))
    if not connector_ok:
        blockers.append({
            "key": "connector_runtime",
            "label": "连接器权限",
            "message": "Conversation read-only connector runtime 尚未接线；当前不能把非空 connector permission 伪装成已生效。",
        })

    share_ok = policy["share_privacy"] == "OFF"
    if not share_ok:
        blockers.append({
            "key": "share_privacy_runtime",
            "label": "屏幕共享保护",
            "message": "现有 Private Overlay 仍属于 Interview Live 路径；Conversation 还没有独立 runtime 证明，因此当前必须保持 OFF。",
        })

    screen_ok = (
        policy["screen_context"] == "OFF"
        or (policy["screen_context"] == "MANUAL" and not screen_runtime["blockers"])
    )

    human_ok = policy["human_assistance"] != "HUMAN_ALLOWED"
    if not human_ok:
        blockers.append({
            "key": "human_assistance_runtime",
            "label": "Human Assistance",
            "message": "Conversation Human Coach runtime 尚未接线；当前只能使用 HUMAN_FORBIDDEN 或 HUMAN_PRACTICE_ONLY。",
        })

    pack_inputs = _pack_inputs(space)
    for skipped in pack_inputs["skipped_sources"]:
        warnings.append({
            "key": "source_not_ready",
            "label": "带入来源",
            "message": f"“{skipped.get('title') or skipped['id']}” 当前不是 READY，本场 Session Pack 会明确跳过它。",
        })
    for note_id in pack_inputs["missing_quick_note_ids"]:
        warnings.append({
            "key": "quick_note_missing",
            "label": "Quick Note",
            "message": f"Quick Note {note_id} 已不存在，本场不会冻结它。",
        })
    if session["capture_mode"] == "TRANSCRIPT" and policy["participant_consent_status"] == "NOT_RECORDED":
        warnings.append({
            "key": "participant_consent_not_recorded",
            "label": "参与者同意状态",
            "message": "你已确认当前场景允许转写，但尚未记录参与者同意状态；成竹不会自行推断或验证该状态。",
        })
    if session["capture_mode"] == "TRANSCRIPT" and policy["participant_transparency_plan"] == "NOT_RECORDED":
        warnings.append({
            "key": "participant_transparency_not_recorded",
            "label": "透明告知计划",
            "message": "尚未记录你将如何让参与者知道正在使用转写/辅助。成竹当前不会自动发送 chat notice 或添加 watermark。",
        })

    context_fingerprint = _preflight_context_fingerprint(
        session, space, pack_inputs, policy, processing_runtime, screen_runtime
    )
    if record_fingerprint and session["status"] == "UPCOMING":
        state = dict(session.get("state") or {})
        state["preflight_context_fingerprint"] = context_fingerprint
        store.update("conversation_session", session_id, {
            "state": state,
            "updated_at": store.now(),
        })

    session_goals = _goals_for_session(session)
    selected_source_count = len(space.get("selected_source_ids") or [])
    ready_source_count = len(pack_inputs["sources"])
    selected_note_count = len(space.get("selected_quick_note_ids") or [])
    ready_note_count = len(pack_inputs["quick_notes"])
    participant_consent_ok = (
        session["capture_mode"] != "TRANSCRIPT"
        or policy["participant_consent_status"] != "NOT_RECORDED"
    )
    participant_transparency_ok = (
        session["capture_mode"] != "TRANSCRIPT"
        or policy["participant_transparency_plan"] != "NOT_RECORDED"
    )
    ai_ok = not (
        session["processing_mode"] == "OFF"
        and policy["ai_assistance"] != "AI_FORBIDDEN"
    )

    items = [
        {"key": "goal", "label": "本次目标", "value": space.get("default_goal") or "可在会中补充", "ok": True},
        {"key": "mode", "label": "帮助方式", "value": session["assistance_mode"], "ok": True},
        {"key": "capture", "label": "记录方式", "value": session["capture_mode"], "ok": consent_ok},
        {"key": "processing", "label": "处理方式", "value": session["processing_mode"], "ok": not processing_runtime["blockers"]},
        {"key": "stt_route", "label": "当前 STT 数据路径", "value": (
            "REMOTE_POSSIBLE" if processing_runtime["main_audio_remote_possible"] else "LOCAL_ONLY"
        ), "ok": not (session["processing_mode"] == "LOCAL" and processing_runtime["main_audio_remote_possible"])},
        {"key": "retention", "label": "转写保留", "value": f"{retention.get('preset', 'STANDARD')} · {retention.get('transcript_days', 30)}d", "ok": True},
        {"key": "sources", "label": "带入来源", "value": f"{ready_source_count}/{selected_source_count} Ready", "ok": ready_source_count == selected_source_count},
        {"key": "quick_notes", "label": "Quick Notes", "value": f"{ready_note_count}/{selected_note_count} available", "ok": ready_note_count == selected_note_count},
        {"key": "connectors", "label": "连接器权限", "value": len(policy.get("connector_permissions") or []), "ok": connector_ok},
        {"key": "participant_consent", "label": "参与者同意状态（用户报告）", "value": policy["participant_consent_status"], "ok": participant_consent_ok},
        {"key": "participant_transparency", "label": "参与者透明告知（用户计划）", "value": policy["participant_transparency_plan"], "ok": participant_transparency_ok},
        {"key": "screen", "label": "屏幕上下文", "value": (
            f"{policy['screen_context']} · {screen_runtime['route']}"
            if policy["screen_context"] == "MANUAL"
            else policy["screen_context"]
        ), "ok": screen_ok},
        {"key": "ai", "label": "AI Assistance", "value": policy["ai_assistance"], "ok": ai_ok},
        {"key": "ai_behavior", "label": "AI 自动行为", "value": (
            "AUTO_GUIDANCE_AND_EXTRACTION" if ai_behavior["automatic_transcript_guidance"]
            else "MANUAL_ONLY" if ai_behavior["manual_ask"]
            else "DISABLED"
        ), "ok": True},
        {"key": "human", "label": "Human Assistance", "value": policy["human_assistance"], "ok": human_ok},
        {"key": "share", "label": "屏幕共享保护", "value": policy["share_privacy"], "ok": share_ok},
        {"key": "writeback", "label": "外部写回", "value": policy["external_writeback"], "ok": True},
    ]
    return {
        "session": session,
        "space": space,
        "items": items,
        "blockers": blockers,
        "warnings": warnings,
        "context_fingerprint": context_fingerprint,
        "policy": policy,
        "resolved_ai_behavior": ai_behavior,
        "processing_runtime": processing_runtime,
        "screen_runtime": screen_runtime,
        "pack_preview": {
            "goal_ids": list(session.get("goal_ids") or []),
            "selected_source_ids": list(space.get("selected_source_ids") or []),
            "selected_quick_note_ids": list(space.get("selected_quick_note_ids") or []),
            "sources": [
                {
                    "material_id": source.get("material_id") or "",
                    "version_id": source.get("version_id") or "",
                    "title": source.get("title") or "",
                    "kind": source.get("kind") or "",
                    "usage": source.get("usage") or "",
                    "content_hash": source.get("content_hash") or "",
                    "is_personal_evidence": bool(source.get("is_personal_evidence")),
                }
                for source in pack_inputs["sources"]
            ],
            "skipped_sources": list(pack_inputs["skipped_sources"]),
            "quick_notes": [
                {"id": note.get("id") or "", "title": note.get("title") or ""}
                for note in pack_inputs["quick_notes"]
            ],
            "missing_quick_note_ids": list(pack_inputs["missing_quick_note_ids"]),
            "participants_count": int(store.scalar(
                "SELECT COUNT(*) FROM conversation_participant WHERE space_id = ?",
                (space["id"],),
            ) or 0),
            "confirmed_items_count": len(_confirmed_context_items(space["id"])),
            "expression_profile": _expression_profile(),
            "resolved_ai_behavior": ai_behavior,
            "processing_runtime": processing_runtime,
            "screen_runtime": screen_runtime,
            "policy": {
                **policy,
                "capture_mode": session["capture_mode"],
                "processing_mode": session["processing_mode"],
                "assistance_mode": session["assistance_mode"],
            },
        },
        "privacy_note": "记录、转写与第三方数据应遵循当前场景、组织政策与适用规则；参与者同意状态与透明告知计划仅来自用户报告，成竹不会自行验证、推断或自动通知其他参与者；也不会自动共享、自动发送或自动写入外部系统。",
    }


def _confirmed_context_items(space_id: str) -> list[dict[str, Any]]:
    return store.select(
        "conversation_item",
        where="space_id = ? AND review_status IN ('USER_CONFIRMED','USER_EDITED','SOURCE_CONFIRMED') "
              "AND state NOT IN ('SUPERSEDED')",
        params=(space_id,),
        order="created_at DESC",
        limit=100,
    )


def _conversation_item_provenance_ref(item: dict[str, Any]) -> dict[str, Any]:
    """Stable provenance edge from a Guidance/Ask result to Conversation truth."""
    return {
        "kind": "CONVERSATION_ITEM",
        "id": str(item.get("id") or ""),
        "space_id": str(item.get("space_id") or ""),
        "session_id": str(item.get("session_id") or ""),
        "review_status": str(item.get("review_status") or ""),
        "state": str(item.get("state") or ""),
        "visibility": str(item.get("visibility") or "PRIVATE"),
    }


def _confirmed_item_source_refs(item: dict[str, Any]) -> list[dict[str, Any]]:
    refs = [dict(ref) for ref in (item.get("source_refs") or [])]
    item_id = str(item.get("id") or "")
    if item_id and not any(
        str(ref.get("kind") or "") == "CONVERSATION_ITEM"
        and str(ref.get("id") or "") == item_id
        for ref in refs
    ):
        refs.insert(0, _conversation_item_provenance_ref(item))
    return refs


def freeze_pack(
    session_id: str,
    *,
    share_privacy_runtime: Optional[dict[str, Any]] = None,
    connector_runtime: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    session = require_session(session_id)
    space = require_space(session["space_id"])
    existing = store.select("conversation_session_pack", where="session_id = ?", params=(session_id,), limit=1)
    if existing:
        return existing[0]
    selected_notes: list[dict[str, Any]] = []
    for note_id in space.get("selected_quick_note_ids") or []:
        note = store.get("quick_note", str(note_id))
        if note:
            selected_notes.append({"id": note["id"], "title": note.get("title", ""), "content": note.get("content", ""), "kind": "USER_NOTE"})
    participants = store.select("conversation_participant", where="space_id = ?", params=(space["id"],), order="created_at ASC")
    selected_sources: list[dict[str, Any]] = []
    skipped_sources: list[dict[str, str]] = []
    for source_id in space.get("selected_source_ids") or []:
        ready = materials.ready_text(str(source_id))
        if ready:
            selected_sources.append(ready)
        else:
            raw = store.get("material", str(source_id))
            skipped_sources.append({"id": str(source_id), "title": (raw or {}).get("title", ""), "reason": "NOT_READY"})

    payload = {
        "contract": "v2.0-R1",
        "space": {"id": space["id"], "profile": space["profile"], "title": space["title"]},
        "goal_ids": session.get("goal_ids") or [],
        "selected_source_ids": space.get("selected_source_ids") or [],
        "sources": selected_sources,
        "skipped_sources": skipped_sources,
        "quick_notes": selected_notes,
        "confirmed_items": _confirmed_context_items(space["id"]),
        "participants": participants,
        "session_brief": {
            "title": session.get("title") or space.get("title") or "",
            "scheduled_at": session.get("scheduled_at"),
            "goal": frozen_goals[0]["title"] if frozen_goals else "",
            "goals": [
                {
                    "id": goal["id"],
                    "title": goal["title"],
                    "outcome_definition": goal.get("outcome_definition") or "",
                    "priority": goal.get("priority") or 0,
                }
                for goal in frozen_goals
            ],
            "agenda": list(prepared.get("agenda") or []),
            "expected_questions": list(prepared.get("expected_questions") or []),
            "open_threads": [
                {
                    "id": thread.get("id") or "",
                    "kind": thread.get("kind") or "",
                    "text": thread.get("text") or "",
                    "owner_id": thread.get("owner_id") or "",
                    "source_refs": list(thread.get("source_refs") or []),
                }
                for thread in (prepared.get("open_threads") or [])
            ],
            "unresolved_count": int((prepared.get("brief") or {}).get("unresolved_count") or 0),
            "known_participants": int((prepared.get("brief") or {}).get("known_participants") or 0),
            "contribution_candidates": list(prepared.get("contribution_candidates") or []),
        },
        "expression_profile": _expression_profile(),
        "resolved_ai_behavior": resolved_ai_behavior(_normalize_session_policy(session.get("policy"))),
        "processing_runtime": processing_runtime_status(session),
        "screen_runtime": conversation_screen.vision_runtime_status(session),
        "connector_runtime": (
            dict(connector_runtime)
            if isinstance(connector_runtime, dict)
            else conversation_integrations.resolve_session_permissions(
                list(_normalize_session_policy(session.get("policy")).get("connector_permissions") or [])
            )
        ),
        "share_privacy_runtime": (
            dict(share_privacy_runtime)
            if isinstance(share_privacy_runtime, dict)
            else share_privacy_runtime_status(session)
        ),
        "runtime_provenance": dict(session.get("runtime_provenance") or {}),
        "policy": {
            "capture_mode": session["capture_mode"],
            "processing_mode": session["processing_mode"],
            "assistance_mode": session["assistance_mode"],
            "consent_ack": bool(session["consent_ack"]),
            "external_writeback": "REVIEW_REQUIRED",
        },
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    row = {
        "id": store.new_id("cpack_"),
        "session_id": session_id,
        "space_id": space["id"],
        "payload": payload,
        "digest": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "created_at": store.now(),
    }
    store.insert("conversation_session_pack", row)
    store.update("conversation_session", session_id, {"pack_id": row["id"], "updated_at": store.now()})
    return store.get("conversation_session_pack", row["id"]) or row


def start_session(session_id: str) -> dict[str, Any]:
    check = preflight(session_id)
    if check["blockers"]:
        raise ValueError(check["blockers"][0]["message"])
    session = check["session"]
    if session["status"] == "ENDED":
        raise ValueError("已结束的会话不能重新开始")
    if session["status"] == "UPCOMING":
        # Freeze the actual runtime/build identity at Session Start. Do not
        # backfill provenance onto already-running historical Sessions after an
        # application update.
        runtime_provenance = runtime_build_provenance.current_build_provenance()
        store.update("conversation_session", session_id, {
            "runtime_provenance": runtime_provenance,
            "updated_at": store.now(),
        })
        session = require_session(session_id)
    share_runtime = share_privacy_runtime_status(session, share_privacy_runtime_proof)
    if share_runtime["requested"] == "PRIVATE_OVERLAY" and not share_runtime["verified"]:
        raise ValueError(
            "PRIVATE_OVERLAY 需要桌面端在开始前确认 Electron content protection 已启用；当前 runtime proof 缺失或无效。"
        )
    pack = freeze_pack(
        session_id,
        share_privacy_runtime=share_runtime,
        connector_runtime=check["connector_runtime"],
    )
    ts = store.now()
    store.update("conversation_session", session_id, {"status": "ACTIVE", "started_at": session.get("started_at") or ts, "updated_at": ts})
    return {"session": require_session(session_id), "pack": pack}


def update_session(session_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    session = require_session(session_id)
    clean: dict[str, Any] = {}
    if "assistance_mode" in patch:
        clean["assistance_mode"] = _require_choice(str(patch["assistance_mode"]), ASSISTANCE_MODES, "帮助方式")
    if "consent_ack" in patch and session["status"] == "UPCOMING":
        clean["consent_ack"] = bool(patch["consent_ack"])
    if "capture_mode" in patch and session["status"] == "UPCOMING":
        clean["capture_mode"] = _require_choice(str(patch["capture_mode"]), CAPTURE_MODES, "记录方式")
    if "processing_mode" in patch and session["status"] == "UPCOMING":
        clean["processing_mode"] = _require_choice(str(patch["processing_mode"]), PROCESSING_MODES, "处理方式")
    if clean:
        clean["updated_at"] = store.now()
        store.update("conversation_session", session_id, clean)
    return require_session(session_id)


def _frozen_pack_payload(session: dict[str, Any]) -> dict[str, Any]:
    pack_id = str(session.get("pack_id") or "")
    row = store.get("conversation_session_pack", pack_id) if pack_id else None
    if row is None:
        rows = store.select(
            "conversation_session_pack",
            where="session_id = ?",
            params=(session["id"],),
            order="created_at DESC",
            limit=1,
        )
        row = rows[0] if rows else None
    payload = (row or {}).get("payload") if row else None
    return dict(payload) if isinstance(payload, dict) else {}


def conversation_state(session_id: str) -> dict[str, Any]:
    """Derived Conversation State read model; never a second truth store."""
    session = require_session(session_id)
    raw = dict(session.get("state") or {})
    status = str(session.get("status") or "")
    phase = "PREPARE" if status == "UPCOMING" else "PARTICIPATE" if status == "ACTIVE" else "CONTINUE" if status == "ENDED" else status
    items = store.select(
        "conversation_item",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
        limit=200,
    )
    threads = store.select(
        "conversation_open_thread",
        where="space_id = ? AND status = 'OPEN'",
        params=(session["space_id"],),
        order="created_at DESC",
        limit=100,
    )
    return {
        "phase": phase,
        "current_topic": str(raw.get("current_topic") or ""),
        "user_speaking": bool(raw.get("user_speaking", False)),
        "direct_question_pending": bool(raw.get("direct_question_pending", False)),
        "audience_context": dict(raw.get("audience_context") or {}),
        "items": [
            {
                "id": item["id"],
                "type": item["type"],
                "state": item["state"],
                "title": item["title"],
                "review_status": item["review_status"],
            }
            for item in items
        ],
        "open_threads": [
            {"id": thread["id"], "kind": thread["kind"], "text": thread["text"], "owner_id": thread.get("owner_id") or ""}
            for thread in threads
        ],
        "last_guidance_id": str(raw.get("last_guidance_id") or ""),
    }


def session_context(session_id: str) -> dict[str, Any]:
    """Small Live read model derived from the frozen Session Pack.

    It deliberately omits full source bodies; Manual Ask can query them through
    the backend without dumping the whole private pack into the renderer.
    """
    session = require_session(session_id)
    payload = _frozen_pack_payload(session)
    pack_row = store.get("conversation_session_pack", str(session.get("pack_id") or "")) if session.get("pack_id") else None
    sources = [
        {
            "material_id": source.get("material_id") or "",
            "version_id": source.get("version_id") or "",
            "title": source.get("title") or "",
            "kind": source.get("kind") or "",
            "usage": source.get("usage") or "",
            "content_hash": source.get("content_hash") or "",
            "is_personal_evidence": bool(source.get("is_personal_evidence")),
        }
        for source in payload.get("sources") or []
    ]
    notes = [
        {"id": note.get("id") or "", "title": note.get("title") or ""}
        for note in payload.get("quick_notes") or []
    ]
    participants = []
    for p in payload.get("participants") or []:
        counterparty = p.get("counterparty_state") or {}
        if not isinstance(counterparty, dict):
            counterparty = {}
        participants.append({
            "id": p.get("id") or "",
            "display_name": p.get("display_name") or "",
            "role": p.get("role") or "",
            "organization": p.get("organization") or "",
            "counterparty_state": {
                "known_explicit": dict(counterparty.get("known_explicit") or {}),
                "source_refs": list(counterparty.get("source_refs") or []),
                "confidence": float(counterparty.get("confidence") or 0.0),
                "temporary_inferences": list(counterparty.get("temporary_inferences") or []),
                "unknown": list(counterparty.get("unknown") or []),
            },
        })
    return {
        "session_id": session_id,
        "conversation_state": conversation_state(session_id),
        "space": payload.get("space") or {"id": session["space_id"]},
        "brief": payload.get("session_brief") or {},
        "sources": sources,
        "quick_notes": notes,
        "participants": participants,
        "expression_profile": payload.get("expression_profile") or {},
        "resolved_ai_behavior": payload.get("resolved_ai_behavior") or resolved_ai_behavior(_normalize_session_policy(session.get("policy"))),
        "processing_runtime": payload.get("processing_runtime") or {},
        "screen_runtime": payload.get("screen_runtime") or {},
        "connector_runtime": payload.get("connector_runtime") or conversation_integrations.resolve_session_permissions(
            list(_normalize_session_policy(session.get("policy")).get("connector_permissions") or [])
        ),
        "share_privacy_runtime": payload.get("share_privacy_runtime") or share_privacy_runtime_status(session),
        "runtime_provenance": payload.get("runtime_provenance") or session.get("runtime_provenance") or {},
        "policy": payload.get("policy") or _normalize_session_policy(session.get("policy")),
        "pack_digest": str((pack_row or {}).get("digest") or ""),
    }


def screen_context(session_id: str, limit: int = 20) -> list[dict[str, Any]]:
    require_session(session_id)
    return conversation_screen.list_context(session_id, limit)


def capture_screen_context(session_id: str, *, region: str = "configured") -> dict[str, Any]:
    session = require_session(session_id)
    payload = _frozen_pack_payload(session)
    frozen_runtime = dict(payload.get("screen_runtime") or {})
    return conversation_screen.capture_manual(
        session,
        region=region,
        frozen_runtime=frozen_runtime,
    )


def _query_tokens(text: str) -> set[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return set()
    for ch in "？?，,。；;：:/\\|()（）[]【】":
        normalized = normalized.replace(ch, " ")
    tokens = {x for x in normalized.split() if len(x) >= 2}
    if len(normalized.replace(" ", "")) >= 2:
        tokens.add(normalized.replace(" ", ""))
    return tokens


def _text_match_score(question: str, haystack: str) -> int:
    q = str(question or "").strip().lower()
    h = str(haystack or "").lower()
    if not q or not h:
        return 0

    q_tokens = _query_tokens(q)
    # Distinctive alphanumeric tokens such as 50x, v2, sha256, Q4 or 30%
    # carry factual identity. Only use *real segmented tokens* here: _query_tokens
    # also adds a compact no-space token for CJK substring matching, and treating
    # that synthetic token as a required numeric identity would incorrectly
    # reject legitimate queries such as "offline migration v2".
    segmented = q
    for ch in "？?，,。；;：:/\\|()（）[]【】":
        segmented = segmented.replace(ch, " ")
    base_tokens = {x for x in segmented.split() if len(x) >= 2}
    distinctive = {
        token for token in base_tokens
        if any(ch.isdigit() for ch in token)
    }
    if distinctive and any(token not in h for token in distinctive):
        return 0

    score = 4 if q in h else 0
    matched = 0
    for token in q_tokens:
        if token and token in h:
            score += 1
            matched += 1

    # For multi-token questions without an exact phrase, require more than one
    # meaningful overlap. This keeps Manual Ask precision-biased and avoids a
    # single generic word turning unrelated frozen context into "grounded".
    if not score:
        return 0
    if q not in h and len(q_tokens) >= 2 and matched < 2:
        return 0
    return score


def ask(session_id: str, question: str) -> dict[str, Any]:
    """Source-aware local recall. It never invents an answer when no source matches."""
    session = require_session(session_id)
    question = str(question or "").strip()
    if not question:
        raise ValueError("问题不能为空")
    tokens = {x.lower() for x in question.replace("？", " ").replace("?", " ").replace("，", " ").split() if len(x) >= 2}
    confirmed = _confirmed_context_items(session["space_id"])
    ranked: list[tuple[int, dict[str, Any]]] = []
    for item in confirmed:
        haystack = " ".join([
            str(item.get("title") or ""),
            str(item.get("detail") or ""),
            str(item.get("source_excerpt") or ""),
        ])
        lexical = _text_match_score(question, haystack)
        if lexical:
            ranked.append((lexical + 8, float(item.get("updated_at") or 0), {
                "id": item.get("id") or "",
                "kind": "CONFIRMED_ITEM",
                "authority": "CONFIRMED_TRUTH",
                "title": str(item.get("title") or "")[:1000],
                "excerpt": str(item.get("source_excerpt") or item.get("detail") or item.get("title") or "")[:500],
                "item_type": item.get("type") or "",
                "state": item.get("state") or "",
                "review_status": item.get("review_status") or "",
                "source_refs": _confirmed_item_source_refs(item),
            }))

    # 2) Ready source versions frozen when the session started.
    for source in pack.get("sources") or []:
        text_value = str(source.get("text") or "")
        haystack = " ".join([str(source.get("title") or ""), text_value])
        lexical = _text_match_score(question, haystack)
        if lexical:
            q_lower = question.lower()
            pos = text_value.lower().find(q_lower)
            excerpt_start = max(0, pos - 120) if pos >= 0 else 0
            excerpt = text_value[excerpt_start:excerpt_start + 500]
            ranked.append((lexical + 5, 0.0, {
                "id": str(source.get("material_id") or source.get("version_id") or ""),
                "kind": "FROZEN_SOURCE",
                "authority": "PERSONAL_EVIDENCE" if source.get("is_personal_evidence") else "REFERENCE_SOURCE",
                "title": str(source.get("title") or "本场来源")[:300],
                "excerpt": excerpt,
                "item_type": "",
                "state": "",
                "review_status": "",
                "source_refs": [{
                    "kind": "DOCUMENT",
                    "id": str(source.get("material_id") or ""),
                    "version_id": str(source.get("version_id") or ""),
                    "content_hash": str(source.get("content_hash") or ""),
                    "visibility": "PRIVATE",
                }],
            }))

    # 3) User-authored frozen notes are usable context, but explicitly not evidence.
    for note in pack.get("quick_notes") or []:
        haystack = " ".join([str(note.get("title") or ""), str(note.get("content") or "")])
        lexical = _text_match_score(question, haystack)
        if lexical:
            ranked.append((lexical + 3, 0.0, {
                "id": str(note.get("id") or ""),
                "kind": "QUICK_NOTE",
                "authority": "USER_NOTE_NOT_EVIDENCE",
                "title": str(note.get("title") or "Quick Note")[:300],
                "excerpt": str(note.get("content") or "")[:500],
                "item_type": "",
                "state": "",
                "review_status": "",
                "source_refs": [{"kind": "QUICK_NOTE", "id": str(note.get("id") or ""), "visibility": "PRIVATE"}],
            }))

    # 4) Manual screen observations are source-aware but never confirmed truth.
    for observation in conversation_screen.list_context(session_id, limit=40):
        lexical = _text_match_score(question, str(observation.get("text") or ""))
        if lexical:
            ranked.append((lexical + 2, float(observation.get("created_at") or 0), {
                "id": observation.get("id") or "",
                "kind": "SCREEN_CONTEXT",
                "authority": "OBSERVED_NOT_CONFIRMED",
                "title": "本场屏幕观察",
                "excerpt": str(observation.get("text") or "")[:500],
                "item_type": "",
                "state": "",
                "review_status": "",
                "source_refs": [{
                    "kind": "SCREEN_CONTEXT",
                    "id": observation.get("id") or "",
                    "session_id": session_id,
                    "timestamp": observation.get("created_at"),
                    "image_hash": observation.get("image_hash") or "",
                    "vision_model": observation.get("vision_model") or "",
                    "vision_route": observation.get("vision_route") or "",
                    "visibility": "PRIVATE",
                }],
            }))

    # 5) The current-session transcript supports catch-up, but remains observation.
    transcript = store.select(
        "conversation_transcript_segment",
        where="session_id = ?",
        params=(session_id,),
        order="created_at DESC",
        limit=120,
    )
    for seg in transcript:
        lexical = _text_match_score(question, str(seg.get("text") or ""))
        if lexical:
            ranked.append((lexical + 1, float(seg.get("created_at") or 0), {
                "id": seg.get("id") or "",
                "kind": "TRANSCRIPT_SEGMENT",
                "authority": "OBSERVED_NOT_CONFIRMED",
                "title": "本场转写",
                "excerpt": str(seg.get("text") or "")[:500],
                "item_type": "",
                "state": "",
                "review_status": "",
                "source_refs": [{
                    "kind": "TRANSCRIPT_SEGMENT",
                    "id": seg.get("id") or "",
                    "session_id": session_id,
                    "timestamp": seg.get("created_at"),
                    "visibility": "PRIVATE",
                }],
            }))

    ranked.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    matches = [match for _, _, match in ranked[:6]]
    if not matches:
        return {
            "answer": "没有在本场冻结来源、已确认历史、屏幕观察或当前转写中找到足够直接的可追溯内容。",
            "matches": [],
            "grounded": False,
        }
    return {
        "answer": "找到可追溯的相关记录：" + "；".join(item["title"] for item in matches[:3]),
        "matches": matches,
        "grounded": True,
    }


def _recall_for_topic(space_id: str, topic: str) -> Optional[dict[str, Any]]:
    """Small deterministic retrieval fallback for local/offline runtime."""
    topic = str(topic or "").strip().lower()
    if not topic:
        return None
    tokens = {x for x in topic.replace("/", " ").replace("-", " ").split() if len(x) >= 2}
    if not tokens:
        tokens = {topic}
    best: tuple[int, dict[str, Any]] | None = None
    for item in _confirmed_context_items(space_id):
        haystack = " ".join([str(item.get("title") or ""), str(item.get("detail") or ""), str(item.get("source_excerpt") or "")]).lower()
        score = sum(1 for token in tokens if token in haystack)
        if score and (best is None or score > best[0]):
            best = (score, item)
    return best[1] if best else None


OPEN_THREAD_ITEM_TYPES = {"OpenQuestion", "Risk", "Objection"}
THREAD_CONFIRMED_REVIEW = {"USER_CONFIRMED", "USER_EDITED", "SOURCE_CONFIRMED"}


def _thread_for_item(item: dict[str, Any]) -> Optional[dict[str, Any]]:
    # Scan the item's own session, not an arbitrary latest-500 window across
    # the entire Space. A long-lived Space must never re-create an older Thread
    # just because 500 newer projections have been stored.
    for thread in store.select(
        "conversation_open_thread",
        where="space_id = ? AND session_id = ?",
        params=(item["space_id"], item["session_id"]),
        order="created_at DESC",
    ):
        for ref in thread.get("source_refs") or []:
            if str(ref.get("kind") or "") == "CONVERSATION_ITEM" and str(ref.get("id") or "") == item["id"]:
                return thread
    return None


def _sync_open_thread(item: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Project reviewed unresolved items into the longitudinal Open Thread view.

    AI_EXTRACTED candidates never become persistent threads by themselves.
    The Conversation Item remains the truth object; the thread is only a
    continuity/read-model projection with a provenance edge back to that item.
    """
    if item.get("type") not in OPEN_THREAD_ITEM_TYPES:
        return None

    existing = _thread_for_item(item)
    active = (
        item.get("review_status") in THREAD_CONFIRMED_REVIEW
        and item.get("state") not in {"DONE", "SUPERSEDED", "UNKNOWN"}
    )
    now = store.now()
    item_ref = {
        "kind": "CONVERSATION_ITEM",
        "id": item["id"],
        "session_id": item.get("session_id") or "",
        "visibility": "PRIVATE",
    }
    source_refs = [item_ref, *list(item.get("source_refs") or [])]

    if active:
        if existing:
            store.update("conversation_open_thread", existing["id"], {
                "kind": item["type"],
                "text": item["title"],
                "owner_id": item.get("owner_id") or "",
                "status": "OPEN",
                "source_refs": source_refs,
                "resolved_at": None,
            })
            return store.get("conversation_open_thread", existing["id"])
        row = {
            "id": store.new_id("cot_"),
            "space_id": item["space_id"],
            "session_id": item.get("session_id") or "",
            "kind": item["type"],
            "text": item["title"],
            "owner_id": item.get("owner_id") or "",
            "status": "OPEN",
            "source_refs": source_refs,
            "created_at": now,
            "resolved_at": None,
        }
        store.insert("conversation_open_thread", row)
        return store.get("conversation_open_thread", row["id"])

    if existing and existing.get("status") == "OPEN":
        store.update("conversation_open_thread", existing["id"], {
            "status": "RESOLVED",
            "resolved_at": now,
            "text": item["title"],
            "owner_id": item.get("owner_id") or "",
            "source_refs": source_refs,
        })
        return store.get("conversation_open_thread", existing["id"])
    return existing


def resolve_open_thread(thread_id: str) -> dict[str, Any]:
    thread = store.get("conversation_open_thread", thread_id)
    if thread is None:
        raise ValueError("Open Thread 不存在")
    if thread.get("status") != "OPEN":
        return thread

    item_id = ""
    for ref in thread.get("source_refs") or []:
        if str(ref.get("kind") or "") == "CONVERSATION_ITEM":
            item_id = str(ref.get("id") or "")
            break
    if not item_id:
        raise ValueError("Open Thread 缺少对应 Conversation Item provenance，不能直接关闭")

    item = require_item(item_id)
    if item.get("space_id") != thread.get("space_id"):
        raise ValueError("Open Thread provenance 与当前 Space 不一致")
    review_item(item_id, "RESOLVE")
    refreshed = store.get("conversation_open_thread", thread_id)
    if refreshed is None:
        raise ValueError("Open Thread 关闭后读取失败")
    return refreshed


def add_item(
    session_id: str,
    *,
    item_type: str,
    title: str,
    state: str = "PROPOSED",
    detail: str = "",
    owner_id: str = "",
    speaker_id: str = "",
    due_at: str = "",
    source_refs: Optional[list[dict[str, Any]]] = None,
    source_excerpt: str = "",
    confidence: float = 0.0,
    epistemic_status: str = "UNKNOWN",
    review_status: str = "AI_EXTRACTED",
    supersedes_id: str = "",
) -> dict[str, Any]:
    session = require_session(session_id)
    item_type = item_type if item_type in ITEM_TYPES else item_type.title()
    if item_type not in ITEM_TYPES:
        raise ValueError(f"事项类型不支持：{item_type}")
    state = _require_choice(state, ITEM_STATES, "事项状态")
    review_status = _require_choice(review_status, REVIEW_STATUSES, "审核状态")
    epistemic_status = _require_choice(epistemic_status, EPISTEMIC_STATUSES, "认知状态")
    refs = list(source_refs or [])
    if state == "AGREED" and not (refs and review_status in {"USER_CONFIRMED", "USER_EDITED", "SOURCE_CONFIRMED"}):
        raise ValueError("Decision 升级为 AGREED 需要来源与明确确认")
    if state == "COMMITTED" and not (owner_id and refs and review_status in {"USER_CONFIRMED", "USER_EDITED", "SOURCE_CONFIRMED"}):
        raise ValueError("Commitment 升级为 COMMITTED 需要 owner、来源与明确确认")
    title = str(title or "").strip()
    if not title:
        raise ValueError("事项内容不能为空")
    ts = store.now()
    prediction = {}
    if review_status == "AI_EXTRACTED":
        # Freeze the model/rule candidate before any Continue review mutates
        # type/state/owner/time truth. Evaluation must compare against this
        # immutable snapshot rather than the later reviewed row.
        prediction = {
            "type": item_type,
            "state": state,
            "title": title[:1000],
            "owner_id": str(owner_id or "")[:120],
            "due_at": str(due_at or temporal.get("normalized_datetime") or "")[:120],
            "time_semantics": temporal,
            "source_refs": refs,
            "confidence": max(0.0, min(1.0, float(confidence or 0.0))),
            "captured_at": ts,
        }
    row = {
        "id": store.new_id("ci_"),
        "space_id": session["space_id"],
        "session_id": session_id,
        "type": item_type,
        "state": state,
        "title": title[:1000],
        "detail": str(detail or "")[:5000],
        "speaker_id": str(speaker_id or "")[:120],
        "owner_id": str(owner_id or "")[:120],
        "due_at": str(due_at or "")[:120],
        "source_refs": refs,
        "source_excerpt": str(source_excerpt or "")[:3000],
        "confidence": max(0.0, min(1.0, float(confidence or 0.0))),
        "epistemic_status": epistemic_status,
        "review_status": review_status,
        "prediction": prediction,
        "supersedes_id": str(supersedes_id or "")[:120],
        "visibility": "PRIVATE",
        "created_at": ts,
        "updated_at": ts,
    }
    store.insert("conversation_item", row)
    return require_item(row["id"])


def review_item(item_id: str, action: str, patch: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    item = require_item(item_id)
    action = str(action or "").upper()
    patch = dict(patch or {})
    update: dict[str, Any] = {}
    if action == "CONFIRM":
        update["review_status"] = "USER_CONFIRMED"
        if item["type"] == "Decision" and item["state"] == "PROPOSED":
            if not item.get("source_refs"):
                raise ValueError("Decision 确认前需要来源")
            update["state"] = "AGREED"
        elif item["type"] in {"Commitment", "Task"} and item["state"] == "PROPOSED":
            owner = str(patch.get("owner_id") or item.get("owner_id") or "")
            if not owner or not item.get("source_refs"):
                raise ValueError("Commitment 确认前需要 owner 与来源")
            update["owner_id"] = owner
            update["state"] = "COMMITTED"
    elif action == "EDIT":
        for key in ("title", "detail", "owner_id", "speaker_id", "due_at", "source_excerpt"):
            if key in patch:
                update[key] = patch[key]
        update["review_status"] = "USER_EDITED"
    elif action == "REJECT":
        update.update({"review_status": "USER_REJECTED", "state": "UNKNOWN"})
    elif action == "DONE":
        if item["state"] != "COMMITTED":
            raise ValueError("只有 COMMITTED 事项才能标记 DONE")
        update["state"] = "DONE"
        update["review_status"] = "USER_CONFIRMED"
    elif action == "SUPERSEDE":
        update["state"] = "SUPERSEDED"
        update["review_status"] = "USER_CONFIRMED"
        if patch.get("supersedes_id"):
            update["supersedes_id"] = str(patch["supersedes_id"])
    else:
        raise ValueError("审核动作不支持")
    update["updated_at"] = store.now()
    store.update("conversation_item", item_id, update)
    return require_item(item_id)


def continue_summary(session_id: str) -> dict[str, Any]:
    session = require_session(session_id)
    items = store.select("conversation_item", where="session_id = ?", params=(session_id,), order="created_at ASC")
    decisions = [i for i in items if i["type"] == "Decision" and i["state"] == "AGREED"]
    commitments = [i for i in items if i["type"] in {"Commitment", "Task"} and i["state"] in {"COMMITTED", "DONE"}]
    open_questions = [i for i in items if i["type"] == "OpenQuestion" and i["state"] not in {"DONE", "SUPERSEDED"}]
    candidates = [i for i in items if i["review_status"] == "AI_EXTRACTED"]
    next_focus = None
    if open_questions:
        next_focus = {"kind": "OPEN_QUESTION", "title": open_questions[0]["title"], "source_ref": open_questions[0]["id"]}
    else:
        owed = [i for i in commitments if i["state"] == "COMMITTED" and i.get("owner_id") in {"me", "SELF", "我"}]
        if owed:
            next_focus = {"kind": "COMMITMENT", "title": owed[0]["title"], "source_ref": owed[0]["id"]}
    return {
        "session": session,
        "decisions": decisions,
        "commitments": commitments,
        "open_questions": open_questions,
        "candidates": candidates,
        "next_focus": next_focus,
        "review_required": len(candidates),
    }


def end_session(session_id: str) -> dict[str, Any]:
    session = require_session(session_id)
    ts = store.now()
    if session["status"] != "ENDED":
        store.update("conversation_session", session_id, {"status": "ENDED", "ended_at": ts, "updated_at": ts})
    return continue_summary(session_id)


def _score(body: dict[str, Any]) -> OpportunityScore:
    keys = {
        "relevance", "novelty", "provenance_strength", "role_relevance", "goal_relevance", "urgency",
        "decision_impact", "interruption_cost", "already_mentioned", "uncertainty", "social_risk",
        "stale_context_risk",
    }
    values = {key: float(body.get(key) or 0.0) for key in keys}
    return OpportunityScore(**values)


def _persist_guidance(
    session_id: str,
    *,
    kind: str,
    action: str,
    text: str,
    source_refs: list[dict[str, Any]],
    status: str,
    reason: str = "",
    score: Optional[OpportunityScore] = None,
    origin: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    ts = store.now()
    row = {
        "id": store.new_id("ge_"),
        "session_id": session_id,
        "candidate_id": store.new_id("gc_"),
        "kind": kind,
        "expression_action": action,
        "text": text,
        "source_refs": source_refs,
        "status": status,
        "reason": reason,
        "score": {"value": score.value, **score.__dict__} if score else {},
        "origin": dict(origin or {}),
        "user_action": "NONE",
        "rendered_at": ts if status == "SHOWN" else None,
        "created_at": ts,
    }
    store.insert("conversation_guidance_event", row)
    saved = store.get("conversation_guidance_event", row["id"]) or row
    session = require_session(session_id)
    state = dict(session.get("state") or {})
    if status == "SHOWN":
        state["last_guidance_id"] = row["id"]
        store.update("conversation_session", session_id, {"state": state, "updated_at": ts})
    return _guidance_view(saved)


def _space_guidance_kinds(session: dict[str, Any]) -> set[str]:
    space = require_space(session["space_id"])
    config = SPACE_PROFILES.get(str(space.get("profile") or ""), {})
    return {str(kind) for kind in (config.get("guidance") or [])}


def _guidance_kind_allowed(session: dict[str, Any], kind: str) -> bool:
    # Direct questions and critical factual risk remain universal safety/value
    # lanes. Other proactive kinds must respect the selected Profile template.
    if kind in {"ANSWER_CUE", "RISK"}:
        return True
    return kind in _space_guidance_kinds(session)


def _delivery_cue(session: dict[str, Any], body: dict[str, Any]) -> str:
    # COMPATIBILITY/CONTRACT:
    # The v2.0-R1 runtime boundary freezes the Expression Profile into the
    # Session Pack; Live delivery cues must keep using the frozen profile for
    # this Session even if the user changes the global「我的表达」mid-session.
    # Fall back to the live profile only when no pack has been frozen yet
    # (e.g. preflight previews), so the pack remains the single authority
    # once a Session is ACTIVE.
    frozen = (_frozen_pack_payload(session) or {}).get("expression_profile") or {}
    expression = frozen or _expression_profile()
    audience = {
        "role": str(body.get("audience_role") or "").strip(),
        "priority": str(body.get("audience_priority") or "").strip(),
        "concern": str(body.get("audience_concern") or "").strip(),
    }
    focus = str(body.get("delivery_focus") or "").strip()
    mode = str(session.get("assistance_mode") or "BALANCED").upper()

    parts: list[str] = []
    if bool(expression.get("conclusion_first")):
        parts.append("先给结论")
    shape = str(expression.get("shape") or "").strip().lower()
    if shape == "bullet":
        parts.append("用 2–3 个要点展开")
    elif shape:
        parts.append(f"沿用表达结构 {shape}")

    seconds = expression.get("target_seconds")
    if isinstance(seconds, (int, float)) and seconds > 0:
        parts.append(f"控制在约 {int(seconds)} 秒")

    if mode == "PRESENTATION":
        parts.append("先主张，再给一条最强证据，最后回到下一步或 Q&A")
    elif mode == "ONE_ON_ONE":
        parts.append("先确认共同目标，再区分已知/未知，最后给出可执行 follow-up")

    if audience["role"]:
        parts.append(f"面向 {audience['role']} 只保留与其明确职责相关的内容")
    if audience["priority"]:
        parts.append(f"优先回应对方明确优先级：{audience['priority']}")
    if audience["concern"]:
        parts.append(f"显式处理对方已表达 concern：{audience['concern']}")
    if focus:
        parts.append(f"本次表达重点：{focus}")

    if not parts:
        parts = ["一句结论 + 一条有来源的依据 + 一个明确下一步"]
    return "；".join(parts)[:1200]


def _source_visibility_allows_guidance(source_refs: list[dict[str, Any]]) -> bool:
    blocked = {"BLOCKED", "NO_GUIDANCE", "HIDDEN"}
    return not any(str(ref.get("visibility") or "").upper() in blocked for ref in source_refs)


def _suggestion_budget_exhausted(session_id: str, mode: str, now: Optional[float] = None) -> bool:
    budgets = {"QUIET": 0, "BALANCED": 3, "ACTIVE": 6, "PRESENTATION": 4, "ONE_ON_ONE": 3}
    budget = budgets.get(mode, 3)
    if budget <= 0:
        return True
    cutoff = float(now if now is not None else store.now()) - 60.0
    shown = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event "
        "WHERE session_id = ? AND status = 'SHOWN' AND created_at >= ? "
        "AND reason NOT IN ('DIRECT_QUESTION','CRITICAL_RISK')",
        (session_id, cutoff),
    ) or 0)
    return shown >= budget


def _recent_duplicate_guidance(session_id: str, text: str, seconds: float = 90.0) -> bool:
    text = str(text or "").strip()
    if not text:
        return False
    return bool(store.select(
        "conversation_guidance_event",
        where="session_id = ? AND status = 'SHOWN' AND text = ? AND created_at >= ?",
        params=(session_id, text, store.now() - seconds),
        order="created_at DESC",
        limit=1,
    ))


def evaluate_guidance(session_id: str, body: dict[str, Any]) -> dict[str, Any]:
    session = require_session(session_id)
    if session["status"] != "ACTIVE":
        raise ValueError("只有进行中的会话可以生成实时提示")
    state = dict(session.get("state") or {})
    current_topic = str(body.get("current_topic") or "").strip()[:500]
    if current_topic:
        state["current_topic"] = current_topic
        store.update("conversation_session", session_id, {"state": state, "updated_at": store.now()})

    source_refs = list(body.get("source_refs") or [])
    direct_question = str(body.get("direct_question") or "").strip()
    if direct_question:
        event = _persist_guidance(
            session_id,
            kind="ANSWER_CUE",
            action=ExpressionAction.ANSWER.value,
            text=str(body.get("answer_cue") or "先直接回答问题，再补一条有来源的事实。")[:1200],
            source_refs=source_refs,
            status="SHOWN",
            reason="DIRECT_QUESTION",
        )
        return {"guidance": event, "suppressed": None}

    if bool(body.get("user_speaking")):
        event = _persist_guidance(
            session_id, kind="CONTRIBUTION_OPPORTUNITY", action=ExpressionAction.SILENT.value,
            text="", source_refs=source_refs, status="SUPPRESSED", reason="USER_SPEAKING",
        )
        return {"guidance": None, "suppressed": "USER_SPEAKING", "event": event}

    mode = str(session.get("assistance_mode") or "BALANCED").upper()
    candidate_text = str(body.get("candidate_text") or "").strip()
    if candidate_text:
        if not source_refs:
            event = _persist_guidance(
                session_id, kind="CONTRIBUTION_OPPORTUNITY", action=ExpressionAction.SILENT.value,
                text="", source_refs=[], status="SUPPRESSED", reason="NO_SOURCE",
            )
            return {"guidance": None, "suppressed": "NO_SOURCE", "event": event}
        score = _score(body)
        threshold = {"QUIET": float("inf"), "BALANCED": 2.5, "ACTIVE": 1.5, "PRESENTATION": 2.5, "ONE_ON_ONE": 3.0}.get(mode, 2.5)
        if score.value < threshold:
            event = _persist_guidance(
                session_id, kind="CONTRIBUTION_OPPORTUNITY", action=ExpressionAction.SILENT.value,
                text="", source_refs=source_refs, status="SUPPRESSED", reason="BELOW_THRESHOLD", score=score,
            )
            return {"guidance": None, "suppressed": "BELOW_THRESHOLD", "event": event}
        event = _persist_guidance(
            session_id, kind="CONTRIBUTION_OPPORTUNITY", action=ExpressionAction.ADD_TALKING_POINT.value,
            text=candidate_text[:1200], source_refs=source_refs, status="SHOWN", reason="HIGH_VALUE_OPPORTUNITY", score=score,
        )
        return {"guidance": event, "suppressed": None}

    recall = _recall_for_topic(session["space_id"], state.get("current_topic") or "")
    budget_exhausted = _suggestion_budget_exhausted(session_id, mode)
    if mode != "QUIET" and not budget_exhausted and _guidance_kind_allowed(session, "RECALL") and recall:
        refs = _confirmed_item_source_refs(recall)
        if refs and _source_visibility_allows_guidance(refs):
            event = _persist_guidance(
                session_id, kind="RECALL", action=ExpressionAction.RECALL.value,
                text=recall["title"], source_refs=refs, status="SHOWN", reason="TOPIC_RECALL",
            )
            return {"guidance": event, "suppressed": None}

    open_questions = store.select(
        "conversation_item",
        where="space_id = ? AND type = 'OpenQuestion' AND state NOT IN ('DONE','SUPERSEDED')",
        params=(session["space_id"],), order="created_at DESC", limit=1,
    )
    if mode != "QUIET" and open_questions:
        item = open_questions[0]
        event = _persist_guidance(
            session_id, kind="QUESTION", action=ExpressionAction.ASK_QUESTION.value,
            text=item["title"], source_refs=item.get("source_refs") or [], status="SHOWN", reason="OPEN_QUESTION",
        )
        return {"guidance": event, "suppressed": None}

    event = _persist_guidance(
        session_id, kind="RECALL", action=ExpressionAction.SILENT.value,
        text="", source_refs=[], status="SUPPRESSED", reason="NO_HIGH_VALUE_GUIDANCE",
    )
    return {"guidance": None, "suppressed": "NO_HIGH_VALUE_GUIDANCE", "event": event}


DIRECT_QUESTION_DETECTOR_VERSION = "heuristic-v1"


DIRECT_QUESTION_DETECTOR_VERSION = "heuristic-v1"


def _looks_like_direct_question(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return False
    if "?" in normalized or "？" in normalized:
        return True
    if normalized.endswith(("吗", "呢", "么")):
        return True
    head = normalized[:80]
    zh_markers = (
        "为什么", "怎么", "如何", "是否", "能不能", "可以不可以",
        "有没有", "哪个", "哪一个", "谁", "什么时候", "何时", "多少",
    )
    en_markers = (
        "what ", "why ", "how ", "who ", "when ", "which ",
        "can you ", "could you ", "do you ", "did you ", "is there ", "are there ",
    )
    return any(marker in head for marker in zh_markers) or any(head.startswith(marker) for marker in en_markers)


def direct_question_prediction(
    text: str,
    *,
    channel: str = "PRIMARY_AUDIO",
    ai_assistance: str = "AI_ALLOWED",
) -> dict[str, Any]:
    """Return the detector decision that must be frozen with a final transcript.

    Eligibility reflects the runtime policy that existed at capture time. A
    PRIMARY_AUDIO row from an AI_FORBIDDEN session must not enter detector
    precision/recall merely because the text could be classified offline.
    The version string is part of evaluation provenance; historical rows must
    never be reclassified by a newer detector during label export.
    """
    normalized_channel = str(channel or "PRIMARY_AUDIO").upper()
    normalized_policy = str(ai_assistance or "").upper()
    eligible = (
        normalized_channel != "SELF_MIC"
        and normalized_policy in {"AI_ALLOWED", "AI_EXPECTED"}
    )
    return {
        "eligible": eligible,
        "predicted": bool(eligible and _looks_like_direct_question(text)),
        "detector_version": DIRECT_QUESTION_DETECTOR_VERSION,
        "channel": normalized_channel,
        "ai_assistance": normalized_policy,
    }


def guidance_from_transcript(
    session_id: str,
    text: str,
    *,
    channel: str = "PRIMARY_AUDIO",
    frozen_direct_question: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Conservative automatic guidance from a final Conversation ASR segment.

    PRIMARY_AUDIO may trigger a direct-question cue or one sourced proactive
    recall/opportunity. SELF_MIC only updates the topic; it never interrupts
    the user with an automatic proactive card.
    """
    session = require_session(session_id)
    if session["status"] != "ACTIVE":
        return None
    state = dict(session.get("state") or {})
    state["current_topic"] = str(text or "").strip()[:500]
    store.update("conversation_session", session_id, {"state": state, "updated_at": store.now()})

    normalized_channel = str(channel or "PRIMARY_AUDIO").upper()
    if frozen_direct_question is None:
        direct_question = direct_question_prediction(
            cleaned,
            channel=normalized_channel,
            ai_assistance=policy["ai_assistance"],
        )
    else:
        direct_question = dict(frozen_direct_question)
        frozen_valid = (
            isinstance(direct_question.get("eligible"), bool)
            and isinstance(direct_question.get("predicted"), bool)
            and bool(str(direct_question.get("detector_version") or "").strip())
            and str(direct_question.get("channel") or "").upper() == normalized_channel
            and str(direct_question.get("ai_assistance") or "").upper() == policy["ai_assistance"]
        )
        if not frozen_valid:
            # A capture path that cannot prove the exact detector decision must
            # not silently recompute and then claim the new result was the one
            # frozen with the transcript.
            return None
    if not direct_question["eligible"]:
        return None

    # Direct questions are first-class and remain allowed in Quiet mode. Use
    # only pre-existing/frozen context as the answer cue source; the just-saved
    # transcript question itself is not an answer.
    if direct_question["predicted"]:
        result = ask(session_id, cleaned)
        useful = next(
            (
                match for match in result.get("matches") or []
                if match.get("authority") != "OBSERVED_NOT_CONFIRMED"
            ),
            None,
        )
        if useful:
            refs = list(useful.get("source_refs") or [])
            if refs and not _source_visibility_allows_guidance(refs):
                useful = None
        if useful:
            answer_text = {
                "CONFIRMED_TRUTH": "已确认历史",
                "PERSONAL_EVIDENCE": "本场个人证据",
                "REFERENCE_SOURCE": "本场参考来源",
                "USER_NOTE_NOT_EVIDENCE": "本场 Quick Note（非证据）",
            }.get(str(useful.get("authority") or ""), "可追溯来源")
            cue = f"{answer_text}：{useful.get('title') or ''}"
            excerpt = str(useful.get("excerpt") or "").strip()
            if excerpt and excerpt != useful.get("title"):
                cue += f" — {excerpt[:260]}"
            refs = list(useful.get("source_refs") or [])
        else:
            cue = "这是一个直接问题；本场冻结来源里没有足够直接的可追溯答案。先回答已知部分，并明确不确定项。"
            refs = []

        recent = store.select(
            "conversation_guidance_event",
            where="session_id = ? AND reason = 'TRANSCRIPT_DIRECT_QUESTION' AND text = ? AND created_at >= ?",
            params=(session_id, cue, store.now() - 20.0),
            order="created_at DESC",
            limit=1,
        )
        if recent:
            _persist_transcript_silence(
                session_id,
                session=session,
                transcript_segment_id=transcript_segment_id,
                channel=normalized_channel,
                reason="TRANSCRIPT_DUPLICATE_DIRECT_QUESTION",
                decision_class="ARBITER",
                kind="ANSWER_CUE",
                source_refs=refs,
            )
            return None
        return _persist_guidance(
            session_id,
            kind="ANSWER_CUE",
            action=ExpressionAction.ANSWER.value,
            text=cue[:1200],
            source_refs=refs,
            status="SHOWN",
            reason="TRANSCRIPT_DIRECT_QUESTION",
            origin=_transcript_auto_origin(
                transcript_segment_id=transcript_segment_id,
                channel=normalized_channel,
                session=session,
            ),
        )

    mode = str(session.get("assistance_mode") or "BALANCED").upper()
    if mode == "QUIET":
        _persist_transcript_silence(
            session_id,
            session=session,
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            reason="TRANSCRIPT_MODE_QUIET",
            decision_class="MODE_FORCED",
        )
        return None
    if _suggestion_budget_exhausted(session_id, mode):
        _persist_transcript_silence(
            session_id,
            session=session,
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            reason="TRANSCRIPT_SUGGESTION_BUDGET",
            decision_class="ARBITER",
        )
        return None
    refs = list(recall.get("source_refs") or [])
    if not refs:
        return None
    recent = store.select(
        "conversation_guidance_event",
        where="session_id = ? AND kind = 'RECALL' AND text = ? AND created_at >= ?",
        params=(session_id, recall["title"], store.now() - 45.0),
        order="created_at DESC",
        limit=1,
    )
    if not useful:
        _persist_transcript_silence(
            session_id,
            session=session,
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            reason="TRANSCRIPT_NO_GROUNDED_OPPORTUNITY",
            decision_class="ARBITER",
        )
        return None

    refs = list(useful.get("source_refs") or [])
    if str(useful.get("authority") or "") == "CONFIRMED_TRUTH":
        item_id = str(useful.get("id") or "")
        item = store.get("conversation_item", item_id) if item_id else None
        if item and str(item.get("space_id") or "") == str(session.get("space_id") or ""):
            refs = _confirmed_item_source_refs(item)
    if not refs or not _source_visibility_allows_guidance(refs):
        _persist_transcript_silence(
            session_id,
            session=session,
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            reason="TRANSCRIPT_SOURCE_NOT_ELIGIBLE",
            decision_class="PROVENANCE_FORCED",
            source_refs=refs,
        )
        return None

    authority = str(useful.get("authority") or "")
    if authority == "CONFIRMED_TRUTH":
        if not _guidance_kind_allowed(session, "RECALL"):
            _persist_transcript_silence(
                session_id,
                session=session,
                transcript_segment_id=transcript_segment_id,
                channel=normalized_channel,
                reason="TRANSCRIPT_PROFILE_GUIDANCE_NOT_ALLOWED",
                decision_class="PROFILE_FORCED",
                kind="RECALL",
                source_refs=refs,
            )
            return None
        kind = "RECALL"
        action = ExpressionAction.RECALL.value
        cue = str(useful.get("title") or "")[:1200]
        reason = "TRANSCRIPT_TOPIC_RECALL"
    else:
        if _guidance_kind_allowed(session, "CONTRIBUTION_OPPORTUNITY"):
            kind = "CONTRIBUTION_OPPORTUNITY"
            reason = "TRANSCRIPT_SOURCE_OPPORTUNITY"
        elif _guidance_kind_allowed(session, "TALKING_POINT"):
            kind = "TALKING_POINT"
            reason = "TRANSCRIPT_SOURCE_TALKING_POINT"
        else:
            _persist_transcript_silence(
                session_id,
                session=session,
                transcript_segment_id=transcript_segment_id,
                channel=normalized_channel,
                reason="TRANSCRIPT_PROFILE_GUIDANCE_NOT_ALLOWED",
                decision_class="PROFILE_FORCED",
                kind="CONTRIBUTION_OPPORTUNITY",
                source_refs=refs,
            )
            return None
        action = ExpressionAction.ADD_TALKING_POINT.value
        cue = str(useful.get("excerpt") or useful.get("title") or "")[:1200]

    if not cue:
        _persist_transcript_silence(
            session_id,
            session=session,
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            reason="TRANSCRIPT_EMPTY_CUE",
            decision_class="ARBITER",
            kind=kind,
            source_refs=refs,
        )
        return None
    if _recent_duplicate_guidance(session_id, cue, seconds=45.0):
        _persist_transcript_silence(
            session_id,
            session=session,
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            reason="TRANSCRIPT_DUPLICATE_GUIDANCE",
            decision_class="ARBITER",
            kind=kind,
            source_refs=refs,
        )
        return None
    return _persist_guidance(
        session_id,
        kind="RECALL",
        action=ExpressionAction.RECALL.value,
        text=recall["title"],
        source_refs=refs,
        status="SHOWN",
        reason=reason,
        origin=_transcript_auto_origin(
            transcript_segment_id=transcript_segment_id,
            channel=normalized_channel,
            session=session,
        ),
    )

def record_human_coach_cue(
    session_id: str,
    *,
    text: str = "",
    coach_session_id: str,
    voice_id: str = "",
) -> dict[str, Any]:
    """Persist Human Coach advice as auditable Guidance, never as truth/evidence."""
    session = require_session(session_id)
    policy = _normalize_session_policy(session.get("policy"))
    if session.get("status") != "ACTIVE":
        raise ValueError("Conversation Session 未处于进行中")
    if policy["human_assistance"] != "HUMAN_ALLOWED":
        raise ValueError("本场 Human Assistance policy 不允许人工教练")
    refs = [{
        "kind": "HUMAN_COACH_SESSION",
        "id": str(coach_session_id or ""),
        "voice_id": str(voice_id or ""),
        "visibility": "PRIVATE",
        "is_evidence": False,
    }]
    return _persist_guidance(
        session_id,
        kind="HUMAN_COACH",
        action="HUMAN_ADVICE",
        text=(str(text or "").strip() or ("语音教练建议" if voice_id else "人工教练建议"))[:1200],
        source_refs=refs,
        status="SHOWN",
        reason="HUMAN_COACH",
    )


def guidance_history(session_id: str, limit: int = 30) -> list[dict[str, Any]]:
    require_session(session_id)
    return store.select(
        "conversation_guidance_event",
        where="session_id = ?",
        params=(session_id,),
        order="created_at DESC",
        limit=max(1, min(100, int(limit))),
    )


GUIDANCE_FEEDBACK_LABELS = {
    "USEFUL",
    "NOT_USEFUL",
    "WRONG",
    "SOURCE_WRONG",
    "INTERRUPTING",
    "TOO_EARLY",
    "TOO_LATE",
    "ALREADY_KNEW",
}
MISSED_MOMENT_LABELS = {
    "SHOULD_HAVE_RECALLED",
    "SHOULD_HAVE_WARNED_RISK",
    "SHOULD_HAVE_ASKED",
    "SHOULD_HAVE_SURFACED_SOURCE",
    "OTHER",
}
SESSION_FEEDBACK_LABELS = {
    "CONTINUE_HELPED_NEXT_PREP",
    "CONTINUE_PARTLY_HELPED",
    "CONTINUE_DID_NOT_HELP",
    "WOULD_REUSE_SPACE",
    "WOULD_NOT_REUSE_SPACE",
}


def _feedback_event(
    session: dict[str, Any],
    *,
    kind: str,
    label: str,
    detail: str = "",
    guidance_id: str = "",
    context: Optional[dict[str, Any]] = None,
    source_refs: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    row = {
        "id": store.new_id("cfe_"),
        "space_id": session["space_id"],
        "session_id": session["id"],
        "guidance_id": guidance_id or None,
        "kind": str(kind or "")[:80],
        "label": str(label or "")[:120],
        "detail": str(detail or "")[:4000],
        "context": dict(context or {}),
        "source_refs": list(source_refs or []),
        "created_at": store.now(),
    }
    store.insert("conversation_feedback_event", row)
    return store.get("conversation_feedback_event", row["id"]) or row


def record_guidance_feedback(guidance_id: str, label: str, detail: str = "") -> dict[str, Any]:
    guidance = store.get("conversation_guidance_event", guidance_id)
    if not guidance:
        raise ValueError("实时提示不存在")
    if guidance.get("status") != "SHOWN":
        raise ValueError("只有实际显示给用户的 Guidance 才能做人类质量标注")
    normalized = str(label or "").upper()
    if normalized not in GUIDANCE_FEEDBACK_LABELS:
        raise ValueError("Guidance 反馈标签不支持")
    session = require_session(guidance["session_id"])
    return _feedback_event(
        session,
        kind="GUIDANCE_QUALITY",
        label=normalized,
        detail=detail,
        guidance_id=guidance_id,
        context={
            "guidance_kind": guidance.get("kind") or "",
            "expression_action": guidance.get("expression_action") or "",
            "reason": guidance.get("reason") or "",
            "text": guidance.get("text") or "",
            "status": guidance.get("status") or "",
            "user_action": guidance.get("user_action") or "NONE",
        },
        source_refs=list(guidance.get("source_refs") or []),
    )


def record_missed_moment(
    session_id: str,
    label: str,
    detail: str = "",
    *,
    current_topic: str = "",
    source_refs: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    session = require_session(session_id)
    normalized = str(label or "").upper()
    if normalized not in MISSED_MOMENT_LABELS:
        raise ValueError("Missed Moment 标签不支持")
    return _feedback_event(
        session,
        kind="MISSED_MOMENT",
        label=normalized,
        detail=detail,
        context={
            "current_topic": str(current_topic or "")[:500],
            "profile": session.get("template") or "",
            "assistance_mode": session.get("assistance_mode") or "",
            "status": session.get("status") or "",
        },
        source_refs=source_refs,
    )


def record_session_feedback(session_id: str, label: str, detail: str = "") -> dict[str, Any]:
    session = require_session(session_id)
    if session.get("status") != "ENDED":
        raise ValueError("Session outcome 反馈只能在会话结束后记录")
    normalized = str(label or "").upper()
    if normalized not in SESSION_FEEDBACK_LABELS:
        raise ValueError("Session 反馈标签不支持")
    return _feedback_event(
        session,
        kind="SESSION_OUTCOME",
        label=normalized,
        detail=detail,
        context={
            "profile": session.get("template") or "",
            "assistance_mode": session.get("assistance_mode") or "",
            "capture_mode": session.get("capture_mode") or "",
            "processing_mode": session.get("processing_mode") or "",
            "status": session.get("status") or "",
        },
    )


def feedback_events(
    *,
    session_id: str = "",
    space_id: str = "",
    limit: int = 500,
) -> list[dict[str, Any]]:
    if session_id:
        require_session(session_id)
        return store.select(
            "conversation_feedback_event",
            where="session_id = ?",
            params=(session_id,),
            order="created_at DESC",
            limit=max(1, min(2000, int(limit))),
        )
    if space_id:
        require_space(space_id)
        return store.select(
            "conversation_feedback_event",
            where="space_id = ?",
            params=(space_id,),
            order="created_at DESC",
            limit=max(1, min(2000, int(limit))),
        )
    return store.select(
        "conversation_feedback_event",
        order="created_at DESC",
        limit=max(1, min(2000, int(limit))),
    )


def evaluation_export(space_id: str = "") -> dict[str, Any]:
    if space_id:
        require_space(space_id)
    events = feedback_events(space_id=space_id, limit=2000)
    guidance_labels = [event for event in events if event.get("kind") == "GUIDANCE_QUALITY"]
    missed = [event for event in events if event.get("kind") == "MISSED_MOMENT"]
    session_labels = [event for event in events if event.get("kind") == "SESSION_OUTCOME"]
    label_counts: dict[str, int] = {}
    for event in events:
        key = f"{event.get('kind')}:{event.get('label')}"
        label_counts[key] = label_counts.get(key, 0) + 1
    return {
        "kind": "CONVERSATION_BETA_EVALUATION_EXPORT",
        "contract": "v2.1-R1",
        "scope": {"space_id": space_id or "ALL_LOCAL_SPACES"},
        "evidence_boundary": {
            "storage": "LOCAL_PRODUCT_DB",
            "remote_telemetry": False,
            "human_labels": True,
            "synthetic_or_dogfood_labels_are_not_pmf": True,
            "interpretation": "These events are explicit human/dogfood labels, not automatic precision or PMF claims.",
        },
        "summary": {
            "feedback_events": len(events),
            "guidance_quality_labels": len(guidance_labels),
            "missed_moments": len(missed),
            "session_outcome_labels": len(session_labels),
            "label_counts": label_counts,
        },
        "events": events,
    }


def set_guidance_action(guidance_id: str, action: str) -> dict[str, Any]:
    row = store.get("conversation_guidance_event", guidance_id)
    if not row:
        raise ValueError("实时提示不存在")
    action = str(action or "").upper()
    if action not in {"EXPANDED", "PINNED", "DISMISSED", "SNOOZED", "USED", "NONE"}:
        raise ValueError("提示动作不支持")
    store.update("conversation_guidance_event", guidance_id, {"user_action": action})
    return store.get("conversation_guidance_event", guidance_id) or row


def space_detail(space_id: str) -> dict[str, Any]:
    space = require_space(space_id)
    goals = store.select("conversation_goal", where="space_id = ?", params=(space_id,), order="priority DESC, created_at ASC")
    sessions = list_sessions(space_id)
    participants = store.select("conversation_participant", where="space_id = ?", params=(space_id,), order="created_at ASC")
    items = store.select("conversation_item", where="space_id = ?", params=(space_id,), order="created_at DESC", limit=200)
    threads = store.select("conversation_open_thread", where="space_id = ? AND status = 'OPEN'", params=(space_id,), order="created_at DESC")
    return {
        **space,
        "goals": goals,
        "sessions": sessions,
        "participants": participants,
        "decisions": [i for i in items if i["type"] == "Decision"],
        "commitments": [i for i in items if i["type"] in {"Commitment", "Task"}],
        "open_questions": [i for i in items if i["type"] == "OpenQuestion"],
        "threads": threads,
    }


def prepare_space(space_id: str) -> dict[str, Any]:
    detail = space_detail(space_id)
    active = [i for i in detail["commitments"] if i["state"] not in {"DONE", "SUPERSEDED"}]
    unresolved = [i for i in detail["open_questions"] if i["state"] not in {"DONE", "SUPERSEDED"}]
    decisions = [i for i in detail["decisions"] if i["state"] == "AGREED"]
    next_sessions = [s for s in detail["sessions"] if s["status"] == "UPCOMING"]
    next_sessions.sort(key=lambda s: s.get("scheduled_at") or float("inf"))
    return {
        "space": {k: detail[k] for k in ("id", "profile", "title", "description", "default_goal", "default_mode", "selected_source_ids", "selected_quick_note_ids")},
        "goals": detail["goals"],
        "next_session": next_sessions[0] if next_sessions else None,
        "open_commitments": active,
        "open_questions": unresolved,
        "related_decisions": decisions[:12],
        "participants": detail["participants"],
        "selected_sources": detail.get("selected_source_ids") or [],
        "selected_quick_notes": detail.get("selected_quick_note_ids") or [],
    }



def search_items(
    *,
    query: str = "",
    item_type: str = "",
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Global Conversation search over item truth with provenance context.

    Results always carry Space, Session, review/state and source refs so the
    command/search surface cannot become an ungrounded AI answer box.
    """
    q = str(query or "").strip()
    requested = str(item_type or "").strip()
    allowed_types = {
        "Decision", "Commitment", "Task", "Deadline", "Risk", "Assumption",
        "OpenQuestion", "Proposal", "Objection", "Metric", "Status",
    }
    params: list[Any] = []
    clauses = ["1=1"]

    if requested:
        if requested == "Commitment":
            clauses.append("i.type IN ('Commitment','Task')")
        else:
            if requested not in allowed_types:
                raise ValueError("不支持的 Conversation Item 类型")
            clauses.append("i.type = ?")
            params.append(requested)

    if q:
        like = f"%{q}%"
        clauses.append("(i.title LIKE ? OR i.detail LIKE ? OR i.source_excerpt LIKE ?)")
        params.extend([like, like, like])

    params.append(max(1, min(200, int(limit))))
    rows = store.rows(
        "SELECT i.*, sp.title AS space_title, sp.profile AS space_profile, "
        "s.title AS session_title, s.started_at AS session_started_at, "
        "s.ended_at AS session_ended_at "
        "FROM conversation_item i "
        "JOIN conversation_space sp ON sp.id = i.space_id "
        "JOIN conversation_session s ON s.id = i.session_id "
        f"WHERE {' AND '.join(clauses)} "
        "ORDER BY i.updated_at DESC, i.created_at DESC LIMIT ?",
        tuple(params),
    )
    return rows


def export_session(session_id: str) -> dict[str, Any]:
    session = require_session(session_id)
    space = require_space(session["space_id"])
    transcript = store.select(
        "conversation_transcript_segment",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    screen_context = store.select(
        "conversation_screen_context",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    items = store.select(
        "conversation_item",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    guidance = store.select(
        "conversation_guidance_event",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    drafts = store.select(
        "conversation_draft_action",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    packs = store.select(
        "conversation_session_pack",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    human_feedback = store.select(
        "conversation_human_feedback",
        where="session_id = ?",
        params=(session_id,),
        order="created_at ASC",
    )
    confirmed = [
        item for item in items
        if item["review_status"] in {"USER_CONFIRMED", "USER_EDITED", "SOURCE_CONFIRMED"}
    ]
    candidates = [item for item in items if item["review_status"] == "AI_EXTRACTED"]
    source_manifest: list[dict[str, Any]] = []
    quick_notes: list[dict[str, Any]] = []
    for pack in packs:
        payload = dict(pack.get("payload") or {})
        for source in payload.get("sources") or []:
            source_manifest.append({
                "material_id": source.get("material_id") or "",
                "version_id": source.get("version_id") or "",
                "title": source.get("title") or "",
                "kind": source.get("kind") or "",
                "usage": source.get("usage") or "",
                "content_hash": source.get("content_hash") or "",
                "is_personal_evidence": bool(source.get("is_personal_evidence")),
            })
        for note in payload.get("quick_notes") or []:
            quick_notes.append({
                "id": note.get("id") or "",
                "title": note.get("title") or "",
                "content": note.get("content") or "",
                "kind": "USER_NOTE",
            })

    return {
        "kind": "CONVERSATION_SESSION",
        "contract": "v2.0-R1",
        "export_manifest": {
            "categories": [
                "session", "transcript", "screen_context_observations", "quick_notes", "confirmed_items",
                "unconfirmed_candidates", "guidance", "draft_actions", "source_manifest",
                "connector_snapshots", "connector_connections", "external_execution_audit", "session_packs",
                "human_feedback",
            ],
            "privacy": "LOCAL_EXPORT",
            "contains_external_secrets": False,
        },
        "space": {
            "id": space["id"],
            "title": space["title"],
            "profile": space["profile"],
        },
        "session": session,
        "transcript": transcript,
        "screen_context_observations": screen_context,
        "quick_notes": quick_notes,
        "confirmed_items": confirmed,
        "unconfirmed_candidates": candidates,
        "guidance": guidance,
        "draft_actions": drafts,
        "source_manifest": source_manifest,
        "session_packs": packs,
        "human_feedback": human_feedback,
    }


def conversation_history(limit: int = 100) -> list[dict[str, Any]]:
    rows = store.rows(
        "SELECT s.*, sp.title AS space_title, sp.profile AS space_profile "
        "FROM conversation_session s JOIN conversation_space sp ON sp.id = s.space_id "
        "WHERE s.status = 'ENDED' "
        "ORDER BY COALESCE(s.ended_at, s.started_at, s.created_at) DESC LIMIT ?",
        (max(1, min(500, int(limit))),),
    )
    out: list[dict[str, Any]] = []
    for row in rows:
        session_id = row["id"]
        row["decisions_count"] = int(store.scalar(
            "SELECT COUNT(*) FROM conversation_item WHERE session_id = ? AND type = 'Decision' AND state = 'AGREED'",
            (session_id,),
        ) or 0)
        row["commitments_count"] = int(store.scalar(
            "SELECT COUNT(*) FROM conversation_item WHERE session_id = ? AND type IN ('Commitment','Task') AND state IN ('COMMITTED','DONE')",
            (session_id,),
        ) or 0)
        row["open_questions_count"] = int(store.scalar(
            "SELECT COUNT(*) FROM conversation_item WHERE session_id = ? AND type = 'OpenQuestion' "
            "AND state NOT IN ('DONE','SUPERSEDED','UNKNOWN') AND review_status IN ('USER_CONFIRMED','USER_EDITED','SOURCE_CONFIRMED')",
            (session_id,),
        ) or 0)
        row["review_required"] = int(store.scalar(
            "SELECT COUNT(*) FROM conversation_item WHERE session_id = ? AND review_status = 'AI_EXTRACTED'",
            (session_id,),
        ) or 0)
        out.append(row)
    return out


def home_summary() -> dict[str, Any]:
    spaces = list_spaces("ACTIVE")
    if not spaces:
        return {
            "state": "EMPTY", "spaces": [], "next_session": None, "next_focus": None,
            "owed_by_me": [], "open_questions": [], "recent_change": None,
        }
    now = store.now()
    upcoming = store.select(
        "conversation_session",
        where="status = 'UPCOMING' AND scheduled_at IS NOT NULL AND scheduled_at >= ?",
        params=(now,), order="scheduled_at ASC", limit=1,
    )
    owed = store.select(
        "conversation_item",
        where="type IN ('Commitment','Task') AND state = 'COMMITTED' AND owner_id IN ('me','SELF','我')",
        order="created_at DESC", limit=8,
    )
    open_questions = store.select(
        "conversation_item",
        where="type = 'OpenQuestion' AND state NOT IN ('DONE','SUPERSEDED')",
        order="created_at DESC", limit=8,
    )
    changes = store.select(
        "conversation_item",
        where="review_status IN ('USER_CONFIRMED','USER_EDITED','SOURCE_CONFIRMED') "
              "AND state IN ('AGREED','COMMITTED','DONE','SUPERSEDED')",
        order="updated_at DESC", limit=1,
    )
    next_focus: Optional[dict[str, Any]] = None
    if upcoming:
        next_focus = {"kind": "PREPARE", "title": f"准备下一场：{upcoming[0]['title']}", "space_id": upcoming[0]["space_id"]}
    elif open_questions:
        next_focus = {"kind": "OPEN_QUESTION", "title": open_questions[0]["title"], "space_id": open_questions[0]["space_id"]}
    elif owed:
        next_focus = {"kind": "COMMITMENT", "title": owed[0]["title"], "space_id": owed[0]["space_id"]}
    return {
        "state": "ACTIVE",
        "spaces": spaces,
        "next_session": upcoming[0] if upcoming else None,
        "next_focus": next_focus,
        "owed_by_me": owed,
        "open_questions": open_questions,
        "recent_change": changes[0] if changes else None,
    }


DRAFT_ACTION_KINDS = {
    "FOLLOWUP_EMAIL_DRAFT",
    "CREATE_TASK_DRAFT",
    "CREATE_ISSUE_DRAFT",
    "UPDATE_DECISION_LOG_DRAFT",
}


def create_adhoc(
    *,
    title: str = "临时对话",
    profile: str = "PROJECT_SYNC",
    assistance_mode: str = "",
) -> dict[str, Any]:
    """Create and start an ad-hoc local session without Calendar/connectors."""
    space = create_space(title or "临时对话", profile, default_mode=assistance_mode)
    session = create_session(
        space["id"],
        title=title or "临时对话",
        capture_mode="NOTES_ONLY",
        processing_mode="LOCAL",
        assistance_mode=assistance_mode or space["default_mode"],
        consent_ack=True,
    )
    started = start_session(session["id"])
    return {"space": require_space(space["id"]), **started}


def _retention_cutoff(days: int, now: float) -> float:
    return now if days <= 0 else now - days * 86400.0


def _retention_candidates(space_id: str, policy: dict[str, Any], now_value: float) -> dict[str, list[dict[str, Any]]]:
    space = require_space(space_id)
    transcript_cutoff = _retention_cutoff(int(policy.get("transcript_days", 30) or 0), now_value)
    guidance_cutoff = _retention_cutoff(int(policy.get("guidance_days", 30) or 0), now_value)
    draft_cutoff = _retention_cutoff(int(policy.get("draft_days", 30) or 0), now_value)
    connector_cutoff = _retention_cutoff(int(policy.get("connector_snapshot_days", 30) or 0), now_value)

    transcript_rows = store.select(
        "conversation_transcript_segment",
        where="space_id = ? AND created_at <= ?",
        params=(space_id, transcript_cutoff),
    )
    screen_rows = store.select(
        "conversation_screen_context",
        where="space_id = ? AND created_at <= ?",
        params=(space_id, transcript_cutoff),
    )
    guidance_rows = store.rows(
        "SELECT g.* FROM conversation_guidance_event g "
        "JOIN conversation_session s ON s.id = g.session_id "
        "WHERE s.space_id = ? AND g.created_at <= ?",
        (space_id, guidance_cutoff),
    )
    expiring_guidance_ids = {str(row.get("id") or "") for row in guidance_rows if row.get("id")}
    dependent_feedback_rows = [
        row
        for row in store.select(
            "conversation_human_feedback",
            where="space_id = ?",
            params=(space_id,),
            order="created_at ASC",
        )
        if (
            str(row.get("kind") or "") in {"GUIDANCE", "SILENCE"}
            and str(row.get("target_id") or "") in expiring_guidance_ids
        )
    ]
    # Repair pre-fix local databases that may already contain feedback whose
    # Guidance target was deleted by an older retention run. Such rows cannot
    # be evaluated or audited and should be previewed before explicit cleanup.
    orphan_feedback_rows = store.rows(
        "SELECT hf.* FROM conversation_human_feedback hf "
        "LEFT JOIN conversation_guidance_event g "
        "ON g.id = hf.target_id AND g.session_id = hf.session_id "
        "WHERE hf.space_id = ? AND hf.kind IN ('GUIDANCE','SILENCE') AND g.id IS NULL "
        "ORDER BY hf.created_at ASC",
        (space_id,),
    )

    # Drafts that already have an external execution audit are retained.  The
    # audit row is evidence of an attempted real-world side effect and must not
    # disappear under ordinary cleanup.
    audited_draft_ids = {
        str(row.get("draft_action_id") or "")
        for row in store.select("conversation_connector_execution")
        if row.get("draft_action_id")
    }
    draft_rows = [
        row for row in store.select(
            "conversation_draft_action",
            where="space_id = ? AND created_at <= ?",
            params=(space_id, draft_cutoff),
        )
        if row["id"] not in audited_draft_ids
    ]

    selected_snapshot_ids = {
        str(value)
        for value in (space.get("selected_connector_snapshot_ids") or [])
        if str(value)
    }
    connector_rows = [
        row for row in store.select(
            "conversation_connector_snapshot",
            where="space_id = ? AND created_at <= ?",
            params=(space_id, connector_cutoff),
        )
        if row["id"] not in selected_snapshot_ids
    ]
    return {
        "transcript_segments": transcript_rows,
        # Pre-fix orphan labels are a separate preview category so cleanup is
        # visible rather than silently hidden inside another retention count.
        "orphan_human_feedback": orphan_feedback_rows,
        # Guidance/Silence feedback has meaning only while its target Guidance
        # event exists. Delete it in the same confirmed retention transaction
        # boundary instead of leaving an orphan label that exporters must skip.
        "dependent_human_feedback": dependent_feedback_rows,
        "guidance_events": guidance_rows,
        "draft_actions": draft_rows,
        "screen_context_observations": screen_rows,
        "connector_snapshots": connector_rows,
    }


def retention_preview(space_id: str, now: Optional[float] = None) -> dict[str, Any]:
    space = require_space(space_id)
    policy = dict(space.get("retention_policy") or RETENTION_PRESETS["STANDARD"])
    now_value = float(now if now is not None else store.now())
    transcript_days = int(policy.get("transcript_days", 30) or 0)
    guidance_days = int(policy.get("guidance_days", 30) or 0)
    draft_days = int(policy.get("draft_days", 30) or 0)
    transcript_count = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_transcript_segment WHERE space_id = ? AND created_at <= ?",
        (space_id, _retention_cutoff(transcript_days, now_value)),
    ) or 0)
    guidance_count = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event g "
        "JOIN conversation_session s ON s.id = g.session_id "
        "WHERE s.space_id = ? AND g.created_at <= ?",
        (space_id, _retention_cutoff(guidance_days, now_value)),
    ) or 0)
    draft_count = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_draft_action WHERE space_id = ? AND created_at <= ?",
        (space_id, _retention_cutoff(draft_days, now_value)),
    ) or 0)
    screen_count = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_screen_context WHERE space_id = ? AND created_at <= ?",
        (space_id, _retention_cutoff(transcript_days, now_value)),
    ) or 0)
    return {
        "space_id": space_id,
        "policy": policy,
        "would_delete": {
            "transcript_segments": transcript_count,
            "guidance_events": guidance_count,
            "draft_actions": draft_count,
            "screen_context_observations": screen_count,
        },
        "kept": {
            "confirmed_items": "KEEP",
            "session_packs": "KEEP",
            "provenance_tombstones": "KEEP",
            "selected_connector_snapshots": "KEEP",
            "external_execution_audit": "KEEP",
            "drafts_with_external_execution_audit": "KEEP",
            "session_level_human_feedback": "KEEP_UNTIL_SESSION_OR_SPACE_DELETE",
        },
        "dependent_cleanup": {
            "guidance_or_silence_feedback": "DELETE_WITH_TARGET_GUIDANCE",
        },
        "destructive": any((transcript_count, guidance_count, draft_count, screen_count)),
    }


def apply_retention(space_id: str, *, confirm: bool = False) -> dict[str, Any]:
    preview = retention_preview(space_id)
    if preview["destructive"] and not confirm:
        raise ValueError("Retention 会删除本地数据；请先预览并明确确认")
    policy = preview["policy"]
    now_value = store.now()
    deleted = {"transcript_segments": 0, "guidance_events": 0, "draft_actions": 0, "screen_context_observations": 0}

    table_by_category = {
        "transcript_segments": "conversation_transcript_segment",
        "orphan_human_feedback": "conversation_human_feedback",
        "dependent_human_feedback": "conversation_human_feedback",
        "guidance_events": "conversation_guidance_event",
        "draft_actions": "conversation_draft_action",
        "screen_context_observations": "conversation_screen_context",
        "connector_snapshots": "conversation_connector_snapshot",
    }
    for category, rows in candidates.items():
        table = table_by_category[category]
        for row in rows:
            deleted[category] += int(store.delete(table, row["id"]))
    return {"space_id": space_id, "deleted": deleted, "policy": policy}


def delete_session(session_id: str, *, confirmed_policy: str = "BLOCK") -> dict[str, Any]:
    session = require_session(session_id)
    if session["status"] == "ACTIVE":
        raise ValueError("进行中的会话不能删除；请先结束")
    confirmed = store.select(
        "conversation_item",
        where="session_id = ? AND review_status IN ('USER_CONFIRMED','USER_EDITED','SOURCE_CONFIRMED')",
        params=(session_id,),
        order="created_at ASC",
    )
    policy = str(confirmed_policy or "BLOCK").upper()
    if confirmed and policy != "TOMBSTONE":
        raise ValueError("这场包含已确认事项；删除前必须选择 TOMBSTONE 保留 provenance 标记")
    tombstones = 0
    # One bounded-to-session read, instead of an O(items × Space threads)
    # provenance scan for every confirmed item being deleted.
    confirmed_ids = {item["id"] for item in confirmed}
    projected_thread_ids = [
        thread["id"]
        for thread in store.select(
            "conversation_open_thread",
            where="space_id = ? AND session_id = ?",
            params=(session["space_id"], session_id),
        )
        if any(
            str(ref.get("kind") or "") == "CONVERSATION_ITEM"
            and str(ref.get("id") or "") in confirmed_ids
            for ref in (thread.get("source_refs") or [])
        )
    ]
    if confirmed:
        ts = store.now()
        with store.connect() as conn:
            for item in confirmed:
                store.insert("conversation_provenance_tombstone", {
                    "id": store.new_id("cpt_"),
                    "original_item_id": item["id"],
                    "space_id": session["space_id"],
                    "deleted_session_id": session_id,
                    "type": item["type"],
                    "title": item["title"],
                    "state": item["state"],
                    "review_status": item["review_status"],
                    "source_refs": item.get("source_refs") or [],
                    "source_excerpt": item.get("source_excerpt") or "",
                    "deleted_at": ts,
                }, conn=conn)
                tombstones += 1
            conn.execute("DELETE FROM conversation_session WHERE id = ?", (session_id,))
    else:
        store.delete("conversation_session", session_id)
    return {"deleted": True, "session_id": session_id, "provenance_tombstones": tombstones}


def create_draft_action(
    session_id: str,
    *,
    kind: str,
    title: str = "",
    content: str = "",
    target: str = "",
    source_refs: Optional[list[dict[str, Any]]] = None,
    payload: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    session = require_session(session_id)
    kind = str(kind or "").upper()
    if kind not in DRAFT_ACTION_KINDS:
        raise ValueError("DraftAction 类型不支持")
    if not (title or content):
        raise ValueError("DraftAction 不能为空")
    ts = store.now()
    row = {
        "id": store.new_id("cda_"),
        "space_id": session["space_id"],
        "session_id": session_id,
        "kind": kind,
        "title": str(title or "")[:300],
        "content": str(content or "")[:20_000],
        "target": str(target or "")[:500],
        "payload": dict(payload or {}),
        "source_refs": list(source_refs or []),
        "status": "DRAFT",
        "created_at": ts,
        "updated_at": ts,
    }
    store.insert("conversation_draft_action", row)
    return store.get("conversation_draft_action", row["id"]) or row


def list_draft_actions(space_id: str, status: str = "") -> list[dict[str, Any]]:
    require_space(space_id)
    if status:
        return store.select(
            "conversation_draft_action", where="space_id = ? AND status = ?",
            params=(space_id, status.upper()), order="created_at DESC",
        )
    return store.select("conversation_draft_action", where="space_id = ?", params=(space_id,), order="created_at DESC")


def review_draft_action(action_id: str, action: str) -> dict[str, Any]:
    row = store.get("conversation_draft_action", action_id)
    if not row:
        raise ValueError("DraftAction 不存在")
    action = str(action or "").upper()
    mapping = {"APPROVE": "APPROVED", "DISMISS": "DISMISSED", "RESET": "DRAFT"}
    if action not in mapping:
        raise ValueError("DraftAction 审核动作不支持")
    # APPROVED means the user reviewed the local draft. It deliberately does
    # not mean an external connector sent/created anything.
    store.update("conversation_draft_action", action_id, {"status": mapping[action], "updated_at": store.now()})
    return store.get("conversation_draft_action", action_id) or row


def followup_draft(session_id: str) -> dict[str, Any]:
    summary = continue_summary(session_id)
    lines = ["这场之后："]
    if summary["decisions"]:
        lines.append("Decisions：" + "；".join(x["title"] for x in summary["decisions"]))
    if summary["commitments"]:
        lines.append("Commitments：" + "；".join(x["title"] for x in summary["commitments"]))
    if summary["open_questions"]:
        lines.append("Open Questions：" + "；".join(x["title"] for x in summary["open_questions"]))
    if len(lines) == 1:
        lines.append("当前没有已确认的 Decision / Commitment；建议先完成逐项确认。")
    sources: list[dict[str, Any]] = []
    for item in summary["decisions"] + summary["commitments"] + summary["open_questions"]:
        sources.extend(item.get("source_refs") or [])
    return create_draft_action(
        session_id,
        kind="FOLLOWUP_EMAIL_DRAFT",
        title=f"{summary['session']['title']} · Follow-up",
        content="\n".join(lines),
        source_refs=sources,
    )


def synthetic_demo() -> dict[str, Any]:
    """Deterministic onboarding dry run; never persisted and never real evidence."""
    return {
        "evidence": "SYNTHETIC_DEMO",
        "scenario": "DESIGN_REVIEW",
        "title": "Android Architecture Review · Dry Run",
        "goal": "明确 offline migration 方案并确认 rollback owner",
        "steps": [
            {
                "kind": "PROPOSAL",
                "title": "Proposal ≠ Decision",
                "input": "Alex：我建议 offline sync v2。",
                "output": "建议被记录为 Proposal；没有共识证据，不会写成 AGREED。",
                "state": "PROPOSED",
            },
            {
                "kind": "RECALL",
                "title": "跨场 Recall",
                "input": "话题回到 offline migration。",
                "output": "上次已确认：offline migration 采用 v2。",
                "source": "Synthetic prior Design Review · confirmed",
            },
            {
                "kind": "CONTRIBUTION_OPPORTUNITY",
                "title": "值得补充",
                "input": "讨论数据规模时，你有一条已选来源。",
                "output": "Q4 benchmark 已覆盖 10x data scale。",
                "source": "Synthetic Benchmark Note",
            },
            {
                "kind": "SILENT",
                "title": "Stay Silent",
                "input": "你正在连续表达，且没有新的高价值信息。",
                "output": "SILENT · USER_SPEAKING",
            },
            {
                "kind": "CONTINUE",
                "title": "会后逐项确认",
                "input": "模型提取：rollback owner = 未知。",
                "output": "保留为 Open Question / 待确认；不会猜 owner，也不会自动写外部系统。",
            },
        ],
        "privacy": {
            "capture_default": "NOTES_ONLY",
            "processing_default": "LOCAL",
            "audio_retention": "OFF",
            "external_writeback": "DRAFT_ONLY_REVIEW_REQUIRED",
        },
    }


def diagnostics() -> dict[str, Any]:
    """Local-only Conversation runtime health and engineering evidence.

    Counts describe this device only. They are deliberately not interpreted
    as product-market fit or real-user validation.
    """
    from services.product import conversation_capture
    from services.storage.product_migrations import LATEST_SCHEMA_VERSION

    spaces = int(store.scalar("SELECT COUNT(*) FROM conversation_space") or 0)
    sessions = int(store.scalar("SELECT COUNT(*) FROM conversation_session") or 0)
    active_sessions = int(store.scalar("SELECT COUNT(*) FROM conversation_session WHERE status = 'ACTIVE'") or 0)
    ended_sessions = int(store.scalar("SELECT COUNT(*) FROM conversation_session WHERE status = 'ENDED'") or 0)
    transcripts = int(store.scalar("SELECT COUNT(*) FROM conversation_transcript_segment") or 0)
    transcript_eval_rows = store.rows(
        "SELECT analysis_json FROM conversation_transcript_segment "
        "WHERE is_final = 1 AND UPPER(channel) != 'SELF_MIC' ORDER BY created_at ASC"
    )
    direct_question_prediction_available = 0
    direct_question_prediction_ineligible = 0
    direct_question_prediction_unavailable = 0
    for transcript_row in transcript_eval_rows:
        analysis = transcript_row.get("analysis")
        direct = analysis.get("direct_question") if isinstance(analysis, dict) else None
        versioned = (
            isinstance(direct, dict)
            and isinstance(direct.get("eligible"), bool)
            and isinstance(direct.get("predicted"), bool)
            and bool(str(direct.get("detector_version") or "").strip())
        )
        if not versioned:
            direct_question_prediction_unavailable += 1
        elif direct.get("eligible") is True:
            direct_question_prediction_available += 1
        else:
            direct_question_prediction_ineligible += 1
    screen_observations = int(store.scalar("SELECT COUNT(*) FROM conversation_screen_context") or 0)
    confirmed_items = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_item WHERE review_status IN ('USER_CONFIRMED','USER_EDITED','SOURCE_CONFIRMED')"
    ) or 0)
    pending_items = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_item WHERE review_status = 'AI_EXTRACTED'"
    ) or 0)
    shown = int(store.scalar("SELECT COUNT(*) FROM conversation_guidance_event WHERE status = 'SHOWN'") or 0)
    suppressed = int(store.scalar("SELECT COUNT(*) FROM conversation_guidance_event WHERE status = 'SUPPRESSED'") or 0)
    guidance_origin_rows = store.rows(
        "SELECT origin_json, status FROM conversation_guidance_event ORDER BY created_at ASC"
    )
    auto_guidance_shown = 0
    auto_arbiter_silent = 0
    auto_forced_silent = 0
    guidance_without_auto_origin = 0
    for guidance_row in guidance_origin_rows:
        origin = guidance_row.get("origin")
        if not isinstance(origin, dict) or origin.get("kind") != "TRANSCRIPT_AUTO":
            guidance_without_auto_origin += 1
            continue
        decision_class = str(origin.get("decision_class") or "")
        if guidance_row.get("status") == "SHOWN":
            auto_guidance_shown += 1
        elif decision_class == "ARBITER":
            auto_arbiter_silent += 1
        else:
            auto_forced_silent += 1
    sourced_shown = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event "
        "WHERE status = 'SHOWN' AND source_refs_json NOT IN ('[]','null','')"
    ) or 0)
    drafts = int(store.scalar("SELECT COUNT(*) FROM conversation_draft_action") or 0)
    approved_drafts = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_draft_action WHERE status = 'APPROVED'"
    ) or 0)
    adopted_guidance = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event WHERE status = 'SHOWN' "
        "AND user_action IN ('USED','PINNED','EXPANDED')"
    ) or 0)
    dismissed_guidance = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event WHERE user_action = 'DISMISSED'"
    ) or 0)
    human_feedback = int(store.scalar("SELECT COUNT(*) FROM conversation_human_feedback") or 0)
    feedback_sessions = int(store.scalar(
        "SELECT COUNT(DISTINCT session_id) FROM conversation_human_feedback"
    ) or 0)
    orphan_guidance_feedback = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_human_feedback hf "
        "LEFT JOIN conversation_guidance_event g "
        "ON g.id = hf.target_id AND g.session_id = hf.session_id "
        "WHERE hf.kind IN ('GUIDANCE','SILENCE') AND g.id IS NULL"
    ) or 0)
    duplicate_suppressed = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event WHERE status = 'SUPPRESSED' "
        "AND reason = 'DUPLICATE_GUIDANCE'"
    ) or 0)
    policy_suppressed = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_guidance_event WHERE status = 'SUPPRESSED' "
        "AND reason IN ('POLICY_AI_FORBIDDEN','SOURCE_VISIBILITY_BLOCKED','SOCIAL_RISK','STALE_CONTEXT','SUGGESTION_BUDGET')"
    ) or 0)
    feedback_total = int(store.scalar("SELECT COUNT(*) FROM conversation_feedback_event") or 0)
    guidance_feedback = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_feedback_event WHERE kind = 'GUIDANCE_QUALITY'"
    ) or 0)
    missed_moments = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_feedback_event WHERE kind = 'MISSED_MOMENT'"
    ) or 0)
    session_feedback = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_feedback_event WHERE kind = 'SESSION_OUTCOME'"
    ) or 0)
    useful_labels = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_feedback_event WHERE kind = 'GUIDANCE_QUALITY' AND label = 'USEFUL'"
    ) or 0)
    wrong_labels = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_feedback_event WHERE kind = 'GUIDANCE_QUALITY' "
        "AND label IN ('WRONG','SOURCE_WRONG')"
    ) or 0)
    interrupting_labels = int(store.scalar(
        "SELECT COUNT(*) FROM conversation_feedback_event WHERE kind = 'GUIDANCE_QUALITY' AND label = 'INTERRUPTING'"
    ) or 0)
    capture = conversation_capture.status()
    return {
        "contract": "v2.0-R1",
        "schema_version": store.schema_version(),
        "expected_schema_version": LATEST_SCHEMA_VERSION,
        "capture": capture,
        "runtime": {
            "spaces": spaces,
            "sessions": sessions,
            "active_sessions": active_sessions,
            "ended_sessions": ended_sessions,
            "transcript_segments": transcripts,
            "screen_context_observations": screen_observations,
            "confirmed_items": confirmed_items,
            "pending_review_items": pending_items,
            "guidance_shown": shown,
            "guidance_suppressed": suppressed,
            "sourced_guidance_shown": sourced_shown,
            "draft_actions": drafts,
            "approved_drafts": approved_drafts,
            "guidance_adopted": adopted_guidance,
            "guidance_dismissed": dismissed_guidance,
            "explicit_human_feedback_rows": human_feedback,
            "sessions_with_explicit_feedback": feedback_sessions,
            "orphan_guidance_feedback_rows": orphan_guidance_feedback,
            "duplicate_suppressed": duplicate_suppressed,
            "policy_suppressed": policy_suppressed,
            "feedback_events": feedback_total,
            "guidance_quality_labels": guidance_feedback,
            "missed_moments": missed_moments,
            "session_outcome_labels": session_feedback,
        },
        "evaluation": {
            "human_label_ledger": {
                "total": feedback_total,
                "guidance_quality": guidance_feedback,
                "useful": useful_labels,
                "wrong_or_source_wrong": wrong_labels,
                "interrupting": interrupting_labels,
                "missed_moments": missed_moments,
                "session_outcomes": session_feedback,
                "interpretation": "Explicit local labels can support later precision/regret studies; counts alone are not quality or PMF.",
            },
            "observed_proxies": {
                "source_attribution_coverage": (sourced_shown / shown) if shown else None,
                "guidance_adoption_rate": (adopted_guidance / shown) if shown else None,
                "guidance_dismissal_rate": (dismissed_guidance / shown) if shown else None,
                "suppression_rate": (suppressed / (shown + suppressed)) if (shown + suppressed) else None,
                "duplicate_suppression_count": duplicate_suppressed,
                "review_queue_size": pending_items,
                "approved_draft_rate": (approved_drafts / drafts) if drafts else None,
            },
            "requires_human_labels": [
                "recall_precision",
                "source_attribution_accuracy",
                "direct_question_detection",
                "decision_commitment_state_precision",
                "opportunity_precision",
                "interruption_regret",
                "useful_silence_rate",
                "continue_writeback_accuracy",
                "real_cross_session_value",
                "real_user_cognitive_load",
            ],
            "direct_question_prediction_provenance": {
                "detector_version": DIRECT_QUESTION_DETECTOR_VERSION,
                "final_non_self_transcript_rows": len(transcript_eval_rows),
                "evaluation_eligible": direct_question_prediction_available,
                "explicitly_ineligible": direct_question_prediction_ineligible,
                "prediction_unavailable": direct_question_prediction_unavailable,
                "historical_reclassification": "FORBIDDEN",
            },
            "explicit_feedback_boundary": "LOCAL_EXPLICIT_SELF_REPORT; reviewer identity and authorized real-use status are not system-verified.",
            "interpretation": "Observed proxies are not precision/quality/PMF claims. Direct-question precision/recall uses only capture-time frozen predictions plus independent human actual labels; historical rows without frozen predictions stay unavailable. Local self-report rows are evidence inputs only; they are not real-user identity proof or release evidence until independently labeled and paired with an authorized pilot manifest.",
        },
        "health": {
            "database": "AVAILABLE" if store.schema_version() == LATEST_SCHEMA_VERSION else "NEEDS_ACTION",
            "capture": "AVAILABLE" if not capture["active"] else "IN_USE",
            "continuity": "AVAILABLE" if spaces > 0 else "LIMITED",
            "review_queue": "NEEDS_ACTION" if pending_items > 0 else "AVAILABLE",
            "human_feedback_integrity": "NEEDS_RETENTION_CLEANUP" if orphan_guidance_feedback > 0 else "AVAILABLE",
            "session_pack_context": "AVAILABLE",
            "retrieval": "AVAILABLE",
            "state_engine": "AVAILABLE",
            "guidance_arbiter": "AVAILABLE",
            "export_delete_integrity": "AVAILABLE",
            "processing_policy": "AVAILABLE",
            "speaker_diarization": "LIMITED_CHANNEL_ONLY",
            "external_connectors": (
                "CONNECTED"
                if integration["connected_count"] > 0
                else "ADAPTER_AVAILABLE_NOT_CONNECTED"
                if integration["registered_adapters"]
                else "NOT_CONFIGURED"
            ),
            "conversation_screen_context": "MANUAL_AND_EXPLICIT_AUTO_RUNTIME_AVAILABLE",
            "conversation_share_privacy": "DESKTOP_RUNTIME_AVAILABLE_VERIFY_AT_START",
            "conversation_human_coach": "RUNTIME_CANDIDATE_EXPLICIT_SESSION_LINK",
            "external_writeback_execution": "REVIEWED_SECOND_EXPLICIT_EXECUTION_BOUNDARY",
        },
        "evidence": {
            "engineering": "SYNTHETIC_AND_LOCAL_RUNTIME",
            "real_conversation_user_evidence": "REAL_CONVERSATION_USER_EVIDENCE_PENDING",
            "pmf": "PMF_PROVEN_FALSE",
        },
        "privacy": {
            "remote_telemetry": "OFF",
            "auto_external_writeback": "OFF",
            "speaker_biometric_identity": "OFF",
            "emotion_sentiment_profiling": "OFF",
            "hidden_intent_claims": "OFF",
            "dogfood_feedback_storage": "LOCAL_PRODUCT_DB",
            "remote_feedback_telemetry": "OFF",
        },
    }


def export_space(space_id: str) -> dict[str, Any]:
    detail = space_detail(space_id)
    items = store.select("conversation_item", where="space_id = ?", params=(space_id,), order="created_at ASC")
    transcript = store.select(
        "conversation_transcript_segment", where="space_id = ?", params=(space_id,), order="created_at ASC"
    )
    screen_context = store.select(
        "conversation_screen_context", where="space_id = ?", params=(space_id,), order="created_at ASC"
    )
    guidance = store.rows(
        "SELECT g.* FROM conversation_guidance_event g JOIN conversation_session s ON s.id = g.session_id "
        "WHERE s.space_id = ? ORDER BY g.created_at ASC",
        (space_id,),
    )
    human_feedback = store.select(
        "conversation_human_feedback",
        where="space_id = ?",
        params=(space_id,),
        order="created_at ASC",
    )
    notes: list[dict[str, Any]] = []
    for note_id in detail.get("selected_quick_note_ids") or []:
        note = store.get("quick_note", str(note_id))
        if note:
            notes.append(note)
    source_manifest: list[dict[str, Any]] = []
    for material_id in detail.get("selected_source_ids") or []:
        material = store.get("material", str(material_id))
        if material:
            source_manifest.append({
                "id": material["id"],
                "kind": material["kind"],
                "usage": material["usage"],
                "title": material["title"],
                "active_version_id": material.get("active_version_id") or "",
            })
        else:
            source_manifest.append({"id": str(material_id), "missing": True})
    confirmed = [
        item for item in items
        if item["review_status"] in {"USER_CONFIRMED", "USER_EDITED", "SOURCE_CONFIRMED"}
    ]
    candidates = [item for item in items if item["review_status"] == "AI_EXTRACTED"]
    tombstones = store.select(
        "conversation_provenance_tombstone",
        where="space_id = ?",
        params=(space_id,),
        order="deleted_at ASC",
    )
    # Explicit categories are primary. Legacy aggregate keys stay for tooling
    # compatibility but point to the same local data, not a second truth store.
    return {
        "kind": "CONVERSATION_SPACE",
        "contract": "v2.0-R1",
        "export_manifest": {
            "categories": [
                "transcript", "screen_context_observations", "notes", "confirmed_items", "unconfirmed_candidates",
                "guidance", "source_manifest", "connector_snapshots", "connector_connections",
                "external_execution_audit", "open_threads", "draft_actions", "session_packs",
                "provenance_tombstones", "human_feedback",
            ],
            "privacy": "LOCAL_EXPORT",
            "contains_external_secrets": False,
        },
        "space": {k: v for k, v in detail.items() if k not in {"goals", "sessions", "participants", "decisions", "commitments", "open_questions", "threads"}},
        "goals": detail["goals"],
        "sessions": detail["sessions"],
        "participants": detail["participants"],
        "transcript": transcript,
        "screen_context_observations": screen_context,
        "notes": notes,
        "confirmed_items": confirmed,
        "unconfirmed_candidates": candidates,
        "guidance": guidance,
        "human_feedback": human_feedback,
        "source_manifest": source_manifest,
        "draft_actions": list_draft_actions(space_id),
        "provenance_tombstones": tombstones,
        "items": items,
        "threads": detail["threads"],
        "packs": store.select("conversation_session_pack", where="space_id = ?", params=(space_id,), order="created_at ASC"),
    }
