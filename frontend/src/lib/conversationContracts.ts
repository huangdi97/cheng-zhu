/** v2.0-R1 Personal Conversation Intelligence runtime contracts. */
export type ConversationProfile =
  | 'PROJECT_SYNC'
  | 'DESIGN_REVIEW'
  | 'PRESENTATION_QA'
  | 'ONE_ON_ONE'
  | 'CLIENT_CALL'
  | 'NEGOTIATION'

export type AssistanceMode = 'QUIET' | 'BALANCED' | 'ACTIVE' | 'PRESENTATION' | 'ONE_ON_ONE'
export type CaptureMode = 'TRANSCRIPT' | 'NOTES_ONLY' | 'NO_CAPTURE'
export type ProcessingMode = 'LOCAL' | 'CLOUD' | 'OFF'

export type GuidanceKind =
  | 'RECALL'
  | 'TALKING_POINT'
  | 'ANSWER_CUE'
  | 'QUESTION'
  | 'RISK'
  | 'DELIVERY'
  | 'CONTRIBUTION_OPPORTUNITY'
  | 'HUMAN_COACH'

export type ExpressionAction =
  | 'SILENT'
  | 'ANSWER'
  | 'RECALL'
  | 'ADD_TALKING_POINT'
  | 'ASK_QUESTION'
  | 'FLAG_RISK'
  | 'CLARIFY'
  | 'SUMMARIZE'
  | 'COMMIT_NEXT_STEP'

export type ConversationItemType =
  | 'Decision'
  | 'Commitment'
  | 'Task'
  | 'Deadline'
  | 'Risk'
  | 'Assumption'
  | 'OpenQuestion'
  | 'Proposal'
  | 'Objection'
  | 'Metric'
  | 'Status'

export type ConversationItemState = 'PROPOSED' | 'AGREED' | 'COMMITTED' | 'DONE' | 'SUPERSEDED' | 'UNKNOWN'
export type ReviewStatus = 'AI_EXTRACTED' | 'USER_CONFIRMED' | 'USER_EDITED' | 'USER_REJECTED' | 'SOURCE_CONFIRMED'
export type EpistemicStatus = 'OBSERVED' | 'USER_CONFIRMED' | 'SOURCE_CONFIRMED' | 'INFERRED' | 'UNKNOWN'

export interface SourceRef {
  id?: string
  kind: string
  uri?: string
  session_id?: string
  timestamp?: number
  excerpt?: string
  visibility?: string
  version_id?: string
  content_hash?: string
  image_hash?: string
  vision_model?: string
  vision_route?: string
}

export interface ConversationTemplate {
  key: ConversationProfile
  label: string
  default_mode: AssistanceMode
  guidance: GuidanceKind[]
}

export interface ConversationSpace {
  id: string
  profile: ConversationProfile
  title: string
  description: string
  status: 'ACTIVE' | 'ARCHIVED'
  project_id: string
  relationship_key: string
  default_goal: string
  default_mode: AssistanceMode
  selected_source_ids: string[]
  selected_quick_note_ids: string[]
  retention_policy: Record<string, unknown>
  created_at: number
  updated_at: number
  next_session?: ConversationSession | null
  last_session?: ConversationSession | null
  open_commitments_count?: number
  open_questions_count?: number
}

export interface ConversationGoal {
  id: string
  space_id: string
  title: string
  outcome_definition: string
  status: string
  priority: number
  source: Record<string, unknown>
  created_at: number
  resolved_at: number | null
}

export interface ConversationParticipant {
  id: string
  space_id: string
  session_id: string | null
  display_name: string
  role: string
  organization: string
  identity_confidence: number
  identity_source: string
  visibility: string
  observations: Array<Record<string, unknown>>
}

export interface ConversationBuildProvenance {
  contract_version: 'v2.0-R1-build-provenance-1' | string
  app_version: string
  source_sha: string
  release_channel: 'PRERELEASE' | 'STABLE' | string
  runtime_fingerprint: {
    contract_version: 'v2.0-R1-runtime-fingerprint-1' | string
    sha256: string
    files: number
  }
  python_environment: {
    contract_version: 'v2.0-R1-python-build-environment-1' | string
    python_version: string
    implementation: string
    architecture: string
    distributions: string[]
    distributions_count: number
    sha256: string
  }
  runtime_origin: 'PACKAGED_EMBEDDED' | 'SOURCE_CHECKOUT' | string
  claim_boundary: string
}

