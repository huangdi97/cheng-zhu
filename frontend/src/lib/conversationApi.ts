import { apiRequest as request } from './api'
import type {
  AssistanceMode,
  CaptureMode,
  ConversationAskResult,
  ConversationCaptureStatus,
  ConversationConnectorCatalogItem,
  ConversationConnectorConnection,
  ConversationConnectorSnapshot,
  ConversationContinue,
  ConversationDraftAction,
  ConversationExternalExecution,
  ConversationFeedbackReview,
  ConversationGuidance,
  ConversationHumanFeedback,
  ConversationHistoryItem,
  ConversationReminder,
  ConversationHome,
  ConversationItem,
  ConversationItemType,
  ConversationOpenThread,
  ConversationPreflight,
  ConversationPrepare,
  ConversationProfile,
  ConversationSearchItem,
  ConversationScreenAutoStatus,
  ConversationScreenContext,
  ConversationSession,
  ConversationSessionContext,
  ConversationScreenContext,
  ConversationTranscriptSegment,
  ConversationSpace,
  ConversationSpaceDetail,
  ConversationTemplate,
  ProcessingMode,
  SourceRef,
} from './conversationContracts'

const B = '/api/product/conversation'
const json = (method: string, body?: unknown): RequestInit => ({ method, body: JSON.stringify(body ?? {}) })

function list<T>(payload: unknown): { items: T[] } {
  const items = (payload as { items?: unknown } | null)?.items
  return { items: Array.isArray(items) ? (items as T[]) : [] }
}

