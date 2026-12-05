import { buildApiUrl } from './backendUrl'
import { getAuthToken } from './auth'

const BACKEND_UNREACHABLE_MESSAGE = '无法连接后端服务，请确认应用服务已启动后重试'

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function formatDetailValue(value: unknown): string | null {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (Array.isArray(value)) {
    const parts = value
      .map((item) => {
        if (!isRecord(item)) return formatDetailValue(item)
        const msg = formatDetailValue(item.msg ?? item.message ?? item.detail)
        const loc = Array.isArray(item.loc) ? item.loc.map(String).join('.') : null
        if (loc && msg) return `${loc}: ${msg}`
        return msg ?? formatDetailValue(item)
      })
      .filter(Boolean)
    return parts.length ? parts.join('; ') : null
  }
  if (isRecord(value)) {
    const direct = formatDetailValue(value.detail ?? value.message ?? value.error)
    if (direct) return direct
    try {
      return JSON.stringify(value)
    } catch {
      return null
    }
  }
  return null
}

async function parseResponseBody(res: Response): Promise<unknown> {
  const text = await res.text().catch(() => '')
  if (!text) return null
  const contentType = res.headers.get('content-type') ?? ''
  if (contentType.includes('json')) {
    try {
      return JSON.parse(text)
    } catch {
      return text
    }
  }
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

async function buildResponseErrorMessage(res: Response, fallback?: string): Promise<string> {
  const body = await parseResponseBody(res)
  const detail = isRecord(body) ? body.detail ?? body.message ?? body.error : body
  const detailText = formatDetailValue(detail) ?? fallback ?? res.statusText ?? '请求失败'
  return `请求失败 (${res.status}): ${detailText}`
}

async function fetchBackend(input: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(input, init)
  } catch {
    throw new Error(BACKEND_UNREACHABLE_MESSAGE)
  }
}

export function getErrorMessage(error: unknown, fallback = '操作失败'): string {
  if (error instanceof Error && error.message) return error.message
  if (typeof error === 'string' && error.trim()) return error
  if (isRecord(error)) return formatDetailValue(error) ?? fallback
  return fallback
}

function buildHeaders(extra?: HeadersInit): HeadersInit {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getAuthToken()
  if (token) headers.Authorization = `Bearer ${token}`
  return { ...headers, ...(extra as Record<string, string> | undefined) }
}

async function uploadRequest<T = any>(url: string, form: FormData): Promise<T> {
  // multipart/form-data：不设置 Content-Type，让浏览器自动带 boundary。
  const headers: Record<string, string> = {}
  const token = getAuthToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetchBackend(buildApiUrl(url), { method: 'POST', body: form, headers })
  if (!res.ok) throw new Error(await buildResponseErrorMessage(res))
  return (await parseResponseBody(res)) as T
}

/**
 * List endpoints are typed as arrays, but the body is untrusted: a partial or
 * unexpected payload must never reach UI code that calls `.filter`/`.map` on
 * it — that crashes the whole screen. Normalising here keeps the array
 * contract true at the boundary instead of casting without checking.
 */
async function requestArray<T>(url: string, opts?: RequestInit): Promise<T[]> {
  const body = await request<unknown>(url, opts)
  if (Array.isArray(body)) return body as T[]
  console.warn(`[chengzhu] expected an array from ${url}`)
  return []
}

async function request<T = any>(url: string, opts?: RequestInit): Promise<T> {
  const res = await fetchBackend(buildApiUrl(url), {
    ...opts,
    headers: buildHeaders(opts?.headers),
  })
  if (!res.ok) {
    throw new Error(await buildResponseErrorMessage(res))
  }
  if (res.status === 204) return undefined as T
  const body = await parseResponseBody(res)
  return body as T
}


// ---------------------------------------------------------------------------
// R2 intelligence: facts & sources, InterviewPack, session claims, preflight
// ---------------------------------------------------------------------------

export type ProvenanceStatus = 'DIRECT_EVIDENCE' | 'SUPPORTING_EVIDENCE' | 'NO_EVIDENCE' | 'CONFLICTING_EVIDENCE'
export type UserAssertionStatus = 'UNREVIEWED' | 'USER_CONFIRMED' | 'USER_DENIED'

export interface FactItem {
  id: string
  text: string
  type: string
  source: string
  provenance_status: ProvenanceStatus
  provenance_label: string
  user_assertion_status: UserAssertionStatus
  user_assertion_label: string
  source_ids: string[]
  updated_at?: number
}

export interface FactsPayload {
  candidate_id: string
  facts: FactItem[]
  evidence: Array<{ id: string; source: string; text: string }>
}

export interface PackSummary {
  id: string
  session_id: string
  revision: number
  frozen: boolean
  content_hash: string
  parent_id: string
  job: { id: string; title: string; company: string }
  counts: { claims: number; evidence: number; skill_cards: number; stories: number }
  policies: { ai_policy: string; human_assistance_policy: string; share_privacy_policy: string; screen_context_policy: string }
  created_at?: number
}

export interface PreflightItem {
  key: string
  ok: boolean
  detail: unknown
  note?: string
  reason?: string
  live_coach_enabled?: boolean
}

export interface SessionClaimItem {
  id: string
  text: string
  session_status: string
  provenance_status: string
  review_state: string
  qa_id: string
  session_label?: string
  provenance_label?: string
}