export interface ConversationSession {
  id: string
  space_id: string
  goal_ids: string[]
  template: ConversationProfile
  title: string
  scheduled_at: number | null
  started_at: number | null
  ended_at: number | null
  capture_mode: CaptureMode
  processing_mode: ProcessingMode
  assistance_mode: AssistanceMode
  consent_ack: boolean
  pack_id: string
  runtime_provenance: ConversationBuildProvenance | Record<string, never>
  status: 'UPCOMING' | 'ACTIVE' | 'ENDED'
  state: { current_topic?: string; open_threads?: string[]; last_guidance_id?: string }
  created_at: number
  updated_at: number
}

export interface ConversationItem {
  id: string
  space_id: string
  session_id: string
  type: ConversationItemType
  state: ConversationItemState
  title: string
  detail: string
  speaker_id: string
  owner_id: string
  due_at: string
  source_refs: SourceRef[]
  source_excerpt: string
  confidence: number
  epistemic_status: EpistemicStatus
  review_status: ReviewStatus
  prediction?: {
    type?: string
    state?: string
    title?: string
    owner_id?: string
    due_at?: string
    time_semantics?: ConversationTimeSemantics
    source_refs?: SourceRef[]
    confidence?: number
    captured_at?: number
  }
  supersedes_id: string
  visibility: string
  created_at: number
  updated_at: number
}

export interface ConversationGuidance {
  id: string
  session_id: string
  candidate_id: string
  kind: GuidanceKind
  expression_action: ExpressionAction
  text: string
  source_refs: SourceRef[]
  status: 'SHOWN' | 'SUPPRESSED'
  reason: string
  score: Record<string, number>
  origin: {
    kind?: 'TRANSCRIPT_AUTO' | string
    runtime?: string
    transcript_segment_id?: string
    channel?: string
    ai_assistance?: string
    assistance_mode?: string
    decision_class?: 'SHOWN' | 'ARBITER' | 'MODE_FORCED' | 'PROFILE_FORCED' | 'PROVENANCE_FORCED' | string
  }
  user_action: string
  rendered_at: number | null
  created_at: number
}

export interface ConversationHumanFeedback {
  id: string
  space_id: string
  session_id: string
  kind: 'GUIDANCE' | 'SILENCE' | 'CONTINUE' | 'SESSION_OUTCOME'
  target_id: string
  reviewer_kind: 'SELF_USER' | string
  labels: {
    useful?: boolean | null
    interruption_regret?: boolean | null
    source_correct?: boolean | null
    recall_correct?: boolean | null
    silence_correct?: boolean | null
    writeback_accurate?: boolean | null
    cognitive_load_delta?: number | null
    would_reuse_space?: boolean | null
  }
  note: string
  created_at: number
  updated_at: number
}

export interface ConversationFeedbackReview {
  session_id: string
  space_id: string
  session_status: string
  reviewer_kind: 'SELF_USER'
  evidence_boundary: 'LOCAL_EXPLICIT_SELF_REPORT_NOT_REAL_USER_IDENTITY_PROOF' | string
  guidance: Array<{ event: Pick<ConversationGuidance, 'id' | 'session_id' | 'kind' | 'expression_action' | 'text' | 'source_refs' | 'status' | 'reason' | 'score' | 'user_action' | 'rendered_at' | 'created_at'>; feedback: ConversationHumanFeedback | null }>
  silence: Array<{ event: Pick<ConversationGuidance, 'id' | 'session_id' | 'kind' | 'expression_action' | 'text' | 'source_refs' | 'status' | 'reason' | 'score' | 'user_action' | 'rendered_at' | 'created_at'>; feedback: ConversationHumanFeedback | null }>
  continue_feedback: ConversationHumanFeedback | null
  session_outcome: ConversationHumanFeedback | null
  remote_telemetry: 'OFF' | string
  real_user_validated: false
  pmf_proven: false
}

export interface ConversationOpenThread {
  id: string
  space_id: string
  session_id: string | null
  kind: 'OpenQuestion' | 'Risk' | 'Objection' | string
  text: string
  owner_id: string
  status: 'OPEN' | 'RESOLVED' | string
  source_refs: SourceRef[]
  created_at: number
  resolved_at: number | null
}

export interface ConversationSpaceDetail extends ConversationSpace {
  goals: ConversationGoal[]
  sessions: ConversationSession[]
  participants: ConversationParticipant[]
  decisions: ConversationItem[]
  commitments: ConversationItem[]
  open_questions: ConversationItem[]
  threads: Array<Record<string, unknown>>
}

export interface ConversationPrepare {
  space: Pick<ConversationSpace, 'id' | 'profile' | 'title' | 'description' | 'default_goal' | 'default_mode' | 'selected_source_ids' | 'selected_quick_note_ids'>
  goals: ConversationGoal[]
  next_session: ConversationSession | null
  open_commitments: ConversationItem[]
  open_questions: ConversationItem[]
  related_decisions: ConversationItem[]
  participants: ConversationParticipant[]
  selected_sources: string[]
  selected_quick_notes: string[]
}