export const conversationApi = {
  templates: () => request<unknown>(`${B}/templates`).then((p) => list<ConversationTemplate>(p)),
  home: () => request<ConversationHome>(`${B}/home`),
  history: (limit = 100) => request<{ items: ConversationHistoryItem[] }>(`${B}/history?limit=${limit}`),
  reminders: (horizonDays = 30, limit = 100) =>
    request<{ items: ConversationReminder[] }>(`${B}/reminders?horizon_days=${horizonDays}&limit=${limit}`),
  searchItems: (query = '', itemType = '', limit = 50) => request<{ items: ConversationSearchItem[] }>(
    `${B}/search?query=${encodeURIComponent(query)}&item_type=${encodeURIComponent(itemType)}&limit=${limit}`,
  ),
  diagnostics: () => request<Record<string, unknown>>(`${B}/diagnostics`),
  integrationCatalog: () => request<unknown>(`${B}/integrations/catalog`).then((p) => list<ConversationConnectorCatalogItem>(p)),
  integrationConnections: () => request<unknown>(`${B}/integrations/connections`).then((p) => list<ConversationConnectorConnection>(p)),
  createIntegrationConnection: (body: {
    provider_id: string
    display_name?: string
    granted_capabilities: string[]
    provider_scopes?: string[]
    credential_ref?: string
    account_hint?: string
  }) => request<ConversationConnectorConnection>(`${B}/integrations/connections`, json('POST', body)),
  verifyIntegrationConnection: (id: string) =>
    request<ConversationConnectorConnection>(`${B}/integrations/connections/${encodeURIComponent(id)}/verify`, json('POST')),
  disconnectIntegrationConnection: (id: string) =>
    request<ConversationConnectorConnection>(`${B}/integrations/connections/${encodeURIComponent(id)}/disconnect`, json('POST')),
  revokeIntegrationConnection: (id: string) =>
    request<ConversationConnectorConnection>(`${B}/integrations/connections/${encodeURIComponent(id)}/revoke`, json('POST')),
  syncIntegrationConnection: (id: string, body: { space_id: string; capabilities?: string[]; query?: Record<string, unknown>; limit?: number }) =>
    request<{ connection: ConversationConnectorConnection; snapshots: ConversationConnectorSnapshot[] }>(
      `${B}/integrations/connections/${encodeURIComponent(id)}/sync`,
      json('POST', body),
    ),
  connectorSnapshots: (spaceId: string, connectionId = '', limit = 200) =>
    request<unknown>(
      `${B}/spaces/${encodeURIComponent(spaceId)}/connector-snapshots?connection_id=${encodeURIComponent(connectionId)}&limit=${limit}`,
    ).then((p) => list<ConversationConnectorSnapshot>(p)),
  scheduleCalendarSnapshot: (spaceId: string, snapshotId: string) =>
    request<{ session: ConversationSession; snapshot_selected: boolean; created: boolean }>(
      `${B}/spaces/${encodeURIComponent(spaceId)}/calendar-snapshots/${encodeURIComponent(snapshotId)}/schedule`,
      json('POST'),
    ),
  requestExternalExecution: (draftId: string, connection_id: string, target = '') =>
    request<ConversationExternalExecution>(
      `${B}/draft-actions/${encodeURIComponent(draftId)}/execution`,
      json('POST', { connection_id, target }),
    ),
  externalExecutions: (draftId = '', limit = 200) =>
    request<unknown>(
      `${B}/integrations/executions?draft_action_id=${encodeURIComponent(draftId)}&limit=${limit}`,
    ).then((p) => list<ConversationExternalExecution>(p)),
  executeExternalRequest: (id: string) =>
    request<ConversationExternalExecution>(`${B}/integrations/executions/${encodeURIComponent(id)}/execute`, json('POST')),
  reconcileExternalRequest: (
    id: string,
    outcome: 'CONFIRMED_SUCCEEDED' | 'CONFIRMED_NOT_APPLIED',
    note: string,
    provider_reference = '',
  ) => request<ConversationExternalExecution>(
    `${B}/integrations/executions/${encodeURIComponent(id)}/reconcile`,
    json('POST', { outcome, note, provider_reference }),
  ),
  demo: () => request<{
    evidence: 'SYNTHETIC_DEMO'
    scenario: string
    title: string
    goal: string
    steps: Array<{ kind: string; title: string; input: string; output: string; state?: string; source?: string }>
    privacy: Record<string, string>
  }>(`${B}/demo`),
  adhoc: (body: { title?: string; profile?: ConversationProfile; assistance_mode?: AssistanceMode } = {}) =>
    request<{ space: ConversationSpace; session: ConversationSession; pack: Record<string, unknown> }>(`${B}/adhoc`, json('POST', body)),
  spaces: (status = '') => request<unknown>(`${B}/spaces${status ? `?status=${encodeURIComponent(status)}` : ''}`).then((p) => list<ConversationSpace>(p)),
  createSpace: (body: {
    title: string
    profile: ConversationProfile
    description?: string
    default_goal?: string
    default_mode?: AssistanceMode | ''
    selected_connector_snapshot_ids?: string[]
  }) => request<ConversationSpace>(`${B}/spaces`, json('POST', body)),
  space: (id: string) => request<ConversationSpaceDetail>(`${B}/spaces/${encodeURIComponent(id)}`),
  patchSpace: (id: string, body: Partial<ConversationSpace>) =>
    request<ConversationSpace>(`${B}/spaces/${encodeURIComponent(id)}`, json('PATCH', body)),
  deleteSpace: (id: string, confirm = false) => request<{ deleted: boolean }>(`${B}/spaces/${encodeURIComponent(id)}?confirm=${confirm ? 'true' : 'false'}`, { method: 'DELETE' }),
  prepare: (id: string) => request<ConversationPrepare>(`${B}/spaces/${encodeURIComponent(id)}/prepare`),
  exportSpace: (id: string) => request<Record<string, unknown>>(`${B}/spaces/${encodeURIComponent(id)}/export`),
  retentionPreview: (id: string) => request<{
    space_id: string
    policy: Record<string, unknown>
    would_delete: { transcript_segments: number; screen_context_observations: number; guidance_events: number; draft_actions: number }
    kept: Record<string, string>
    dependent_cleanup: Record<string, string>
    destructive: boolean
  }>(`${B}/spaces/${encodeURIComponent(id)}/retention`),
  applyRetention: (id: string, confirm: boolean) =>
    request<{ deleted: Record<string, number>; policy: Record<string, unknown> }>(`${B}/spaces/${encodeURIComponent(id)}/retention/apply`, json('POST', { confirm })),

  addGoal: (id: string, body: { title: string; outcome_definition?: string; priority?: number }) =>
    request(`${B}/spaces/${encodeURIComponent(id)}/goals`, json('POST', body)),
  patchGoal: (id: string, body: { title?: string; outcome_definition?: string; priority?: number; status?: 'ACTIVE' | 'RESOLVED' }) =>
    request(`${B}/goals/${encodeURIComponent(id)}`, json('PATCH', body)),
  addParticipant: (id: string, body: {
    display_name?: string
    role?: string
    organization?: string
    explicit_priority?: string
    explicit_concern?: string
    stated_position?: string
    decision_authority?: string
    relationship_context?: string
    source_refs?: Array<Record<string, unknown>>
  }) => request(`${B}/spaces/${encodeURIComponent(id)}/participants`, json('POST', body)),
  patchParticipant: (id: string, body: {
    display_name?: string
    role?: string
    organization?: string
    explicit_priority?: string
    explicit_concern?: string
    stated_position?: string
    decision_authority?: string
    relationship_context?: string
    source_refs?: Array<Record<string, unknown>>
  }) => request(`${B}/participants/${encodeURIComponent(id)}`, json('PATCH', body)),
  createSession: (id: string, body: {
    title?: string
    goal_ids?: string[]
    scheduled_at?: number | null
    capture_mode: CaptureMode
    processing_mode: ProcessingMode
    assistance_mode: AssistanceMode
    consent_ack: boolean
    policy?: Partial<ConversationSession['policy']>
  }) => request<ConversationSession>(`${B}/spaces/${encodeURIComponent(id)}/sessions`, json('POST', body)),
  session: (id: string) => request<ConversationSession>(`${B}/sessions/${encodeURIComponent(id)}`),
  screenContext: (id: string, limit = 20) =>
    request<unknown>(`${B}/sessions/${encodeURIComponent(id)}/screen-context?limit=${limit}`).then((p) => list<ConversationScreenContext>(p)),
  captureScreenContext: (id: string, region = 'configured') =>
    request<ConversationScreenContext>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/capture`, json('POST', { region })),
  screenAutoStatus: (id: string) =>
    request<ConversationScreenAutoStatus>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/auto`),
  screenAutoStart: (id: string, interval_seconds = 30, region = 'configured') =>
    request<ConversationScreenAutoStatus>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/auto/start`, json('POST', { interval_seconds, region })),
  screenAutoPause: (id: string) =>
    request<ConversationScreenAutoStatus>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/auto/pause`, json('POST')),
  screenAutoResume: (id: string) =>
    request<ConversationScreenAutoStatus>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/auto/resume`, json('POST')),
  screenAutoStop: (id: string) =>
    request<ConversationScreenAutoStatus>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/auto/stop`, json('POST')),
  sessionContext: (id: string) => request<ConversationSessionContext>(`${B}/sessions/${encodeURIComponent(id)}/context`),
  exportSession: (id: string) => request<ConversationSessionExport>(`${B}/sessions/${encodeURIComponent(id)}/export`),
  deleteSession: (id: string, confirmed_policy: 'BLOCK' | 'TOMBSTONE' = 'BLOCK') =>
    request<{ deleted: boolean; session_id: string; provenance_tombstones: number; removed_open_thread_projections: number }>(`${B}/sessions/${encodeURIComponent(id)}/delete`, json('POST', { confirmed_policy })),

  patchSession: (id: string, body: Partial<Pick<ConversationSession, 'assistance_mode' | 'capture_mode' | 'processing_mode' | 'consent_ack' | 'policy'>>) =>
    request<ConversationSession>(`${B}/sessions/${encodeURIComponent(id)}`, json('PATCH', body)),
  ask: (id: string, question: string) =>
    request<ConversationAskResult>(`${B}/sessions/${encodeURIComponent(id)}/ask`, json('POST', { question })),
  screenContext: (id: string, limit = 20) =>
    request<unknown>(`${B}/sessions/${encodeURIComponent(id)}/screen-context?limit=${limit}`).then((p) => list<ConversationScreenContext>(p)),
  captureScreenContext: (id: string, region: 'configured' | 'full' | 'left_half' | 'right_half' | 'top_half' | 'bottom_half' = 'configured') =>
    request<ConversationScreenContext>(`${B}/sessions/${encodeURIComponent(id)}/screen-context/capture`, json('POST', { region })),
  captureStatus: (id: string) =>
    request<ConversationCaptureStatus>(`${B}/sessions/${encodeURIComponent(id)}/capture`),
  captureStart: (id: string, device_id: number, candidate_mic_device_id?: number | null) =>
    request<ConversationCaptureStatus>(`${B}/sessions/${encodeURIComponent(id)}/capture/start`, json('POST', {
      device_id,
      ...(candidate_mic_device_id != null ? { candidate_mic_device_id } : {}),
    })),
  capturePause: (id: string) =>
    request<ConversationCaptureStatus>(`${B}/sessions/${encodeURIComponent(id)}/capture/pause`, json('POST')),
  captureResume: (id: string) =>
    request<ConversationCaptureStatus>(`${B}/sessions/${encodeURIComponent(id)}/capture/resume`, json('POST')),
  captureStop: (id: string) =>
    request<ConversationCaptureStatus>(`${B}/sessions/${encodeURIComponent(id)}/capture/stop`, json('POST')),
  transcript: (id: string, limit = 100) =>
    request<unknown>(`${B}/sessions/${encodeURIComponent(id)}/transcript?limit=${limit}`).then((p) => list<ConversationTranscriptSegment>(p)),
  feedbackReview: (id: string, limit = 40) =>
    request<ConversationFeedbackReview>(`${B}/sessions/${encodeURIComponent(id)}/feedback-review?limit=${limit}`),
  recordFeedback: (
    id: string,
    body: {
      kind: 'GUIDANCE' | 'SILENCE' | 'CONTINUE' | 'SESSION_OUTCOME'
      target_id?: string
      labels: Record<string, boolean | number | null>
      note?: string
    },
  ) => request<ConversationHumanFeedback>(`${B}/sessions/${encodeURIComponent(id)}/feedback`, json('POST', body)),
  guidanceHistory: (id: string, limit = 30) =>
    request<unknown>(`${B}/sessions/${encodeURIComponent(id)}/guidance?limit=${limit}`).then((p) => list<ConversationGuidance>(p)),
  preflight: (id: string) => request<ConversationPreflight>(`${B}/sessions/${encodeURIComponent(id)}/preflight`),
  start: (id: string, body: { share_privacy_runtime_proof?: string } = {}) =>
    request<{ session: ConversationSession; pack: Record<string, unknown> }>(
      `${B}/sessions/${encodeURIComponent(id)}/start`,
      json('POST', body),
    ),
  end: (id: string) => request<ConversationContinue>(`${B}/sessions/${encodeURIComponent(id)}/end`, json('POST')),
  continue: (id: string) => request<ConversationContinue>(`${B}/sessions/${encodeURIComponent(id)}/continue`),
  addItem: (id: string, body: {
    item_type: ConversationItemType
    title: string
    owner_id?: string
    due_at?: string
    source_refs?: SourceRef[]
    source_excerpt?: string
    confidence?: number
    epistemic_status?: string
    review_status?: string
  }) => request<ConversationItem>(`${B}/sessions/${encodeURIComponent(id)}/items`, json('POST', body)),
  reviewItem: (id: string, action: 'CONFIRM' | 'EDIT' | 'REJECT' | 'DONE' | 'RESOLVE' | 'SUPERSEDE', patch: Record<string, unknown> = {}) =>
    request<ConversationItem>(`${B}/items/${encodeURIComponent(id)}/review`, json('POST', { action, patch })),
  resolveThread: (id: string) =>
    request<ConversationOpenThread>(`${B}/threads/${encodeURIComponent(id)}/resolve`, json('POST')),
  evaluateGuidance: (id: string, body: {
    current_topic?: string
    direct_question?: string
    answer_cue?: string
    critical_risk?: string
    talking_point?: string
    delivery_focus?: string
    candidate_text?: string
    source_refs?: SourceRef[]
    user_speaking?: boolean
    relevance?: number
    novelty?: number
    provenance_strength?: number
    role_relevance?: number
    goal_relevance?: number
    urgency?: number
    decision_impact?: number
    interruption_cost?: number
    already_mentioned?: number
    uncertainty?: number
    social_risk?: number
    stale_context_risk?: number
    audience_role?: string
    audience_priority?: string
    audience_concern?: string
    decision_authority?: string
    relationship_context?: string
    audience_participant_id?: string
  }) => request<{ guidance: ConversationGuidance | null; suppressed: string | null; event?: ConversationGuidance }>(
    `${B}/sessions/${encodeURIComponent(id)}/guidance/evaluate`, json('POST', body),
  ),
  guidanceAction: (id: string, action: string) =>
    request<ConversationGuidance>(`${B}/guidance/${encodeURIComponent(id)}/status`, json('POST', { action })),
  followupDraft: (sessionId: string) =>
    request<ConversationDraftAction>(`${B}/sessions/${encodeURIComponent(sessionId)}/followup-draft`, json('POST')),
  derivedDraft: (sessionId: string, kind: 'CREATE_TASK_DRAFT' | 'CREATE_ISSUE_DRAFT' | 'UPDATE_DECISION_LOG_DRAFT') =>
    request<ConversationDraftAction>(`${B}/sessions/${encodeURIComponent(sessionId)}/derived-draft`, json('POST', { kind })),
  draftActions: (spaceId: string) =>
    request<unknown>(`${B}/spaces/${encodeURIComponent(spaceId)}/draft-actions`).then((p) => list<ConversationDraftAction>(p)),
  reviewDraftAction: (id: string, action: 'APPROVE' | 'DISMISS' | 'RESET') =>
    request<ConversationDraftAction>(`${B}/draft-actions/${encodeURIComponent(id)}/review`, json('POST', { action })),
}