export interface FreezePackBody {
  session_id?: string
  job_id?: string
  prep_space_id?: number | null
  selected_kb_paths?: string[] | null
  ai_policy?: string
  human_assistance_policy?: string
  share_privacy_policy?: string
  screen_context_policy?: string
}


export interface StoryItem {
  id: string
  title: string
  situation: string
  challenge: string
  action: string
  result: string
  reflection: string
  /** v1.3 Stories 3.0: capability category travels as a tag. */
  tags?: string[]
  /** Stable ids of evidence/material records linked by the user or Reflection. */
  source_ids?: string[]
  /** Stable ids of confirmed skill cards linked to this Story. */
  skill_ids?: string[]
  /** Most recent session whose frozen InterviewPack included this Story. */
  last_used_session?: string
  updated_at?: number
}

export interface VoicePreferences {
  conclusion_first: boolean
  target_seconds: number
  language: string
  term_style: string
  shape: 'bullet' | 'narrative' | string
  banned_phrases: string[]
}

export interface SkillCardOverview {
  id: number
  space_id: number
  space_title: string
  project_name: string
  status: string
  user_reviewed: boolean
  card: Record<string, unknown>
}

export interface ResumeHistoryItem {
  id: number
  original_filename: string
  file_size: number
  created_at: number
  last_used_at: number
  parsed_ok: boolean
  preview: string
  parse_error: string | null
  is_active: boolean
}

/** GET /resume/history/:id 返回在列表项基础上增加 summary */
export type ResumeHistoryDetail = ResumeHistoryItem & {
  summary: string
  /** false 表示仅展示入库时的节选，点「选用」成功后会写入全文摘要 */
  summary_is_full?: boolean
}

// --- Knowledge Base ---
export type KBOrigin = 'text' | 'ocr' | 'vision' | 'mixed'

export interface KBHit {
  path: string
  section_path: string
  page?: number | null
  origin: KBOrigin
  score: number
  excerpt: string
}

export interface KBDoc {
  id: number
  path: string
  mtime: number
  size: number
  loader: string
  title: string | null
  status: 'ok' | 'failed' | 'pending'
  error: string | null
  chunk_count: number
}

export interface KBStatus {
  enabled: boolean
  trigger_modes: string[]
  top_k: number
  deadline_ms: number
  asr_deadline_ms: number
  total_docs: number
  total_chunks: number
  last_mtime: number
  deps: { docx: boolean; pdf: boolean; ocr: boolean; vision: boolean }
}

export interface KBRecentHit {
  ts: number
  query: string
  mode: string
  hit_count: number
  latency_ms: number
  timed_out?: boolean
  error?: string | null
  top_section_paths: string[]
}

export interface ResumeUploadResult {
  ok: boolean
  history_id: number
  parsed: boolean
  length?: number | null
  preview?: string | null
  parse_error?: string | null
}


// --- Prep space (per-role interview preparation) ---
export interface PrepSkillCard {
  id: number
  space_id: number
  project_name: string
  card: Record<string, unknown>
  status: string
  error: string
  created_at: number
  updated_at: number
}

export interface PrepQuestion {
  question: string
  type: string
  why: string
}

export interface PrepSpace {
  id: number
  title: string
  role: string
  company: string
  jd_text: string
  resume_text: string
  resume_history_id: number | null
  insight_markdown: string
  insight_status: string
  insight_error: string
  questions: PrepQuestion[]
  questions_status: string
  questions_error: string
  skill_cards: PrepSkillCard[]
  skill_card_count?: number
  created_at: number
  updated_at: number
}

export interface LaunchPack {
  space_id: number
  title: string
  role: string
  company: string
  briefing: string[]
  project_anchors: Array<{ name: string; anchors: string[]; likely_followups: string[] }>
  question_groups: Record<string, string[]>
  risk_prompts: string[]
  readiness: { has_jd: boolean; has_resume: boolean; project_count: number; question_count: number }
}

export type PrepSpaceLite = Pick<
  PrepSpace,
  'id' | 'title' | 'role' | 'company' | 'insight_status' | 'questions_status'
> & { skill_card_count: number; updated_at: number }


// --- Mock interview practice ---
export interface PrepPracticeQuestion {
  question: string
  type: string
  why: string
  origin?: string
  persona?: { role: string; demeanor: string; domain?: string }
  round_type?: string
  difficulty?: string
}

export interface PrepPracticeFeedback {
  strengths: string[]
  risks: string[]
  scorecard: Record<string, number>
  improvement_advice: string
  follow_up_questions: string[]
  tags: string[]
  content?: {
    strengths: string[]
    risks: string[]
    scorecard: Record<string, number>
    improvement_advice: string
    follow_up_questions: string[]
    tags: string[]
  }
  delivery?: {
    answer_chars?: number
    sentence_count?: number
    time_to_conclusion_proxy_chars?: number
    findings?: string[]
  }
}

export interface PrepPracticeReport {
  review_session_id: number
  summary_markdown: string
  strong_points: string[]
  weak_points: string[]
  turn_count: number
  avg_score: number | null
  content_coach?: { strong_points?: string[]; weak_points?: string[] }
  delivery_coach?: { findings?: string[] }
  practice_config?: Record<string, unknown>
}

export interface SessionInfo {
  id: string
  label: string
  created_at: number
  qa_count: number
  transcription_count: number
  is_active: boolean
  is_recording: boolean
  is_paused: boolean
}

export interface PrepPracticeAnswerResult {
  done: boolean
  answered: number
  feedback: PrepPracticeFeedback
  next_question?: PrepPracticeQuestion | null
  report?: PrepPracticeReport | null
}