export interface ConversationHome {
  state: 'EMPTY' | 'ACTIVE'
  spaces: ConversationSpace[]
  next_session: ConversationSession | null
  next_focus: null | { kind: string; title: string; space_id: string }
  owed_by_me: ConversationItem[]
  open_questions: ConversationItem[]
  recent_change: ConversationItem | null
}

export interface ConversationProcessingRuntime {
  mode: ProcessingMode
  capture_mode: CaptureMode
  configured_stt_provider: string
  main_audio_remote_possible: boolean
  self_mic_remote_possible: boolean
  data_path: {
    capture: 'LOCAL_DEVICE_CAPTURE' | 'NO_CAPTURE' | 'STRUCTURED_NOTES_ONLY' | string
    stt: 'LOCAL_ONLY' | 'REMOTE_POSSIBLE' | 'NOT_USED' | string
    inference: 'LOCAL_DETERMINISTIC' | string
    retention: 'LOCAL_PRODUCT_DB' | string
    writeback: 'DISABLED' | 'LOCAL_REVIEWED_DRAFT' | string
    external_execution: 'DISABLED' | 'EXPLICIT_SECOND_STEP_PROVIDER' | string
    audio_retention: string
    transcript_retention: string
  }
  blockers: string[]
}

export interface ConversationScreenRuntime {
  mode: 'OFF' | 'MANUAL' | 'AUTO'
  available: boolean
  route: 'LOCAL' | 'REMOTE' | 'UNAVAILABLE' | string
  model_name: string
  model_id: string
  fingerprint: string
  raw_image_persisted: boolean
  blockers: string[]
}

export interface ConversationScreenContext {
  id: string
  space_id: string
  session_id: string
  capture_mode: 'MANUAL' | string
  region: string
  text: string
  image_hash: string
  vision_model: string
  vision_route: string
  vision_fingerprint: string
  source: string
  created_at: number
}

export interface ConversationResolvedAiBehavior {
  policy: ConversationSessionPolicy['ai_assistance']
  manual_ask: boolean
  manual_guidance: boolean
  automatic_transcript_guidance: boolean
  automatic_candidate_extraction: boolean
  expected_by_user_report: boolean
  engine: string
}

export interface ConversationPreflight {
  session: ConversationSession
  space: ConversationSpace
  items: Array<{ key: string; label: string; value: string | number | boolean; ok: boolean }>
  blockers: Array<{ key: string; label: string; message: string }>
  warnings: Array<{ key: string; label: string; message: string }>
  policy: ConversationSessionPolicy
  resolved_ai_behavior: ConversationResolvedAiBehavior
  processing_runtime: ConversationProcessingRuntime
  screen_runtime: ConversationScreenRuntime
  pack_preview: {
    goal_ids: string[]
    selected_source_ids: string[]
    selected_quick_note_ids: string[]
    sources: Array<{
      material_id: string
      version_id: string
      title: string
      kind: string
      usage: string
      content_hash: string
      is_personal_evidence: boolean
    }>
    skipped_sources: Array<{ id: string; title: string; reason: string }>
    quick_notes: Array<{ id: string; title: string }>
    missing_quick_note_ids: string[]
    participants_count: number
    confirmed_items_count: number
    expression_profile: Record<string, unknown>
    resolved_ai_behavior: ConversationResolvedAiBehavior
    processing_runtime: ConversationProcessingRuntime
    screen_runtime: ConversationScreenRuntime
    policy: ConversationSessionPolicy & { capture_mode: CaptureMode; processing_mode: ProcessingMode; assistance_mode: AssistanceMode }
  }
  privacy_note: string
}

export interface ConversationContinue {
  session: ConversationSession
  decisions: ConversationItem[]
  commitments: ConversationItem[]
  open_questions: ConversationItem[]
  candidates: ConversationItem[]
  next_focus: null | { kind: string; title: string; source_ref: string }
  review_required: number
}

export interface ConversationDraftAction {
  id: string
  space_id: string
  session_id: string | null
  kind: 'FOLLOWUP_EMAIL_DRAFT' | 'CREATE_TASK_DRAFT' | 'CREATE_ISSUE_DRAFT' | 'UPDATE_DECISION_LOG_DRAFT'
  title: string
  content: string
  target: string
  payload: Record<string, unknown>
  source_refs: SourceRef[]
  status: 'DRAFT' | 'APPROVED' | 'DISMISSED'
  created_at: number
  updated_at: number
}