// --- Skill card workbench (interactive) ---
export interface SkillBuilderQuestion {
  project: string
  project_index: number
  project_total: number
  question: string
  question_index: number
  question_total: number
}

export interface SkillBuilderAnswerResult {
  done?: boolean
  project?: string
  project_index?: number
  project_total?: number
  question?: string
  question_index?: number
  question_total?: number
  card_saved?: Record<string, unknown> | null
  project_done?: string
}

// --- 本地语音识别组件（安装包不再内置 faster-whisper / ctranslate2 / onnxruntime 时按需下载） ---
export type LocalAsrPackState = 'idle' | 'downloading' | 'installing' | 'ready' | 'error'

/** 当前阶段：wheels = 下载运行时组件，model = 下载 Whisper 模型权重。 */
export type LocalAsrPackPhase = 'wheels' | 'model' | null

export interface LocalAsrPackStatus {
  pack_version: string
  /** 组件的绝对安装路径，仅用于展示。 */
  install_dir: string
  models_dir: string
  /** 当前安装包已内置运行时：前端不再显示下载入口。 */
  bundled: boolean
  /** 组件文件已落盘。 */
  installed: boolean
  /** 运行时此刻能否被真正 import。 */
  importable: boolean
  /** 安装完成时写入 pack.json 的文件数与字节数，展示用。 */
  installed_files: number | null
  installed_bytes: number | null
  /** 需要下载的 wheel 数量。 */
  wheels: number
  /** 需要下载的总字节数。 */
  pack_bytes: number
  /** 当前配置的 Whisper 模型名。 */
  model: string
  model_present: boolean
  state: LocalAsrPackState
  phase: LocalAsrPackPhase
  /** 当前阶段的进度，0..1。 */
  progress: number
  bytes: number
  total: number
  files_done: number
  files_total: number
  error: string | null
}

export const api = {
  getConfig: () => request('/api/config'),
  // 本机暴露自检：报告仍是明文的产物，不做承诺。
  // verdict 为 PROTECTED 之外的状态都不是通过：EXPOSED 是已知明文，UNKNOWN 是查不清。
  privacyExposure: () => request<{
    data_dir: string
    platform: string
    verdict: 'PROTECTED' | 'EXPOSED' | 'UNKNOWN'
    gaps: string[]
    unknowns: string[]
    at_rest: {
      available: boolean
      scheme: string
      asset_policy: Record<string, string>
      failures: { count: number; reasons: Record<string, number>; last: string | null }
    }
    databases: {
      status: 'ok' | 'missing' | 'unreadable'
      note: string | null
      files: { name: string; bytes: number | null; wal_bytes: number; shm_bytes: number }[]
    }
    resume_uploads: { total: number; protected: number; plaintext: number; unreadable: number; status: string }
    resume_rows: {
      db_present: boolean
      db_readable: boolean
      total: number
      protected: number
      partial: number
      exposed: number
      unverified: number
      damaged: number
      empty: number
      status: string
      note: string | null
      fields: Record<string, Record<string, number>>
    }
    disk_encryption: { checked: boolean; protected: boolean | null; source: string | null; volume?: string }
  }>('/api/privacy/exposure'),
  updateConfig: (data: Record<string, any>) =>
    request('/api/config', { method: 'POST', body: JSON.stringify(data) }),
  modelsLayout: (data: {
    order?: number[]
    enabled?: boolean[]
    max_parallel_answers?: number
    active_model?: number
  }) => request('/api/config/models-layout', { method: 'POST', body: JSON.stringify(data) }),
  getModelsFull: () => request<{ models: import('@/stores/configStore').ModelFullInfo[] }>('/api/config/models-full'),
  getOptions: () => request('/api/options'),
  getDevices: () => request('/api/devices'),
  uploadResume: async (file: File): Promise<ResumeUploadResult> => {
    const fd = new FormData()
    fd.append('file', file)
    const token = getAuthToken()
    const headers: Record<string, string> = {}
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetchBackend(buildApiUrl('/api/resume'), {
      method: 'POST',
      body: fd,
      headers,
    })
    if (!res.ok) {
      throw new Error(await buildResponseErrorMessage(res, '上传失败'))
    }
    return res.json()
  },
  deleteResume: () => request('/api/resume', { method: 'DELETE' }),
  resumeHistory: () => request<{ items: ResumeHistoryItem[]; max: number }>('/api/resume/history'),
  resumeHistoryApply: (id: number) =>
    request<{ ok: boolean; history_id: number; length: number; preview: string }>(
      `/api/resume/history/${id}/apply`,
      { method: 'POST' },
    ),
  resumeHistoryDelete: (id: number) =>
    request<{ ok: boolean }>(`/api/resume/history/${id}`, { method: 'DELETE' }),
  resumeHistoryDetail: (id: number) => request<ResumeHistoryDetail>(`/api/resume/history/${id}`),
  resumeHistoryUpdate: (id: number, summary: string) =>
    request<{ ok: boolean; length: number }>(`/api/resume/history/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ summary }),
    }),
  start: (device_id?: number | null, candidate_mic_device_id?: number | null) =>
    request('/api/start', {
      method: 'POST',
      body: JSON.stringify({
        ...(device_id != null ? { device_id } : {}),
        ...(candidate_mic_device_id != null ? { candidate_mic_device_id } : {}),
      }),
    }),
  stop: () => request('/api/stop', { method: 'POST' }),
  pause: () => request('/api/pause', { method: 'POST' }),
  resume: (device_id?: number, candidate_mic_device_id?: number | null) => request('/api/unpause', {
    method: 'POST',
    body: JSON.stringify({
      ...(device_id != null ? { device_id } : {}),
      ...(candidate_mic_device_id != null ? { candidate_mic_device_id } : {}),
    }),
  }),
  clear: () => request('/api/clear', { method: 'POST' }),
  ask: (text: string, image?: string) =>
    request('/api/ask', { method: 'POST', body: JSON.stringify({ text, image }) }),
  cancelAsk: () => request('/api/ask/cancel', { method: 'POST' }),
  preflightScenarios: () => request<{ scenarios: { id: string; label: string; question: string; recommended: boolean }[] }>('/api/preflight/scenarios'),
  preflightRun: (scenario_id: string, device_id?: number | null) =>
    request('/api/preflight/run', { method: 'POST', body: JSON.stringify({ scenario_id, device_id: device_id ?? undefined }) }),
  preflightStatus: () => request('/api/preflight/status'),
  examPreflightRun: () =>
    request<{ ok: boolean; preflight_id: string }>('/api/exam-preflight/run', { method: 'POST', body: '{}' }),
  examPreflightStatus: () => request('/api/exam-preflight/status'),
  audioOutputTest: () =>
    request<{ ok: boolean; elapsed_sec: number }>('/api/audio-test/output', { method: 'POST', body: '{}' }),
  audioInputTest: (device_id: number, duration_sec = 1.2) =>
    request<{
      ok: boolean
      device_id: number
      elapsed_sec: number
      samples?: number
      rms: number
      peak: number
      has_signal: boolean
      detail: string
    }>('/api/audio-test/input', { method: 'POST', body: JSON.stringify({ device_id, duration_sec }) }),
  audioInputMonitorStart: (device_id: number) =>
    request<{
      running: boolean
      device_id: number
      rms: number
      peak: number
      level_pct: number
      has_signal: boolean
      error?: string | null
    }>('/api/audio-test/input/start', { method: 'POST', body: JSON.stringify({ device_id }) }),
  audioInputMonitorStatus: () =>
    request<{
      running: boolean
      device_id: number | null
      rms: number
      peak: number
      level_pct: number
      has_signal: boolean
      error?: string | null
    }>('/api/audio-test/input/status'),
  audioInputMonitorStop: () =>
    request<{ running: boolean }>('/api/audio-test/input/stop', { method: 'POST', body: '{}' }),
  /** 服务端截取本机主屏左半幅 + VL 写码（手机端用，不经过手机截图 API） */
  askFromServerScreen: () =>
    request('/api/ask-from-server-screen', { method: 'POST', body: '{}' }),
  captureServerScreen: () =>
    request<{ ok: boolean; image: string }>('/api/capture-server-screen', { method: 'POST', body: '{}' }),
  askFromServerScreens: (images: string[]) =>
    request('/api/ask-from-server-screens', { method: 'POST', body: JSON.stringify({ images }) }),
  getSttStatus: () => request('/api/stt/status'),
  // 本地语音识别组件：状态 / 后台安装 / 卸载，三者返回同一份状态。
  getLocalAsrPack: () => request<LocalAsrPackStatus>('/api/stt/local-pack'),
  installLocalAsrPack: (model?: string) => {
    const trimmed = (model ?? '').trim()
    return request<LocalAsrPackStatus>('/api/stt/local-pack/install', {
      method: 'POST',
      body: JSON.stringify(trimmed ? { model: trimmed } : {}),
    })
  },
  uninstallLocalAsrPack: () =>
    request<LocalAsrPackStatus>('/api/stt/local-pack/uninstall', { method: 'POST', body: '{}' }),
  askFromServerScreenRegion: (region: { left: number; top: number; width: number; height: number }) =>
    request('/api/ask-from-server-screen-region', { method: 'POST', body: JSON.stringify(region) }),
  checkModelsHealth: () => request('/api/models/health', { method: 'POST' }),
  /** 当前各模型健康状态（检测中/可用/不可用） */
  getModelsHealth: () => request<{
    health: Record<string, string>
    detail?: Record<string, string>
    latency?: Record<string, number>
    fingerprint?: Record<string, string>
  }>('/api/models/health'),
  listRemoteModels: (payload: { api_base_url: string; api_key: string; model_index?: number }) =>
    request<{ models: { id: string; owned_by?: string | null }[] }>('/api/models/list', { method: 'POST', body: JSON.stringify(payload) }),
  checkSingleModelHealth: (index: number) => request('/api/models/health/' + index, { method: 'POST' }),
  probeModelCapabilities: (index: number) =>
    request<{
      ok: boolean
      detail?: string
      latency_ms?: number
      supports_vision: boolean
      supports_think: boolean
      think_style: string
      think_params: Record<string, unknown>
      think_disabled_params: Record<string, unknown>
      vision_detail?: string
      think_detail?: string
      think_disabled_detail?: string
    }>('/api/models/probe/' + index, { method: 'POST' }),
  sttTest: () => request<{ ok: boolean; detail?: string; text?: string }>('/api/stt/test', { method: 'POST' }),

  // Knowledge
  knowledgeSummary: () => request('/api/knowledge/summary'),
  knowledgeHistory: (page: number = 1, pageSize: number = 20) =>
    request(`/api/knowledge/history?page=${page}&page_size=${pageSize}`),
  knowledgeReset: () => request('/api/knowledge/reset', { method: 'DELETE' }),

  // Review (面试复盘)
  reviewSessions: (page: number = 1, pageSize: number = 20) =>
    request(`/api/review/sessions?page=${page}&page_size=${pageSize}`),
  reviewSessionDetail: (sessionId: number) =>
    request(`/api/review/sessions/${sessionId}`),
  reviewUpdateSession: (sessionId: number, data: { title?: string; company?: string; role?: string; application_id?: number | null }) =>
    request(`/api/review/sessions/${sessionId}`, { method: 'PATCH', body: JSON.stringify(data) }),
  reviewTriggerAnalysis: (sessionId: number) =>
    request<{ status: string; message: string }>(`/api/review/sessions/${sessionId}/generate`, { method: 'POST', body: '{}' }),
  reviewCreateManual: (data: { transcript: string; title?: string; company?: string; role?: string; analyze?: boolean }) =>
    request<{ session_id: number; turn_count: number; status: string }>('/api/review/sessions/manual', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  copilotStrategyGenerate: (data: { space_id?: number | null; role?: string; jd_text?: string; resume_text?: string }) =>
    request<{ ok: boolean; space_id: number | null; tree: unknown }>('/api/copilot/strategy-tree', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  copilotStrategyGet: (spaceId?: number | null) =>
    request<{ tree: unknown; active_space_id: number | null }>(
      `/api/copilot/strategy-tree${spaceId != null ? `?space_id=${spaceId}` : ''}`,
    ),
  copilotStrategyActivate: (spaceId?: number | null) =>
    request<{ ok: boolean; tree: unknown }>('/api/copilot/strategy-tree/activate', {
      method: 'POST',
      body: JSON.stringify({ space_id: spaceId ?? null }),
    }),
  reviewUpdateTurn: (sessionId: number, qaId: string, data: { question_text: string; candidate_answer_text: string; analyze?: boolean }) =>
    request(`/api/review/sessions/${sessionId}/turns/${encodeURIComponent(qaId)}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
  reviewDeleteTurn: (sessionId: number, qaId: string, analyze = true) =>
    request(`/api/review/sessions/${sessionId}/turns/${encodeURIComponent(qaId)}?analyze=${analyze}`, { method: 'DELETE' }),
  reviewUploadAudio: (file: File, title?: string) => {
    const form = new FormData()
    form.append('file', file)
    if (title) form.append('title', title)
    return uploadRequest<{ job_id: string; status: string }>('/api/review/upload-audio', form)
  },
  reviewUploadStatus: (jobId: string) =>
    request<{ stage: string; session_id?: number; turn_count?: number; error?: string }>(`/api/review/upload-audio/${jobId}`),
  reviewAsrCorrectionTest: (data?: { question?: string; answer?: string }) =>
    request<{
      ok: boolean
      model_name: string
      model: string
      original: string
      corrected: string
      changed: boolean
      detail?: string
    }>('/api/review/asr-correction-test', {
      method: 'POST',
      body: JSON.stringify(data ?? {}),
    }),
  reviewCurrent: () =>
    request('/api/review/current'),
  reviewProfile: () =>
    request('/api/review/profile'),

  // Resume optimizer
  resumeOptimize: (jd: string) =>
    request('/api/resume/optimize', { method: 'POST', body: JSON.stringify({ jd }) }),

  // Token
  tokenStats: () => request('/api/token/stats'),
  sessionsList: () => request<{ items: SessionInfo[]; active_id: string }>('/api/sessions'),
  sessionsCreate: (label?: string) => request(`/api/sessions`, { method: 'POST', body: JSON.stringify({ label: label ?? '' }) }),
  sessionsActivate: (id: string) => request(`/api/sessions/${id}/activate`, { method: 'POST', body: '{}' }),
  sessionsRename: (id: string, label: string) => request(`/api/sessions/${id}`, { method: 'PATCH', body: JSON.stringify({ label }) }),
  sessionsDelete: (id: string) => request(`/api/sessions/${id}`, { method: 'DELETE' }),
  updateMemo: (text: string) => request('/api/assist/memo', { method: 'POST', body: JSON.stringify({ text }) }),
  questionBoundaryStatus: () => request<{ pending: boolean; raw_text: string; utterances: string[] }>('/api/question-boundary'),
  questionBoundaryFlush: () => request<{ ok: boolean; flushed: boolean }>('/api/question-boundary/flush', { method: 'POST', body: '{}' }),
  questionBoundaryDiscard: () => request<{ ok: boolean; discarded: boolean }>('/api/question-boundary/discard', { method: 'POST', body: '{}' }),
  exportReview: (sessionId: number, format: 'md' | 'json' = 'md') =>
    request(`/api/review/sessions/${sessionId}/export?format=${format}`),

  // Job tracker (desktop / local SQLite)
  jobTrackerStages: () => request<{ stages: string[] }>('/api/job-tracker/stages'),
  jobTrackerApplications: (params?: { stage?: string; q?: string; sort_by?: string; sort_dir?: string }) => {
    const sp = new URLSearchParams()
    if (params?.stage) sp.set('stage', params.stage)
    if (params?.q) sp.set('q', params.q)
    if (params?.sort_by) sp.set('sort_by', params.sort_by)
    if (params?.sort_dir) sp.set('sort_dir', params.sort_dir)
    const qs = sp.toString()
    return request<{ items: Record<string, unknown>[] }>(`/api/job-tracker/applications${qs ? `?${qs}` : ''}`)
  },
  jobTrackerCreateApplication: (body: Record<string, unknown>) =>
    request('/api/job-tracker/applications', { method: 'POST', body: JSON.stringify(body) }),
  jobTrackerPatchApplication: (id: number, body: Record<string, unknown>) =>
    request(`/api/job-tracker/applications/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  jobTrackerDeleteApplication: (id: number) =>
    request(`/api/job-tracker/applications/${id}`, { method: 'DELETE' }),
  jobTrackerApplicationReviews: (id: number) =>
    request<{ items: Record<string, unknown>[] }>(`/api/job-tracker/applications/${id}/reviews`),
  jobTrackerBatchStage: (ids: number[], stage: string) =>
    request('/api/job-tracker/applications/batch-stage', {
      method: 'PATCH',
      body: JSON.stringify({ ids, stage }),
    }),
  jobTrackerReorderStage: (stage: string, orderedIds: number[]) =>
    request<{ updated: number }>('/api/job-tracker/applications/reorder-stage', {
      method: 'PATCH',
      body: JSON.stringify({ stage, ordered_ids: orderedIds }),
    }),
  jobTrackerListOffers: () => request<{ items: Record<string, unknown>[] }>('/api/job-tracker/offers'),
  jobTrackerUpsertOffer: (body: Record<string, unknown>) =>
    request('/api/job-tracker/offers', { method: 'POST', body: JSON.stringify(body) }),
  jobTrackerPatchOffer: (id: number, body: Record<string, unknown>) =>
    request(`/api/job-tracker/offers/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  jobTrackerDeleteOffer: (id: number) =>
    request(`/api/job-tracker/offers/${id}`, { method: 'DELETE' }),
  jobTrackerCompare: (offer_ids: number[]) =>
    request<{ items: Record<string, unknown>[] }>('/api/job-tracker/compare', {
      method: 'POST',
      body: JSON.stringify({ offer_ids }),
    }),

  // Knowledge Base
  kbStatus: () => request<KBStatus>('/api/kb/status'),
  kbDocs: (limit?: number) =>
    request<{ items: KBDoc[] }>(`/api/kb/docs${limit ? `?limit=${limit}` : ''}`),
  kbSearch: (query: string, k = 4, min_score = 0) =>
    request<{ hits: KBHit[] }>('/api/kb/search', {
      method: 'POST',
      body: JSON.stringify({ query, k, min_score }),
    }),
  kbHitsRecent: (limit = 50) =>
    request<{ items: KBRecentHit[] }>(`/api/kb/hits/recent?limit=${limit}`),
  kbReindex: () => request<Record<string, unknown>>('/api/kb/reindex', { method: 'POST', body: '{}' }),
  kbDelete: (path: string) =>
    request<{ ok: boolean }>(`/api/kb/docs?path=${encodeURIComponent(path)}`, { method: 'DELETE' }),
  kbUpload: async (file: File, subdir = ''): Promise<{ path: string; size: number }> => {
    const fd = new FormData()
    fd.append('file', file)
    if (subdir) fd.append('subdir', subdir)
    const token = getAuthToken()
    const headers: Record<string, string> = {}
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetchBackend(buildApiUrl('/api/kb/upload'), { method: 'POST', body: fd, headers })
    if (!res.ok) {
      throw new Error(await buildResponseErrorMessage(res, '上传失败'))
    }
    return res.json()
  },

  // Prep space (per-role interview preparation)
  prepListSpaces: () => request<{ items: PrepSpaceLite[] }>('/api/prep/spaces'),
  prepCreateSpace: (body: {
    title?: string
    role?: string
    company?: string
    jd_text?: string
    resume_text?: string
    resume_history_id?: number
  }) => request<PrepSpace>('/api/prep/spaces', { method: 'POST', body: JSON.stringify(body) }),
  prepGetSpace: (id: number) => request<PrepSpace>(`/api/prep/spaces/${id}`),
  prepDeleteSpace: (id: number) =>
    request<{ ok: boolean }>(`/api/prep/spaces/${id}`, { method: 'DELETE' }),
  prepGenerate: (id: number) =>
    request<PrepSpace>(`/api/prep/spaces/${id}/generate`, { method: 'POST', body: '{}' }),
  prepActivateLaunchPack: (id: number, policies?: Pick<FreezePackBody, 'ai_policy' | 'human_assistance_policy' | 'share_privacy_policy' | 'screen_context_policy'>) =>
    request<{ ok: boolean; strategy_ready: boolean; strategy_generated: boolean; pack: LaunchPack; interview_pack?: PackSummary | null }>(
      `/api/prep/spaces/${id}/launch-pack`,
      { method: 'POST', body: JSON.stringify(policies ?? {}) },
    ),
  prepReviewSkillCard: (cardId: number, reviewed = true) =>
    request<{ id: number; user_reviewed: boolean }>(`/api/prep/skill-cards/${cardId}/review`, {
      method: 'POST',
      body: JSON.stringify({ reviewed }),
    }),

  // Mock interview practice
  prepPracticeStart: (
    spaceId: number,
    rounds = 5,
    options: {
      round_type?: string
      persona?: string
      demeanor?: string
      difficulty?: string
      question_bank_ids?: number[]
      panel_personas?: Array<{ role: string; demeanor?: string; domain?: string }>
    } = {},
  ) =>
    request<{ practice_id: string; rounds: number; question: PrepPracticeQuestion; weak_points?: string[]; gap_focus?: string[]; config?: Record<string, unknown> }>(
      '/api/prep/practice/start',
      { method: 'POST', body: JSON.stringify({ space_id: spaceId, rounds, ...options }) },
    ),
  prepPracticeAnswer: (practiceId: string, answer: string) =>
    request<PrepPracticeAnswerResult>(`/api/prep/practice/${practiceId}/answer`, {
      method: 'POST',
      body: JSON.stringify({ answer }),
    }),
  prepPracticeFinish: (practiceId: string) =>
    request<{ done: boolean; report: PrepPracticeReport }>(
      `/api/prep/practice/${practiceId}/finish`,
      { method: 'POST', body: '{}' },
    ),
  prepPracticeTranscribe: (deviceId: number, durationSec = 8) =>
    request<{ text: string; duration_sec: number; latency_ms: number }>(
      '/api/prep/practice/transcribe',
      { method: 'POST', body: JSON.stringify({ device_id: deviceId, duration_sec: durationSec }) },
    ),
  prepListen: (deviceId: number, maxSeconds = 30) =>
    request<{ text: string; duration_sec: number; latency_ms: number; heard_speech: boolean }>(
      '/api/prep/listen',
      { method: 'POST', body: JSON.stringify({ device_id: deviceId, max_seconds: maxSeconds }) },
    ),
  prepListenStart: (deviceId: number, maxSeconds = 60) =>
    request<{ ok: boolean; listening: boolean; error?: string }>('/api/prep/listen/start', {
      method: 'POST',
      body: JSON.stringify({ device_id: deviceId, max_seconds: maxSeconds }),
    }),
  prepListenStatus: () =>
    request<{
      active: boolean
      done: boolean
      partial_text: string
      final_text: string
      heard_speech: boolean
      level: number
      duration_sec: number
      elapsed_sec: number
    }>('/api/prep/listen/status'),
  prepListenStop: () =>
    request<{ ok: boolean; text: string; heard_speech: boolean; duration_sec: number }>(
      '/api/prep/listen/stop',
      { method: 'POST', body: '{}' },
    ),

  // Skill card workbench
  prepSkillBuilderStart: (spaceId: number) =>
    request<{ builder_id: string } & SkillBuilderQuestion>('/api/prep/skill-builder/start', {
      method: 'POST',
      body: JSON.stringify({ space_id: spaceId }),
    }),
  prepSkillBuilderAnswer: (builderId: string, text: string) =>
    request<SkillBuilderAnswerResult>(`/api/prep/skill-builder/${builderId}/answer`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  prepSkillBuilderSkip: (builderId: string) =>
    request<SkillBuilderAnswerResult>(`/api/prep/skill-builder/${builderId}/skip`, {
      method: 'POST',
      body: '{}',
    }),

  // R2: facts & sources (provenance and user confirmation are separate axes)
  intelFacts: () => request<FactsPayload>('/api/intelligence/facts'),
  intelUpdateFact: (id: string, body: { user_assertion_status?: UserAssertionStatus; text?: string; source_ids?: string[] }) =>
    request<{ id: string; updated: boolean }>(`/api/intelligence/facts/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  intelDeleteFact: (id: string) =>
    request<{ id: string; deleted: boolean }>(`/api/intelligence/facts/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  intelFactSessions: (id: string) =>
    request<Array<{ id: string; session_id: string; revision: number; created_at: number }>>(
      `/api/intelligence/facts/${encodeURIComponent(id)}/sessions`,
    ),

  // R2: InterviewPack
  intelPack: (sessionId?: string) =>
    request<{ session_id: string; frozen: boolean; pack: PackSummary | null; revisions: Array<{ id: string; revision: number; reason: string; created_at: number }> }>(
      `/api/intelligence/pack${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''}`,
    ),
  intelFreezePack: (body: FreezePackBody) =>
    request<PackSummary>('/api/intelligence/pack/freeze', { method: 'POST', body: JSON.stringify(body) }),
  intelRevisePack: (packId: string, body: { job_id?: string; refresh_candidate?: boolean; reason?: string }) =>
    request<PackSummary>(`/api/intelligence/pack/${encodeURIComponent(packId)}/revise`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  intelPreflight: (sessionId?: string) =>
    request<{ session_id: string; can_start_formal_session: boolean; items: PreflightItem[] }>(
      `/api/intelligence/preflight${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''}`,
    ),

  // R2: session claims
  intelSessionClaims: (sessionId?: string) =>
    requestArray<SessionClaimItem>(`/api/intelligence/session-claims${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''}`),
  intelResolveSessionClaim: (id: string, action: string) =>
    request<SessionClaimItem>(`/api/intelligence/session-claims/${encodeURIComponent(id)}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ action }),
    }),
  intelReviewSessionClaim: (id: string, decision: 'confirm' | 'deny' | 'forget') =>
    request<{ id: string; long_term_claim_id: string }>(`/api/intelligence/session-claims/${encodeURIComponent(id)}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    }),
  intelLatency: () =>
    request<{ summary: Record<string, unknown>; recent: Array<Record<string, unknown>>; predictive: Record<string, number> }>(
      '/api/intelligence/latency',
    ),

  // R2: stories / voice / skill cards
  intelStories: () => requestArray<StoryItem>('/api/intelligence/stories'),
  intelCreateStory: (body: Omit<StoryItem, 'id' | 'updated_at' | 'tags'> & { tags?: string[] }) =>
    request<{ id: string }>('/api/intelligence/stories', { method: 'POST', body: JSON.stringify(body) }),
  intelUpdateStory: (id: string, body: Omit<StoryItem, 'id' | 'updated_at' | 'tags'> & { tags?: string[] }) =>
    request<{ id: string }>(`/api/intelligence/stories/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(body) }),
  intelDeleteStory: (id: string) =>
    request<{ id: string; deleted: boolean }>(`/api/intelligence/stories/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  intelVoice: () => request<VoicePreferences>('/api/intelligence/voice-preferences'),
  intelSaveVoice: (body: VoicePreferences) =>
    request<VoicePreferences>('/api/intelligence/voice-preferences', { method: 'PUT', body: JSON.stringify(body) }),
  intelSkillCards: () => requestArray<SkillCardOverview>('/api/intelligence/skill-cards'),
  intelReviewR2: (reviewSessionId: number) =>
    request<{ review_session_id: number; turns: Array<Record<string, unknown>>; session_claims: Array<Record<string, unknown>> }>(
      `/api/intelligence/review/${reviewSessionId}/r2`,
    ),
  intelDiagnostics: () => request<Record<string, unknown>>('/api/intelligence/diagnostics'),
  intelExplainError: (detail: string) =>
    request<{ kind: string; cause: string; action: string }>('/api/intelligence/diagnostics/explain', {
      method: 'POST',
      body: JSON.stringify({ detail }),
    }),
  // R2 Human Coach (candidate side)
  coachSessions: () =>
    request<{ sessions: Array<Record<string, unknown>>; public_relay: string }>('/api/coach/sessions'),
  coachCreate: (body: { session_kind: 'practice' | 'live' | 'conversation'; target_session_id?: string; permissions: Record<string, boolean>; lan?: boolean; ttl_min?: number }) =>
    request<{ id: string; urls: Record<string, string>; public_relay: string }>('/api/coach/sessions', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  coachRevoke: (id: string) =>
    request<{ id: string; revoked: boolean }>(`/api/coach/sessions/${encodeURIComponent(id)}/revoke`, { method: 'POST', body: '{}' }),

  // v1.3/v1.4 goal-centered product experience
  productGoals: () => request<{ items: ProductGoal[] }>('/api/product/goals'),
  productGoal: (goalId: number) => request<ProductGoal>(`/api/product/goals/${goalId}`),
  productPatchGoal: (goalId: number, body: Partial<Pick<ProductGoal, 'stage' | 'interview_round' | 'next_interview_at' | 'next_focus' | 'offer'>>) =>
    request<ProductGoal>(`/api/product/goals/${goalId}`, { method: 'PATCH', body: JSON.stringify(body) }),
  productQuickNotes: (goalId?: number) =>
    request<{ items: QuickNote[] }>(`/api/product/quick-notes${goalId != null ? `?goal_id=${goalId}` : ''}`),
  productCreateQuickNote: (body: { title: string; content?: string; scope?: string; goal_id?: number | null; pinned?: boolean }) =>
    request<QuickNote>('/api/product/quick-notes', { method: 'POST', body: JSON.stringify(body) }),
  productPatchQuickNote: (id: number, body: Partial<QuickNote>) =>
    request<QuickNote>(`/api/product/quick-notes/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  productDeleteQuickNote: (id: number) =>
    request<{ ok: boolean }>(`/api/product/quick-notes/${id}`, { method: 'DELETE' }),
  productQuestionBanks: () => request<{ items: QuestionBank[] }>('/api/product/question-banks'),
  productCreateQuestionBank: (body: { name: string; scope?: string; role?: string; company?: string; source_type?: string }) =>
    request<QuestionBank>('/api/product/question-banks', { method: 'POST', body: JSON.stringify(body) }),
  productQuestionBank: (id: number) => request<QuestionBank>(`/api/product/question-banks/${id}`),
  productAddQuestion: (bankId: number, body: { question: string; category?: string; difficulty?: string; origin?: string; source_url?: string }) =>
    request<QuestionBankItem>(`/api/product/question-banks/${bankId}/items`, { method: 'POST', body: JSON.stringify(body) }),
  productPins: (params?: { sessionId?: string; goalId?: number }) => {
    const q = new URLSearchParams()
    if (params?.sessionId) q.set('session_id', params.sessionId)
    if (params?.goalId != null) q.set('goal_id', String(params.goalId))
    return request<{ items: PinMoment[] }>(`/api/product/pins${q.size ? `?${q}` : ''}`)
  },
  productCreatePin: (body: { session_id?: string; goal_id?: number | null; turn_id?: string; label?: string; question?: string; transcript_excerpt?: string; note?: string }) =>
    request<PinMoment>('/api/product/pins', { method: 'POST', body: JSON.stringify(body) }),
  productEvent: (name: string, body: { goal_id?: number | null; session_id?: string; payload?: Record<string, unknown> } = {}) =>
    request<{ ok: boolean }>('/api/product/events', { method: 'POST', body: JSON.stringify({ name, ...body }) }),
  productEventSummary: (goalId?: number) =>
    request<{ events: Record<string, number> }>(`/api/product/events/summary${goalId != null ? `?goal_id=${goalId}` : ''}`),
}

/** Shared transport for sibling API modules (lib/productApi.ts). */
export { request as apiRequest, uploadRequest as apiUpload }