export interface ConversationTranscriptSegment {
  id: string
  space_id: string
  session_id: string
  channel: 'PRIMARY_AUDIO' | 'SELF_MIC' | string
  text: string
  provider: string
  source: string
  is_final: boolean
  analysis?: {
    direct_question?: {
      eligible: boolean
      predicted: boolean
      detector_version: string
      channel: string
      ai_assistance?: string
    }
  }
  created_at: number
}

export interface ConversationAskMatch {
  id: string
  kind: 'CONFIRMED_ITEM' | 'FROZEN_SOURCE' | 'QUICK_NOTE' | 'SCREEN_CONTEXT' | 'TRANSCRIPT_SEGMENT'
  authority: 'CONFIRMED_TRUTH' | 'PERSONAL_EVIDENCE' | 'REFERENCE_SOURCE' | 'USER_NOTE_NOT_EVIDENCE' | 'OBSERVED_NOT_CONFIRMED'
  title: string
  excerpt: string
  item_type: string
  state: string
  review_status: string
  source_refs: SourceRef[]
}

export interface ConversationAskResult {
  answer: string
  matches: ConversationAskMatch[]
  grounded: boolean
  truth_confirmed: boolean
}

export interface ConversationStateView {
  phase: string
  current_topic: string
  user_speaking: boolean
  direct_question_pending: boolean
  audience_context: Record<string, string>
  items: Array<{ id: string; type: string; state: string; title: string; review_status: string }>
  open_threads: Array<{ id: string; kind: string; text: string; owner_id: string }>
  last_guidance_id: string
}

export interface ConversationSessionContext {
  session_id: string
  conversation_state: ConversationStateView
  space: { id: string; profile?: ConversationProfile; title?: string }
  brief: {
    title?: string
    scheduled_at?: number | null
    goal?: string
    goals?: Array<{ id: string; title: string; outcome_definition: string; priority: number }>
    agenda?: string[]
    expected_questions?: string[]
    open_threads?: Array<{
      id: string
      kind: string
      text: string
      owner_id: string
      source_refs: SourceRef[]
    }>
    unresolved_count?: number
    known_participants?: number
    contribution_candidates?: Array<{ text: string; source_refs: SourceRef[]; kind: string }>
  }
  sources: Array<{
    material_id: string
    version_id: string
    title: string
    kind: string
    usage: string
    content_hash: string
    is_personal_evidence: boolean
  }>
  quick_notes: Array<{ id: string; title: string }>
  participants: Array<{
    id: string
    display_name: string
    role: string
    organization: string
    counterparty_state: CounterpartyState
  }>
  expression_profile: Record<string, unknown>
  resolved_ai_behavior: ConversationResolvedAiBehavior
  processing_runtime: Partial<ConversationProcessingRuntime>
  screen_runtime: Partial<ConversationScreenRuntime>
  connector_runtime: Partial<ConversationConnectorRuntime>
  share_privacy_runtime: Partial<ConversationSharePrivacyRuntime>
  runtime_provenance: ConversationBuildProvenance | Record<string, never>
  policy: ConversationSessionPolicy
  pack_digest: string
}

export interface ConversationCaptureStatus {
  active: boolean
  session_id: string
  owns_requested_session: boolean
  device_id: number | null
  candidate_mic_device_id: number | null
  mode: 'TRANSCRIPTION_ONLY' | 'IDLE'
  paused?: boolean
}

export interface ConversationSearchItem extends ConversationItem {
  space_title: string
  space_profile: ConversationProfile
  session_title: string
  session_started_at: number | null
  session_ended_at: number | null
}

export interface ConversationSessionExport {
  kind: 'CONVERSATION_SESSION'
  contract: string
  export_manifest: {
    categories: string[]
    privacy: string
    contains_external_secrets: boolean
  }
  space: { id: string; title: string; profile: ConversationProfile }
  session: ConversationSession
  transcript: ConversationTranscriptSegment[]
  screen_context_observations: ConversationScreenContext[]
  quick_notes: Array<{ id: string; title: string; content: string; kind: 'USER_NOTE' }>
  confirmed_items: ConversationItem[]
  unconfirmed_candidates: ConversationItem[]
  guidance: ConversationGuidance[]
  human_feedback: ConversationHumanFeedback[]
  draft_actions: ConversationDraftAction[]
  source_manifest: Array<Record<string, unknown>>
  session_packs: Array<Record<string, unknown>>
}

export interface ConversationHistoryItem extends ConversationSession {
  space_title: string
  space_profile: ConversationProfile
  decisions_count: number
  commitments_count: number
  open_questions_count: number
  review_required: number
}
