import { useEffect, useMemo, useState } from 'react'
import { Archive, ArrowLeft, Download, Play, Plus, RotateCcw, ShieldCheck, Trash2 } from 'lucide-react'
import { conversationApi } from '@/lib/conversationApi'
import { productApi } from '@/lib/productApi'
import type { AssistanceMode, CaptureMode, ConversationContinue, ConversationDraftAction, ConversationExternalExecution, ConversationFeedbackReview, ConversationGoal, ConversationItem, ConversationParticipant, ConversationPreflight, ProcessingMode } from '@/lib/conversationContracts'
import { navigate, paths, type ConversationTab } from '@/lib/router'
import { EmptyState, ErrorState, Field, Loading, Page, PageHeader, PrimaryButton, SecondaryButton, Section, StatusBadge, Tabs, inputCls, useAsync } from '@/components/os/ui'

function ItemRow({ item, onChanged }: { item: ConversationItem; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const review = async (action: 'CONFIRM' | 'REJECT' | 'DONE') => {
    setBusy(true)
    try { await conversationApi.reviewItem(item.id, action, item.owner_id ? {} : { owner_id: 'me' }); onChanged() } finally { setBusy(false) }
  }
  const tone = item.state === 'AGREED' || item.state === 'COMMITTED' || item.state === 'DONE' ? 'ok' : item.review_status === 'AI_EXTRACTED' ? 'warn' : 'muted'
  return (
    <div className="rounded-xl border border-bg-tertiary/70 px-3 py-2">
      <div className="flex flex-wrap items-center gap-2"><span className="text-sm text-text-primary">{item.title}</span><StatusBadge tone={tone}>{item.state}</StatusBadge>{item.review_status === 'AI_EXTRACTED' ? <StatusBadge tone="warn">待确认</StatusBadge> : null}</div>
      <div className="mt-1 text-[11px] text-text-muted">来源 {item.source_refs.length ? item.source_refs.map((s) => s.kind).join(' · ') : '未附来源'}{item.owner_id ? ` · owner ${item.owner_id}` : ''}</div>
      {item.review_status === 'AI_EXTRACTED' ? <div className="mt-2 flex gap-2"><SecondaryButton disabled={busy} onClick={() => review('CONFIRM')}>确认</SecondaryButton><SecondaryButton disabled={busy} onClick={() => review('REJECT')}>拒绝</SecondaryButton></div> : item.state === 'COMMITTED' ? <div className="mt-2"><SecondaryButton disabled={busy} onClick={() => review('DONE')}>标记完成</SecondaryButton></div> : null}
    </div>
  )
}

const DRAFT_EXECUTION_CAPABILITY: Record<ConversationDraftAction['kind'], string> = {
  FOLLOWUP_EMAIL_DRAFT: 'email.send',
  CREATE_TASK_DRAFT: 'task.create',
  CREATE_ISSUE_DRAFT: 'issue.create',
  UPDATE_DECISION_LOG_DRAFT: 'decision_log.write',
}

function PilotFeedbackPanel({ sessionId }: { sessionId: string }) {
  const [review, setReview] = useState<ConversationFeedbackReview | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')

  const reload = async () => {
    const next = await conversationApi.feedbackReview(sessionId)
    setReview(next)
  }

  useEffect(() => {
    let alive = true
    conversationApi.feedbackReview(sessionId)
      .then((next) => { if (alive) setReview(next) })
      .catch((e) => { if (alive) setError(e instanceof Error ? e.message : String(e)) })
    return () => { alive = false }
  }, [sessionId])

  const submit = async (
    kind: 'GUIDANCE' | 'SILENCE' | 'CONTINUE' | 'SESSION_OUTCOME',
    targetId: string,
    labels: Record<string, boolean | number | null>,
  ) => {
    const key = `${kind}:${targetId || 'session'}:${Object.keys(labels)[0] || 'label'}`
    setBusy(key); setError(''); setSaved('')
    try {
      await conversationApi.recordFeedback(sessionId, { kind, target_id: targetId, labels })
      await reload()
      setSaved('已保存在本机')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy('')
    }
  }

  if (!review) {
    return <div className="mt-4 rounded-xl border border-bg-tertiary/70 p-3 text-xs text-text-muted">正在载入本机试用反馈…</div>
  }

  const outcome = review.session_outcome?.labels ?? {}
  const continueLabels = review.continue_feedback?.labels ?? {}
  return (
    <details className="mt-4 rounded-xl border border-accent-blue/20 bg-bg-primary/55 p-3" data-testid="conversation-pilot-feedback">
      <summary className="cursor-pointer text-xs font-semibold text-text-secondary">试用反馈 · 仅保存在本机</summary>
      <div className="mt-3 rounded-lg border border-bg-tertiary/70 bg-bg-secondary/25 p-3">
        <div className="flex flex-wrap items-center gap-2"><StatusBadge tone="info">LOCAL ONLY</StatusBadge><StatusBadge tone="muted">SELF REPORT</StatusBadge><StatusBadge tone="muted">NO TELEMETRY</StatusBadge></div>
        <p className="mt-2 text-[11px] leading-relaxed text-text-muted">这些是你明确填写的质量标签，不会从 Pin / 忽略 / 点击率推断。它们可进入本机 human-label 评估，但不会自动证明“真实外部用户已验证”，也不会自动把 v2 升为 Stable 或 PMF。</p>
      </div>

      {review.guidance.length ? <div className="mt-4 space-y-3">
        <div className="text-xs font-semibold text-text-secondary">这场显示过的 Guidance</div>
        {review.guidance.slice(0, 8).map(({ event, feedback }) => {
          const labels = feedback?.labels ?? {}
          return <div key={event.id} className="rounded-lg border border-bg-tertiary/70 p-3">
            <div className="flex flex-wrap items-center gap-2"><StatusBadge tone={event.kind === 'RISK' ? 'risk' : 'muted'}>{event.kind}</StatusBadge><span className="text-[10px] text-text-muted">{event.reason}</span></div>
            <p className="mt-1 text-xs text-text-primary">{event.text || event.expression_action}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { useful: true })}>有用{labels.useful === true ? ' ✓' : ''}</SecondaryButton>
              <SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { useful: false })}>没帮上忙{labels.useful === false ? ' ✓' : ''}</SecondaryButton>
              <SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { interruption_regret: true })}>打断了表达{labels.interruption_regret === true ? ' ✓' : ''}</SecondaryButton>
              <SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { interruption_regret: false })}>时机可以{labels.interruption_regret === false ? ' ✓' : ''}</SecondaryButton>
              {event.source_refs.length ? <><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { source_correct: true })}>来源正确{labels.source_correct === true ? ' ✓' : ''}</SecondaryButton><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { source_correct: false })}>来源有误{labels.source_correct === false ? ' ✓' : ''}</SecondaryButton></> : null}
              {event.kind === 'RECALL' ? <><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { recall_correct: true })}>Recall 正确{labels.recall_correct === true ? ' ✓' : ''}</SecondaryButton><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('GUIDANCE', event.id, { recall_correct: false })}>Recall 有误{labels.recall_correct === false ? ' ✓' : ''}</SecondaryButton></> : null}
            </div>
          </div>
        })}
      </div> : <p className="mt-4 text-[11px] text-text-muted">这场没有可标注的已显示 Conversation AI Guidance。</p>}

      {review.silence.length ? <div className="mt-4 space-y-2">
        <div className="text-xs font-semibold text-text-secondary">SILENT / 被抑制的时机</div>
        {review.silence.slice(0, 6).map(({ event, feedback }) => <div key={event.id} className="rounded-lg border border-bg-tertiary/70 p-3">
          <div className="text-[11px] text-text-muted">{event.kind} · {event.reason}</div>
          <div className="mt-2 flex flex-wrap gap-2">
            <SecondaryButton disabled={Boolean(busy)} onClick={() => submit('SILENCE', event.id, { silence_correct: true })}>保持沉默是对的{feedback?.labels.silence_correct === true ? ' ✓' : ''}</SecondaryButton>
            <SecondaryButton disabled={Boolean(busy)} onClick={() => submit('SILENCE', event.id, { silence_correct: false })}>这里应该提醒{feedback?.labels.silence_correct === false ? ' ✓' : ''}</SecondaryButton>
          </div>
        </div>)}
      </div> : null}

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-bg-tertiary/70 p-3">
          <div className="text-xs font-semibold text-text-secondary">Continue 是否准确？</div>
          <p className="mt-1 text-[10px] text-text-muted">检查 Decision / Commitment / Open Question / 草稿是否只用了已审核真值，owner / due / state / source 是否正确。</p>
          <div className="mt-2 flex gap-2"><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('CONTINUE', '', { writeback_accurate: true })}>准确{continueLabels.writeback_accurate === true ? ' ✓' : ''}</SecondaryButton><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('CONTINUE', '', { writeback_accurate: false })}>有错误{continueLabels.writeback_accurate === false ? ' ✓' : ''}</SecondaryButton></div>
        </div>
        <div className="rounded-lg border border-bg-tertiary/70 p-3">
          <div className="text-xs font-semibold text-text-secondary">还愿意继续用这个 Space 吗？</div>
          <div className="mt-2 flex gap-2"><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('SESSION_OUTCOME', '', { would_reuse_space: true })}>愿意{outcome.would_reuse_space === true ? ' ✓' : ''}</SecondaryButton><SecondaryButton disabled={Boolean(busy)} onClick={() => submit('SESSION_OUTCOME', '', { would_reuse_space: false })}>不愿意{outcome.would_reuse_space === false ? ' ✓' : ''}</SecondaryButton></div>
        </div>
      </div>

      <div className="mt-3 rounded-lg border border-bg-tertiary/70 p-3">
        <div className="text-xs font-semibold text-text-secondary">相比没有成竹，这场认知负担怎样？</div>
        <p className="mt-1 text-[10px] text-text-muted">-2 明显降低 · -1 略有降低 · 0 无变化 · +1 略有增加 · +2 明显增加</p>
        <div className="mt-2 flex flex-wrap gap-2">{[-2, -1, 0, 1, 2].map((value) => <SecondaryButton key={value} disabled={Boolean(busy)} onClick={() => submit('SESSION_OUTCOME', '', { cognitive_load_delta: value })}>{value > 0 ? `+${value}` : value}{outcome.cognitive_load_delta === value ? ' ✓' : ''}</SecondaryButton>)}</div>
      </div>
      {saved ? <p role="status" className="mt-3 text-[11px] text-status-direct">{saved}</p> : null}
      {error ? <p role="alert" className="mt-3 text-[11px] text-status-risk">{error}</p> : null}
    </details>
  )
}

export default function ConversationSpacePage({ spaceId, tab }: { spaceId: string; tab: ConversationTab }) {
  const detail = useAsync(() => conversationApi.space(spaceId), [spaceId])
  const prepare = useAsync(() => conversationApi.prepare(spaceId), [spaceId])
  const materials = useAsync(() => productApi.materials(), [])
  const quickNotes = useAsync(() => productApi.quickNotes(), [])
  const retention = useAsync(() => conversationApi.retentionPreview(spaceId), [spaceId])
  const [capture, setCapture] = useState<CaptureMode>('NOTES_ONLY')
  const [processing, setProcessing] = useState<ProcessingMode>('LOCAL')
  const [mode, setMode] = useState<AssistanceMode>('BALANCED')
  const [consent, setConsent] = useState(false)
  const [preflight, setPreflight] = useState<ConversationPreflight | null>(null)
  const [sessionId, setSessionId] = useState('')
  const [sessionBusy, setSessionBusy] = useState(false)
  const [sessionError, setSessionError] = useState('')
  const [continueData, setContinueData] = useState<ConversationContinue | null>(null)
  const [participantName, setParticipantName] = useState('')
  const [participantRole, setParticipantRole] = useState('')
  const [goalTitle, setGoalTitle] = useState('')
  const [sourceSaving, setSourceSaving] = useState(false)
  const [draft, setDraft] = useState<ConversationDraftAction | null>(null)
  const [integrationBusy, setIntegrationBusy] = useState(false)
  const [githubEnvVar, setGithubEnvVar] = useState('CHENGZHU_GITHUB_TOKEN')
  const [githubRepository, setGithubRepository] = useState('')
  const [googleCalendarEnvVar, setGoogleCalendarEnvVar] = useState('CHENGZHU_GOOGLE_CALENDAR_ACCESS_TOKEN')
  const [googleCalendarId, setGoogleCalendarId] = useState('primary')
  const [googleDriveEnvVar, setGoogleDriveEnvVar] = useState('CHENGZHU_GOOGLE_DRIVE_ACCESS_TOKEN')
  const [googleDriveFolderId, setGoogleDriveFolderId] = useState('root')
  const [googleMailEnvVar, setGoogleMailEnvVar] = useState('CHENGZHU_GOOGLE_MAIL_ACCESS_TOKEN')
  const [microsoftTodoEnvVar, setMicrosoftTodoEnvVar] = useState('CHENGZHU_MICROSOFT_GRAPH_ACCESS_TOKEN')
  const [githubReadEnabled, setGithubReadEnabled] = useState(true)
  const [githubWriteEnabled, setGithubWriteEnabled] = useState(true)
  const [connectorTargets, setConnectorTargets] = useState<Record<string, string>>({})
  const [executionConnectionId, setExecutionConnectionId] = useState('')
  const [executionTarget, setExecutionTarget] = useState('')
  const [execution, setExecution] = useState<ConversationExternalExecution | null>(null)
  const [lifecycleMessage, setLifecycleMessage] = useState('')

  useEffect(() => { if (detail.data?.default_mode) setMode(detail.data.default_mode) }, [detail.data?.default_mode])

  const tabs = useMemo<Array<[ConversationTab, string, number?]>>(() => [
    ['overview', '概览'],
    ['prepare', '准备'],
    ['sessions', '会话', detail.data?.sessions.length ?? 0],
    ['decisions', '决策', detail.data?.decisions.filter((x) => x.state === 'AGREED').length ?? 0],
  ], [detail.data])

  if (detail.loading) return <Page><Loading /></Page>
  if (detail.error || !detail.data) return <Page><ErrorState message={detail.error ?? '对话空间不存在'} onRetry={detail.reload} /></Page>
  const space = detail.data
  const githubProvider = (integrationCatalog.data?.items ?? []).find((provider) => provider.provider_id === 'GITHUB')
  const googleCalendarProvider = (integrationCatalog.data?.items ?? []).find((provider) => provider.provider_id === 'GOOGLE_CALENDAR')
  const googleDriveProvider = (integrationCatalog.data?.items ?? []).find((provider) => provider.provider_id === 'GOOGLE_DRIVE')
  const googleMailProvider = (integrationCatalog.data?.items ?? []).find((provider) => provider.provider_id === 'GOOGLE_MAIL')
  const microsoftTodoProvider = (integrationCatalog.data?.items ?? []).find((provider) => provider.provider_id === 'MICROSOFT_GRAPH')
  const draftCapability = draft ? DRAFT_EXECUTION_CAPABILITY[draft.kind] : ''
  const compatibleExecutionConnections = (integrationConnections.data?.items ?? []).filter(
    (connection) => connection.status === 'CONNECTED'
      && connection.adapter_available
      && connection.granted_capabilities.includes(draftCapability),
  )
  const selectedExecutionConnection = compatibleExecutionConnections.find((connection) => connection.id === executionConnectionId)
  const executionNeedsRepository = selectedExecutionConnection?.provider_id === 'GITHUB' && draftCapability === 'issue.create'
  const executionNeedsEmail = selectedExecutionConnection?.provider_id === 'GOOGLE_MAIL' && draftCapability === 'email.send'
  const executionNeedsTodoList = selectedExecutionConnection?.provider_id === 'MICROSOFT_GRAPH' && draftCapability === 'task.create'
  const validExecutionEmail = /^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$/.test(executionTarget.trim())
  const validTodoTarget = /^(?:default|[^\r\n\0\/?#]{1,500})$/.test(executionTarget.trim() || 'default')
  const executionRetrySafe = execution?.status === 'FAILED'
    && (execution.response as { retry_safe?: boolean } | undefined)?.retry_safe === true
  const executionReconciliation = (execution?.response as {
    reconciliation?: { source?: string; outcome?: string; note?: string; provider_reference?: string; recorded_at?: number }
  } | undefined)?.reconciliation
  const executionCanExecute = execution?.status === 'PENDING' || executionRetrySafe
  const outboundRedactionApplied = Boolean(
    (execution?.request as { outbound_redaction_applied?: boolean } | undefined)?.outbound_redaction_applied,
  )
  const gmailRedactionBlocked = selectedExecutionConnection?.provider_id === 'GOOGLE_MAIL' && outboundRedactionApplied

  const makePreflight = async () => {
    setSessionBusy(true); setSessionError('')
    try {
      const session = await conversationApi.createSession(spaceId, { capture_mode: capture, processing_mode: processing, assistance_mode: mode, consent_ack: consent })
      setSessionId(session.id)
      setPreflight(await conversationApi.preflight(session.id))
      await detail.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const addParticipant = async () => {
    if (!participantName.trim() && !participantRole.trim()) return
    setSessionBusy(true); setSessionError('')
    try {
      await conversationApi.addParticipant(spaceId, { display_name: participantName.trim(), role: participantRole.trim() })
      setParticipantName(''); setParticipantRole('')
      await detail.reload(); await prepare.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const addGoal = async () => {
    if (!goalTitle.trim()) return
    setSessionBusy(true); setSessionError('')
    try {
      await conversationApi.addGoal(spaceId, { title: goalTitle.trim() })
      setGoalTitle('')
      await detail.reload(); await prepare.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const setArchived = async (archived: boolean) => {
    setSessionBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      await conversationApi.patchSpace(spaceId, { status: archived ? 'ARCHIVED' : 'ACTIVE' })
      await detail.reload()
      setLifecycleMessage(archived ? '已归档；历史与 provenance 保留。' : '已恢复为 Active。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const setRetentionPreset = async (preset: 'MINIMUM' | 'STANDARD') => {
    setSessionBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      await conversationApi.patchSpace(spaceId, { retention_policy: { preset } })
      await detail.reload(); await retention.reload()
      setLifecycleMessage(`已切换为 ${preset}；这里只更新策略，不会立即删除。`)
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const applyRetention = async () => {
    if (!retention.data) return
    const counts = retention.data.would_delete
    if (!window.confirm(`按当前策略清理本地数据？将删除 transcript ${counts.transcript_segments}、guidance ${counts.guidance_events}、draft ${counts.draft_actions}；已确认事项与 provenance 不删除。`)) return
    setSessionBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const result = await conversationApi.applyRetention(spaceId, true)
      setLifecycleMessage(`已清理：transcript ${result.deleted.transcript_segments ?? 0} · guidance ${result.deleted.guidance_events ?? 0} · draft ${result.deleted.draft_actions ?? 0}`)
      await retention.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const removeSession = async (id: string) => {
    if (!window.confirm('删除这场会话？如果其中有已确认事项，会先保存 provenance tombstone；该事项将不再参与后续 Recall。')) return
    setSessionBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const result = await conversationApi.deleteSession(id, 'TOMBSTONE')
      setLifecycleMessage(`已删除会话；保留 ${result.provenance_tombstones} 条 provenance tombstone。`)
      setContinueData(null)
      await detail.reload(); await prepare.reload(); await retention.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const toggleSource = async (id: string) => {
    const selected = new Set(space.selected_source_ids ?? [])
    if (selected.has(id)) selected.delete(id); else selected.add(id)
    setSourceSaving(true); setSessionError('')
    try { await conversationApi.patchSpace(spaceId, { selected_source_ids: Array.from(selected) }); await detail.reload(); await prepare.reload() }
    catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSourceSaving(false) }
  }

  const toggleQuickNote = async (id: string) => {
    const selected = new Set(space.selected_quick_note_ids ?? [])
    if (selected.has(id)) selected.delete(id); else selected.add(id)
    setSourceSaving(true); setSessionError('')
    try { await conversationApi.patchSpace(spaceId, { selected_quick_note_ids: Array.from(selected) }); await detail.reload(); await prepare.reload() }
    catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSourceSaving(false) }
  }

  const toggleConnectorSnapshot = async (id: string) => {
    const selected = new Set(space.selected_connector_snapshot_ids ?? [])
    if (selected.has(id)) selected.delete(id); else selected.add(id)
    setSourceSaving(true); setSessionError('')
    try {
      await conversationApi.patchSpace(spaceId, { selected_connector_snapshot_ids: Array.from(selected) })
      await detail.reload(); await prepare.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSourceSaving(false) }
  }

  const scheduleCalendarSnapshot = async (snapshotId: string) => {
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const result = await conversationApi.scheduleCalendarSnapshot(spaceId, snapshotId)
      setLifecycleMessage(result.created
        ? 'Calendar event 已显式导入为这个 Space 的 UPCOMING Session，并把该 immutable snapshot 选入 Space；后续 Calendar 更新不会静默改写这场。'
        : '这个 Calendar snapshot 已经导入过；没有重复创建 Session。')
      await detail.reload(); await prepare.reload(); await connectorSnapshots.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const createGitHubConnection = async () => {
    const envName = githubEnvVar.trim()
    const repository = githubRepository.trim()
    const capabilities = [
      ...(githubReadEnabled ? ['project.read'] : []),
      ...(githubWriteEnabled ? ['issue.create'] : []),
    ]
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(envName)) {
      setSessionError('GitHub credential env 只允许环境变量名，例如 CHENGZHU_GITHUB_TOKEN。')
      return
    }
    if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository)) {
      setSessionError('GitHub repository 必须使用 owner/repo。')
      return
    }
    if (!capabilities.length) {
      setSessionError('GitHub connection 至少选择 project.read 或 issue.create。')
      return
    }
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const created = await conversationApi.createIntegrationConnection({
        provider_id: 'GITHUB',
        display_name: `GitHub · ${repository}`,
        granted_capabilities: capabilities,
        credential_ref: `provider:github:env:${envName}`,
      })
      setConnectorTargets((current) => ({ ...current, [created.id]: repository }))
      await integrationConnections.reload()
      setLifecycleMessage('GitHub connection 元数据已创建。下一步点击“验证连接”；token 本身没有进入 product.db 或前端。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const createGoogleCalendarConnection = async () => {
    const envName = googleCalendarEnvVar.trim()
    const calendarId = googleCalendarId.trim() || 'primary'
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(envName)) {
      setSessionError('Google Calendar credential env 只允许环境变量名，例如 CHENGZHU_GOOGLE_CALENDAR_ACCESS_TOKEN。')
      return
    }
    if (calendarId.length > 500 || /[\r\n\0]/.test(calendarId)) {
      setSessionError('Google Calendar calendar id 非法。可使用 primary 或显式 calendar id。')
      return
    }
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const created = await conversationApi.createIntegrationConnection({
        provider_id: 'GOOGLE_CALENDAR',
        display_name: `Google Calendar · ${calendarId}`,
        granted_capabilities: ['calendar.read'],
        credential_ref: `provider:google-calendar:env:${envName}`,
        account_hint: calendarId,
      })
      setConnectorTargets((current) => ({ ...current, [created.id]: calendarId }))
      await integrationConnections.reload()
      setLifecycleMessage('Google Calendar connection 元数据已创建。下一步点击“验证连接”；这里只记录 opaque env reference，不保存 access token。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const createGoogleDriveConnection = async () => {
    const envName = googleDriveEnvVar.trim()
    const folderId = googleDriveFolderId.trim() || 'root'
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(envName)) {
      setSessionError('Google Drive credential env 只允许环境变量名，例如 CHENGZHU_GOOGLE_DRIVE_ACCESS_TOKEN。')
      return
    }
    if (!/^(?:root|[A-Za-z0-9_-]{1,256})$/.test(folderId)) {
      setSessionError('Google Drive folder id 非法。可使用 root 或明确的 folder id。')
      return
    }
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const created = await conversationApi.createIntegrationConnection({
        provider_id: 'GOOGLE_DRIVE',
        display_name: `Google Drive · ${folderId}`,
        granted_capabilities: ['docs.read'],
        credential_ref: `provider:google-drive:env:${envName}`,
        account_hint: folderId,
      })
      setConnectorTargets((current) => ({ ...current, [created.id]: folderId }))
      await integrationConnections.reload()
      setLifecycleMessage('Google Drive connection 元数据已创建。下一步点击“验证连接”；这里只记录 opaque env reference，不保存 access token。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const createGoogleMailConnection = async () => {
    const envName = googleMailEnvVar.trim()
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(envName)) {
      setSessionError('Gmail credential env 只允许环境变量名，例如 CHENGZHU_GOOGLE_MAIL_ACCESS_TOKEN。')
      return
    }
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      await conversationApi.createIntegrationConnection({
        provider_id: 'GOOGLE_MAIL',
        display_name: 'Gmail · send-only',
        granted_capabilities: ['email.send'],
        credential_ref: `provider:google-mail:env:${envName}`,
      })
      await integrationConnections.reload()
      setLifecycleMessage('Gmail send-only connection 元数据已创建。Verify 只确认 Google identity；真正 email.send 能力由第二次显式 Execute 的 Gmail provider 响应证明。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const createMicrosoftTodoConnection = async () => {
    const envName = microsoftTodoEnvVar.trim()
    if (!/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(envName)) {
      setSessionError('Microsoft To Do credential env 只允许环境变量名，例如 CHENGZHU_MICROSOFT_GRAPH_ACCESS_TOKEN。')
      return
    }
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      await conversationApi.createIntegrationConnection({
        provider_id: 'MICROSOFT_GRAPH',
        display_name: 'Microsoft To Do · task-create',
        granted_capabilities: ['task.create'],
        credential_ref: `provider:microsoft-graph:env:${envName}`,
      })
      await integrationConnections.reload()
      setLifecycleMessage('Microsoft To Do connection 元数据已创建。Verify 只证明 Tasks.ReadWrite 可读取 To Do lists；真正 task.create 只有在 APPROVED Task Draft 的第二次显式 Execute 返回 provider ok=true 后才成立。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const syncConnector = async (connectionId: string) => {
    const connection = (integrationConnections.data?.items ?? []).find((item) => item.id === connectionId)
    const repository = (connectorTargets[connectionId] || githubRepository).trim()
    const calendarId = (connectorTargets[connectionId] || connection?.account_hint || googleCalendarId || 'primary').trim()
    const driveFolderId = (connectorTargets[connectionId] || connection?.account_hint || googleDriveFolderId || 'root').trim()
    if (connection?.provider_id === 'GITHUB' && !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository)) {
      setSessionError('GitHub Sync 需要明确填写 owner/repo；不会从其他 Space 或历史连接猜测目标。')
      return
    }
    if (connection?.provider_id === 'GOOGLE_CALENDAR' && (!calendarId || calendarId.length > 500 || /[\r\n\0]/.test(calendarId))) {
      setSessionError('Google Calendar Sync 需要 primary 或明确 calendar id。')
      return
    }
    if (connection?.provider_id === 'GOOGLE_DRIVE' && !/^(?:root|[A-Za-z0-9_-]{1,256})$/.test(driveFolderId)) {
      setSessionError('Google Drive Sync 需要 root 或明确 folder id。')
      return
    }
    setIntegrationBusy(true); setSessionError(''); setLifecycleMessage('')
    try {
      const result = await conversationApi.syncIntegrationConnection(connectionId, {
        space_id: spaceId,
        capabilities: connection?.provider_id === 'GITHUB'
          ? ['project.read']
          : connection?.provider_id === 'GOOGLE_CALENDAR' ? ['calendar.read']
            : connection?.provider_id === 'GOOGLE_DRIVE' ? ['docs.read'] : undefined,
        query: connection?.provider_id === 'GITHUB'
          ? { repository }
          : connection?.provider_id === 'GOOGLE_CALENDAR' ? { calendar_id: calendarId }
            : connection?.provider_id === 'GOOGLE_DRIVE' ? { folder_id: driveFolderId } : undefined,
        limit: ['GOOGLE_CALENDAR', 'GOOGLE_DRIVE'].includes(connection?.provider_id ?? '') ? 500 : undefined,
      })
      setLifecycleMessage(`Connector sync 完成：新增/复用 ${result.snapshots.length} 个 immutable snapshot；仍需逐条勾选才会进入 Session Pack。`)
      await connectorSnapshots.reload(); await integrationConnections.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const verifyConnector = async (connectionId: string) => {
    setIntegrationBusy(true); setSessionError('')
    try {
      await conversationApi.verifyIntegrationConnection(connectionId)
      await integrationConnections.reload()
      const connection = (integrationConnections.data?.items ?? []).find((item) => item.id === connectionId)
      setLifecycleMessage(connection?.provider_id === 'GOOGLE_CALENDAR'
        ? 'Google Calendar read probe 已通过，连接状态为 CONNECTED。实际 calendar target 的完整读取仍由显式 Sync provider 响应证明。'
        : connection?.provider_id === 'GOOGLE_DRIVE'
          ? 'Google Drive account read probe 已通过，连接状态为 CONNECTED。具体 folder 是否可读仍由显式 Sync 的 folder probe + 完整分页证明。'
          : connection?.provider_id === 'GOOGLE_MAIL'
            ? 'Google OIDC identity 已验证。当前连接不具备 mailbox read；email.send 只有在 reviewed draft 的第二次显式 Execute 获得 Gmail ok=true 后才算真实证明。'
            : connection?.provider_id === 'MICROSOFT_GRAPH'
              ? 'Microsoft To Do list probe 已通过，连接状态为 CONNECTED。这里只证明 Tasks.ReadWrite 对 To Do lists 可用；真正 task.create 仍由 APPROVED Task Draft 的第二次显式 Execute provider 响应证明。'
              : 'Connector 身份认证已通过，连接状态为 CONNECTED。目标 owner/repo 的实际 read/write 能力仍分别由 Sync / 第二次显式 Execute 的 provider 响应证明。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const disconnectConnector = async (connectionId: string) => {
    setIntegrationBusy(true); setSessionError('')
    try {
      await conversationApi.disconnectIntegrationConnection(connectionId)
      await integrationConnections.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const revokeConnector = async (connectionId: string) => {
    if (!window.confirm('撤销这个 connector connection？会清除本地 opaque credential reference；已经冻结进 Session Pack 的 snapshot provenance 不会被改写。')) return
    setIntegrationBusy(true); setSessionError('')
    try {
      await conversationApi.revokeIntegrationConnection(connectionId)
      await integrationConnections.reload()
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const exportSpace = async () => {
    setSessionBusy(true); setSessionError('')
    try {
      const payload = await conversationApi.exportSpace(spaceId)
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `chengzhu-conversation-${spaceId}.json`
      a.click()
      URL.revokeObjectURL(url)
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const exportEvaluation = async () => {
    setSessionBusy(true); setSessionError('')
    try {
      const payload = await conversationApi.evaluationExport(spaceId)
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `chengzhu-conversation-evaluation-${spaceId}.json`
      a.click()
      URL.revokeObjectURL(url)
      setLifecycleMessage('已导出本地 dogfood / 人工标签；这不是 precision 或 PMF 报告。')
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const deleteSpace = async () => {
    if (!window.confirm('删除这个对话空间？其中的 Session、Guidance 与派生事项会一起删除；Interview 数据不会受影响。')) return
    setSessionBusy(true); setSessionError('')
    try { await conversationApi.deleteSpace(spaceId); navigate(paths.conversationSpaces()) }
    catch (e) { setSessionError(e instanceof Error ? e.message : String(e)); setSessionBusy(false) }
  }

  const makeFollowupDraft = async (targetSessionId: string) => {
    setSessionBusy(true); setSessionError('')
    try { setDraft(await conversationApi.followupDraft(targetSessionId)) }
    catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const reviewDraft = async (action: 'APPROVE' | 'DISMISS') => {
    if (!draft) return
    setSessionBusy(true); setSessionError('')
    try { setDraft(await conversationApi.reviewDraftAction(draft.id, action)) }
    catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  const requestExecution = async () => {
    if (!draft || draft.status !== 'APPROVED' || !executionConnectionId) return
    const target = executionNeedsTodoList
      ? (executionTarget.trim() || 'default')
      : (executionTarget.trim() || draft.target || '')
    if (executionNeedsRepository && !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(target)) {
      setSessionError('GitHub Issue 写回必须明确指定 owner/repo target。')
      return
    }
    if (executionNeedsEmail && !/^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$/.test(target)) {
      setSessionError('Gmail 外发必须明确填写一个收件邮箱；不接受多个收件人或显示名。')
      return
    }
    if (executionNeedsTodoList && !/^(?:default|[^\r\n\0\/?#]{1,500})$/.test(target || 'default')) {
      setSessionError('Microsoft To Do target 必须是 default 或明确的 task-list id。')
      return
    }
    setIntegrationBusy(true); setSessionError('')
    try {
      setExecution(await conversationApi.requestExternalExecution(draft.id, executionConnectionId, target))
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const executeExternal = async () => {
    if (!execution || !executionCanExecute) return
    setIntegrationBusy(true); setSessionError('')
    try { setExecution(await conversationApi.executeExternalRequest(execution.id)) }
    catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const reconcileExternal = async (outcome: 'CONFIRMED_SUCCEEDED' | 'CONFIRMED_NOT_APPLIED') => {
    if (!execution || execution.status !== 'UNKNOWN_OUTCOME') return
    const note = window.prompt(
      outcome === 'CONFIRMED_SUCCEEDED'
        ? '请记录你在 provider 侧核对到的成功证据/说明。不会自动读取 provider。'
        : '请记录你在 provider 侧核对“没有发生外部副作用”的证据/说明。只有这种结果才允许安全重试。',
      '',
    )?.trim()
    if (!note) return
    const providerReference = outcome === 'CONFIRMED_SUCCEEDED'
      ? (window.prompt('可选：provider message/task/issue/reference id', '') ?? '').trim()
      : ''
    setIntegrationBusy(true); setSessionError('')
    try {
      setExecution(await conversationApi.reconcileExternalRequest(execution.id, outcome, note, providerReference))
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setIntegrationBusy(false) }
  }

  const start = async () => {
    if (!sessionId) return
    setSessionBusy(true); setSessionError('')
    try {
      await conversationApi.start(sessionId)
      navigate(paths.conversationLive(sessionId))
    } catch (e) { setSessionError(e instanceof Error ? e.message : String(e)) }
    finally { setSessionBusy(false) }
  }

  return (
    <Page wide testId="conversation-space">
      <button type="button" onClick={() => navigate(paths.conversationSpaces())} className="mb-3 inline-flex items-center gap-1 text-xs text-text-muted hover:text-text-primary"><ArrowLeft className="h-3.5 w-3.5" /> 对话空间</button>
      <PageHeader eyebrow={space.profile} title={space.title} subtitle={space.description || space.default_goal || '持续保留 Decision、Commitment 与 Open Question。'}
        actions={<>
          <SecondaryButton onClick={exportSpace} disabled={sessionBusy} icon={<Download className="h-3.5 w-3.5" />}>分类导出</SecondaryButton>
          <SecondaryButton data-testid="conversation-evaluation-export" onClick={exportEvaluation} disabled={sessionBusy} icon={<Download className="h-3.5 w-3.5" />}>评测标签导出</SecondaryButton>
          <SecondaryButton onClick={() => setArchived(space.status !== 'ARCHIVED')} disabled={sessionBusy}
            icon={space.status === 'ARCHIVED' ? <RotateCcw className="h-3.5 w-3.5" /> : <Archive className="h-3.5 w-3.5" />}>
            {space.status === 'ARCHIVED' ? '恢复' : '归档'}
          </SecondaryButton>
          <SecondaryButton onClick={deleteSpace} disabled={sessionBusy} icon={<Trash2 className="h-3.5 w-3.5" />}>删除 Space</SecondaryButton>
          {space.status !== 'ARCHIVED' ? <PrimaryButton onClick={() => navigate(paths.conversationSpace(spaceId, 'prepare'))} icon={<Play className="h-3.5 w-3.5" />}>准备 / 开始</PrimaryButton> : null}
        </>} />
      <Tabs tabs={tabs} value={tab} label="对话空间" onChange={(v) => navigate(paths.conversationSpace(spaceId, v))} />
      {lifecycleMessage ? <p role="status" className="mt-3 rounded-xl bg-bg-secondary/50 px-3 py-2 text-xs text-text-secondary">{lifecycleMessage}</p> : null}

      {tab === 'overview' ? (
        <div className="pt-3">
          <Section title="Next Focus">
            {prepare.data?.open_questions[0] ? <p className="text-sm text-text-primary">{prepare.data.open_questions[0].title}</p> :
              prepare.data?.open_commitments[0] ? <p className="text-sm text-text-primary">{prepare.data.open_commitments[0].title}</p> :
              <p className="text-xs text-text-muted">{space.default_goal || '当前没有开放事项。'}</p>}
          </Section>
          <div className="grid gap-4 md:grid-cols-2">
            <Section title="Open Commitments">{prepare.loading ? <Loading /> : prepare.data?.open_commitments.length ? <div className="space-y-2">{prepare.data.open_commitments.map((x) => <ItemRow key={x.id} item={x} onChanged={() => { void detail.reload(); void prepare.reload() }} />)}</div> : <p className="text-xs text-text-muted">暂无。</p>}</Section>
            <Section title="Open Questions">{prepare.loading ? <Loading /> : prepare.data?.open_questions.length ? <div className="space-y-2">{prepare.data.open_questions.map((x) => <ItemRow key={x.id} item={x} onChanged={() => { void detail.reload(); void prepare.reload() }} />)}</div> : <p className="text-xs text-text-muted">暂无。</p>}</Section>
          </div>
          <Section title="参与者（只记录明确信息）">
            {space.participants.length ? <div className="flex flex-wrap gap-2">{space.participants.map((p) => <span key={p.id} className="rounded-full border border-bg-tertiary px-2.5 py-1 text-xs text-text-secondary">{p.display_name || '未命名'}{p.role ? ` · ${p.role}` : ''}</span>)}</div> : <p className="text-xs text-text-muted">还没有明确参与者；系统不会凭声音自动建立长期身份。</p>}
            <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_1fr_auto]"><input className={inputCls} value={participantName} onChange={(e) => setParticipantName(e.target.value)} placeholder="姓名 / 昵称（可选）" /><input className={inputCls} value={participantRole} onChange={(e) => setParticipantRole(e.target.value)} placeholder="明确角色，例如 Backend" /><SecondaryButton onClick={addParticipant} disabled={sessionBusy || (!participantName.trim() && !participantRole.trim())} icon={<Plus className="h-3.5 w-3.5" />}>添加</SecondaryButton></div>
          </Section>
          <Section title="Conversation Goals">
            {space.goals.length ? <div className="space-y-1">{space.goals.map((g) => <div key={g.id} className="text-xs text-text-primary">• {g.title}</div>)}</div> : <p className="text-xs text-text-muted">可把本次需要形成 Decision / 明确 owner 等目标写在这里。</p>}
            <div className="mt-3 flex gap-2"><input className={inputCls} value={goalTitle} onChange={(e) => setGoalTitle(e.target.value)} placeholder="新增一个可验证的对话目标" /><SecondaryButton onClick={addGoal} disabled={sessionBusy || !goalTitle.trim()} icon={<Plus className="h-3.5 w-3.5" />}>添加</SecondaryButton></div>
          </Section>
          <Section title="数据保留与删除">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="info">{String(space.retention_policy?.preset ?? 'STANDARD')}</StatusBadge>
              <SecondaryButton disabled={sessionBusy} onClick={() => setRetentionPreset('MINIMUM')}>Minimum</SecondaryButton>
              <SecondaryButton disabled={sessionBusy} onClick={() => setRetentionPreset('STANDARD')}>Standard</SecondaryButton>
            </div>
            {retention.loading ? <div className="mt-2"><Loading /></div> : retention.data ? <div className="mt-3 rounded-xl bg-bg-secondary/40 p-3">
              <p className="text-xs text-text-primary">当前策略若现在执行：transcript {retention.data.would_delete.transcript_segments} · guidance {retention.data.would_delete.guidance_events} · draft {retention.data.would_delete.draft_actions}</p>
              <p className="mt-1 text-[11px] text-text-muted">已确认事项、Session Pack 与 provenance tombstone 始终保留；原始音频当前默认不长期保存。</p>
              <div className="mt-3"><SecondaryButton disabled={sessionBusy || !retention.data.destructive} onClick={applyRetention}>预览后执行本地清理</SecondaryButton></div>
            </div> : null}
          </Section>
        </div>
      ) : null}

      {tab === 'prepare' ? (
        <div className="pt-3">
          {prepare.error ? <ErrorState message={prepare.error} onRetry={prepare.reload} /> : null}
          <Section title="Brief">
            <div className="grid gap-3 md:grid-cols-3">
              <div className="rounded-xl bg-bg-secondary/40 p-3"><div className="text-[11px] text-text-muted">本次长期目标</div><div className="mt-1 text-sm text-text-primary">{space.default_goal || '未设置'}</div></div>
              <div className="rounded-xl bg-bg-secondary/40 p-3"><div className="text-[11px] text-text-muted">未完成承诺</div><div className="mt-1 text-sm text-text-primary">{prepare.data?.open_commitments.length ?? 0}</div></div>
              <div className="rounded-xl bg-bg-secondary/40 p-3"><div className="text-[11px] text-text-muted">开放问题</div><div className="mt-1 text-sm text-text-primary">{prepare.data?.open_questions.length ?? 0}</div></div>
            </div>
          </Section>
          <Section title="本场带入来源">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <div className="mb-2 text-xs font-semibold text-text-secondary">项目资料 / 知识库</div>
                {materials.loading ? <Loading /> : materials.data?.items.length ? <div className="space-y-1.5">{materials.data.items.map((m) => {
                  const ready = m.lifecycle.state === 'READY' || m.lifecycle.state === 'REPLACING'
                  const checked = (space.selected_source_ids ?? []).includes(m.id)
                  return <label key={m.id} className={`flex items-start gap-2 rounded-xl px-2 py-1.5 text-xs ${ready ? 'hover:bg-bg-hover/40' : 'opacity-50'}`}><input type="checkbox" checked={checked} disabled={!ready || sourceSaving} onChange={() => void toggleSource(m.id)} className="mt-0.5" /><span><span className="text-text-primary">{m.title}</span><span className="ml-1 text-text-muted">{m.kind} · {m.usage} · {m.lifecycle.state}</span></span></label>
                })}</div> : <p className="text-xs text-text-muted">资料库里还没有 Ready 资料。可以先不带资料开始。</p>}
              </div>
              <div>
                <div className="mb-2 text-xs font-semibold text-text-secondary">Quick Notes</div>
                {quickNotes.loading ? <Loading /> : quickNotes.data?.items.length ? <div className="space-y-1.5">{quickNotes.data.items.map((n) => <label key={n.id} className="flex items-start gap-2 rounded-xl px-2 py-1.5 text-xs hover:bg-bg-hover/40"><input type="checkbox" checked={(space.selected_quick_note_ids ?? []).includes(n.id)} disabled={sourceSaving} onChange={() => void toggleQuickNote(n.id)} className="mt-0.5" /><span><span className="text-text-primary">{n.title || n.content.slice(0, 50)}</span><span className="ml-1 text-text-muted">用户速记 · 非证据</span></span></label>)}</div> : <p className="text-xs text-text-muted">没有 Quick Notes。</p>}
              </div>
            </div>
            <div className="mt-4 rounded-xl border border-bg-tertiary/70 bg-bg-secondary/20 p-3" data-testid="conversation-external-context">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold text-text-secondary">External Context · 真实连接边界</div>
                  <p className="mt-1 text-[11px] text-text-muted">Catalog 只描述支持方向，不代表账户已连接。只有 adapter + verified connection 才能 Sync；Sync 后还要逐条选择 snapshot 才进入本场。</p>
                </div>
                <StatusBadge tone={(integrationConnections.data?.items.some((item) => item.status === 'CONNECTED' && item.adapter_available)) ? 'ok' : 'muted'}>
                  {integrationConnections.data?.items.filter((item) => item.status === 'CONNECTED' && item.adapter_available).length ?? 0} CONNECTED
                </StatusBadge>
              </div>
              {integrationCatalog.loading || integrationConnections.loading || connectorSnapshots.loading ? <div className="mt-3"><Loading /></div> : <>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {(integrationCatalog.data?.items ?? []).map((provider) => <StatusBadge key={provider.provider_id} tone={provider.adapter_available ? 'ok' : 'muted'}>{provider.label} · {provider.adapter_available ? 'adapter ready' : 'not configured'}</StatusBadge>)}
                </div>
                {githubProvider ? <div className="mt-3 rounded-xl border border-bg-tertiary/70 bg-bg-primary/55 p-3" data-testid="github-connector-setup">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">GitHub · first real provider</div>
                      <p className="mt-1 text-[10px] text-text-muted">启动后端前设置 {githubProvider.setup.runtime_opt_in_env || 'CHENGZHU_GITHUB_CONNECTOR_ENABLE=1'} 与一个 fine-grained PAT 环境变量；这里永远不输入 token 本身。</p>
                    </div>
                    <StatusBadge tone={githubProvider.adapter_available ? 'ok' : 'muted'}>{githubProvider.adapter_available ? 'adapter available' : 'restart with opt-in env'}</StatusBadge>
                  </div>
                  <div className="mt-3 grid gap-2 md:grid-cols-2">
                    <input aria-label="GitHub token 环境变量名" className={inputCls} value={githubEnvVar} onChange={(e) => setGithubEnvVar(e.target.value)} placeholder="CHENGZHU_GITHUB_TOKEN" />
                    <input aria-label="GitHub 默认仓库" className={inputCls} value={githubRepository} onChange={(e) => setGithubRepository(e.target.value)} placeholder="owner/repo" />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-text-secondary">
                    <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={githubReadEnabled} onChange={(e) => setGithubReadEnabled(e.target.checked)} /> Issues read → project.read</label>
                    <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={githubWriteEnabled} onChange={(e) => setGithubWriteEnabled(e.target.checked)} /> Issues write → issue.create</label>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <SecondaryButton disabled={integrationBusy || !githubProvider.adapter_available} onClick={createGitHubConnection}>创建 GitHub 连接元数据</SecondaryButton>
                    <span className="text-[10px] text-text-muted">credential ref = provider:github:env:{githubEnvVar || '<ENV_VAR>'}</span>
                  </div>
                </div> : null}
                {googleCalendarProvider ? <div className="mt-3 rounded-xl border border-bg-tertiary/70 bg-bg-primary/55 p-3" data-testid="google-calendar-connector-setup">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Google Calendar · read-only discovery</div>
                      <p className="mt-1 text-[10px] text-text-muted">启动后端前设置 {googleCalendarProvider.setup?.runtime_opt_in_env || 'CHENGZHU_GOOGLE_CALENDAR_CONNECTOR_ENABLE=1'} 和一个只读 Calendar access-token 环境变量。当前只实现 calendar.read，不会创建/修改日历事件。</p>
                    </div>
                    <StatusBadge tone={googleCalendarProvider.adapter_available ? 'ok' : 'muted'}>{googleCalendarProvider.adapter_available ? 'adapter available' : 'restart with opt-in env'}</StatusBadge>
                  </div>
                  <div className="mt-3 grid gap-2 md:grid-cols-2">
                    <input aria-label="Google Calendar token 环境变量名" className={inputCls} value={googleCalendarEnvVar} onChange={(e) => setGoogleCalendarEnvVar(e.target.value)} placeholder="CHENGZHU_GOOGLE_CALENDAR_ACCESS_TOKEN" />
                    <input aria-label="Google Calendar 默认 calendar id" className={inputCls} value={googleCalendarId} onChange={(e) => setGoogleCalendarId(e.target.value)} placeholder="primary 或 calendar id" />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <SecondaryButton disabled={integrationBusy || !googleCalendarProvider.adapter_available} onClick={createGoogleCalendarConnection}>创建 Calendar 连接元数据</SecondaryButton>
                    <span className="text-[10px] text-text-muted">scope · calendar.events.readonly · credential ref = provider:google-calendar:env:{googleCalendarEnvVar || '<ENV_VAR>'}</span>
                  </div>
                  <p className="mt-2 text-[10px] text-text-muted">Verify 只做一页 read probe；真正 full/incremental sync 只有你点击 Sync 时发生。sync token 失效时会显式 full resync，不会把截断结果当完整状态。</p>
                </div> : null}
                {googleDriveProvider ? <div className="mt-3 rounded-xl border border-bg-tertiary/70 bg-bg-primary/55 p-3" data-testid="google-drive-connector-setup">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Google Drive / Docs · read-only context</div>
                      <p className="mt-1 text-[10px] text-text-muted">启动后端前设置 {googleDriveProvider.setup?.runtime_opt_in_env || 'CHENGZHU_GOOGLE_DRIVE_CONNECTOR_ENABLE=1'} 和只读 Drive access-token 环境变量。每次 Sync 都只刷新你明确指定的 folder，不做 account-wide background mirror。</p>
                    </div>
                    <StatusBadge tone={googleDriveProvider.adapter_available ? 'ok' : 'muted'}>{googleDriveProvider.adapter_available ? 'adapter available' : 'restart with opt-in env'}</StatusBadge>
                  </div>
                  <div className="mt-3 grid gap-2 md:grid-cols-2">
                    <input aria-label="Google Drive token 环境变量名" className={inputCls} value={googleDriveEnvVar} onChange={(e) => setGoogleDriveEnvVar(e.target.value)} placeholder="CHENGZHU_GOOGLE_DRIVE_ACCESS_TOKEN" />
                    <input aria-label="Google Drive 默认 folder id" className={inputCls} value={googleDriveFolderId} onChange={(e) => setGoogleDriveFolderId(e.target.value)} placeholder="root 或 folder id" />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <SecondaryButton disabled={integrationBusy || !googleDriveProvider.adapter_available} onClick={createGoogleDriveConnection}>创建 Drive 连接元数据</SecondaryButton>
                    <span className="text-[10px] text-text-muted">scope · drive.readonly · credential ref = provider:google-drive:env:{googleDriveEnvVar || '<ENV_VAR>'}</span>
                  </div>
                  <p className="mt-2 text-[10px] text-text-muted">Docs / Slides 导出纯文本；Sheets 仅第一 sheet CSV 并明确标 partial；PDF/二进制只保存 metadata，不会假装已读取正文。Sync 完成后仍需逐条选入 Space。</p>
                </div> : null}
                {googleMailProvider ? <div className="mt-3 rounded-xl border border-bg-tertiary/70 bg-bg-primary/55 p-3" data-testid="google-mail-connector-setup">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Gmail · reviewed send-only</div>
                      <p className="mt-1 text-[10px] text-text-muted">启动后端前设置 {googleMailProvider.setup?.runtime_opt_in_env || 'CHENGZHU_GOOGLE_MAIL_CONNECTOR_ENABLE=1'} 和 Gmail access-token 环境变量。只实现 email.send，不读 inbox、不创建 mail snapshot、不做后台同步。</p>
                    </div>
                    <StatusBadge tone={googleMailProvider.adapter_available ? 'ok' : 'muted'}>{googleMailProvider.adapter_available ? 'adapter available' : 'restart with opt-in env'}</StatusBadge>
                  </div>
                  <div className="mt-3">
                    <input aria-label="Gmail token 环境变量名" className={inputCls} value={googleMailEnvVar} onChange={(e) => setGoogleMailEnvVar(e.target.value)} placeholder="CHENGZHU_GOOGLE_MAIL_ACCESS_TOKEN" />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <SecondaryButton disabled={integrationBusy || !googleMailProvider.adapter_available} onClick={createGoogleMailConnection}>创建 Gmail send-only 连接元数据</SecondaryButton>
                    <span className="text-[10px] text-text-muted">scopes · openid · email · gmail.send · credential ref = provider:google-mail:env:{googleMailEnvVar || '<ENV_VAR>'}</span>
                  </div>
                  <p className="mt-2 text-[10px] text-text-muted">Verify 仅通过 Google UserInfo 确认账号 identity，不读取邮箱；真正 email.send 能力只有在 APPROVED Follow-up Draft 的第二次显式 Execute 返回 Gmail ok=true 后才成立。</p>
                  <p className="mt-1 text-[10px] text-status-inferred">Public release gate · gmail.send 属于 Google Sensitive scope。当前 adapter 工程可用 ≠ 公共 OAuth 已获验证；面向公众稳定发布前仍需完成 Google OAuth consent / app verification。不会为了绕过验证扩大到 mailbox read。</p>
                </div> : null}
                {microsoftTodoProvider ? <div className="mt-3 rounded-xl border border-bg-tertiary/70 bg-bg-primary/55 p-3" data-testid="microsoft-todo-connector-setup">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-semibold text-text-primary">Microsoft To Do · reviewed task-create</div>
                      <p className="mt-1 text-[10px] text-text-muted">启动后端前设置 {microsoftTodoProvider.setup?.runtime_opt_in_env || 'CHENGZHU_MICROSOFT_TODO_CONNECTOR_ENABLE=1'} 和 Microsoft Graph delegated access-token 环境变量。只实现 task.create，不读 Outlook Mail / Calendar / OneDrive，也不做后台 Task sync。</p>
                    </div>
                    <StatusBadge tone={microsoftTodoProvider.adapter_available ? 'ok' : 'muted'}>{microsoftTodoProvider.adapter_available ? 'adapter available' : 'restart with opt-in env'}</StatusBadge>
                  </div>
                  <div className="mt-3">
                    <input aria-label="Microsoft To Do token 环境变量名" className={inputCls} value={microsoftTodoEnvVar} onChange={(e) => setMicrosoftTodoEnvVar(e.target.value)} placeholder="CHENGZHU_MICROSOFT_GRAPH_ACCESS_TOKEN" />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <SecondaryButton disabled={integrationBusy || !microsoftTodoProvider.adapter_available} onClick={createMicrosoftTodoConnection}>创建 Microsoft To Do 连接元数据</SecondaryButton>
                    <span className="text-[10px] text-text-muted">delegated permission · Tasks.ReadWrite · credential ref = provider:microsoft-graph:env:{microsoftTodoEnvVar || '<ENV_VAR>'}</span>
                  </div>
                  <p className="mt-2 text-[10px] text-text-muted">Verify 用同一 Tasks.ReadWrite 做 To Do list probe；真正 task.create 只有在 APPROVED Task Draft 选择 exact account + default/明确 list id，并再次显式 Execute 后由 Graph 201 响应证明。</p>
                  <p className="mt-1 text-[10px] text-status-inferred">Provider 没有 Chengzhu 可依赖的幂等 key；timeout / 429 / 5xx 会进入 UNKNOWN_OUTCOME，禁止自动重试，必须先到 Microsoft To Do 核对。</p>
                </div> : null}
                <div className="mt-3 space-y-2">
                  {(integrationConnections.data?.items ?? []).length ? integrationConnections.data!.items.map((connection) => (
                    <div key={connection.id} className="rounded-lg border border-bg-tertiary/70 bg-bg-primary/55 px-3 py-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div><span className="text-xs font-medium text-text-primary">{connection.display_name}</span><span className="ml-2 text-[10px] text-text-muted">{connection.provider_id} · {connection.account_hint || 'account hidden'}</span></div>
                        <StatusBadge tone={connection.status === 'CONNECTED' && connection.adapter_available ? 'ok' : connection.status === 'ERROR' ? 'warn' : 'muted'}>{connection.status}</StatusBadge>
                      </div>
                      <div className="mt-1 text-[10px] text-text-muted">{connection.granted_capabilities.join(' · ') || 'no grants'} · credential {connection.credential_ref_present ? 'opaque ref present' : 'not configured'}</div>
                      {connection.provider_id === 'GITHUB' ? <div className="mt-2">
                        <input aria-label={`GitHub Sync 仓库 ${connection.display_name}`} className={inputCls} value={connectorTargets[connection.id] ?? githubRepository} onChange={(e) => setConnectorTargets((current) => ({ ...current, [connection.id]: e.target.value }))} placeholder="owner/repo · 每次 Sync 都显式指定" />
                      </div> : null}
                      {connection.provider_id === 'GOOGLE_CALENDAR' ? <div className="mt-2">
                        <input aria-label={`Google Calendar Sync calendar id ${connection.display_name}`} className={inputCls} value={connectorTargets[connection.id] ?? connection.account_hint ?? googleCalendarId} onChange={(e) => setConnectorTargets((current) => ({ ...current, [connection.id]: e.target.value }))} placeholder="primary 或显式 calendar id" />
                      </div> : null}
                      {connection.provider_id === 'GOOGLE_DRIVE' ? <div className="mt-2">
                        <input aria-label={`Google Drive Sync folder id ${connection.display_name}`} className={inputCls} value={connectorTargets[connection.id] ?? connection.account_hint ?? googleDriveFolderId} onChange={(e) => setConnectorTargets((current) => ({ ...current, [connection.id]: e.target.value }))} placeholder="root 或显式 folder id" />
                      </div> : null}
                      <div className="mt-2 flex flex-wrap gap-2">
                        {connection.status !== 'CONNECTED' ? <SecondaryButton disabled={integrationBusy || !connection.adapter_available || !connection.credential_ref_present} onClick={() => verifyConnector(connection.id)}>验证连接</SecondaryButton> : null}
                        {connection.status === 'CONNECTED' && connection.granted_capabilities.some((capability) => ['project.read', 'calendar.read', 'docs.read'].includes(capability)) ? <SecondaryButton disabled={integrationBusy || !connection.adapter_available || (connection.provider_id === 'GITHUB' && !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test((connectorTargets[connection.id] ?? githubRepository).trim())) || (connection.provider_id === 'GOOGLE_CALENDAR' && !(connectorTargets[connection.id] ?? connection.account_hint ?? googleCalendarId).trim()) || (connection.provider_id === 'GOOGLE_DRIVE' && !/^(?:root|[A-Za-z0-9_-]{1,256})$/.test((connectorTargets[connection.id] ?? connection.account_hint ?? googleDriveFolderId).trim()))} onClick={() => syncConnector(connection.id)}>Sync read-only snapshot</SecondaryButton> : null}
                        {connection.status === 'CONNECTED' ? <SecondaryButton disabled={integrationBusy} onClick={() => disconnectConnector(connection.id)}>断开</SecondaryButton> : null}
                        {connection.status !== 'REVOKED' ? <SecondaryButton disabled={integrationBusy} onClick={() => revokeConnector(connection.id)}>撤销</SecondaryButton> : null}
                      </div>
                      {connection.last_error ? <div className="mt-2 text-[10px] text-status-risk">{connection.last_error}</div> : null}
                    </div>
                  )) : <p className="text-[11px] text-text-muted">当前没有 connector account。仓库不会因为 catalog 里有 Google / Microsoft / GitHub / MCP 就假装已连接；账户授权由真实 provider/plugin 流程创建。</p>}
                </div>
                <div className="mt-3">
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-text-muted">Immutable snapshots · 显式选入 Space</div>
                  {(connectorSnapshots.data?.items ?? []).length ? <div className="space-y-1.5">{connectorSnapshots.data!.items.map((snapshot) => {
                    const checked = (space.selected_connector_snapshot_ids ?? []).includes(snapshot.id)
                    const calendarMeta = snapshot.metadata ?? {}
                    const calendarFuture = snapshot.external_kind === 'CALENDAR_EVENT'
                      && typeof snapshot.occurred_at === 'number'
                      && snapshot.occurred_at > Date.now() / 1000
                      && !Boolean(calendarMeta.cancelled)
                      && snapshot.is_latest_revision !== false
                    const imported = space.sessions.some((session) => session.source_calendar_event?.snapshot_id === snapshot.id)
                    return <div key={snapshot.id} className="flex items-start justify-between gap-3 rounded-lg px-2 py-1.5 text-xs hover:bg-bg-hover/40">
                      <label className="flex min-w-0 flex-1 items-start gap-2">
                        <input type="checkbox" checked={checked} disabled={sourceSaving} onChange={() => void toggleConnectorSnapshot(snapshot.id)} className="mt-0.5" />
                        <span className="min-w-0"><span className="text-text-primary">{snapshot.title || snapshot.external_id}</span><span className="ml-1 text-text-muted">{snapshot.external_kind} · {snapshot.capability} · hash {snapshot.content_hash.slice(0, 8)}</span>{snapshot.external_kind === 'DOCUMENT' && snapshot.metadata?.content_available === false ? <span className="ml-1 text-status-inferred">· metadata only</span> : null}{snapshot.external_kind === 'DOCUMENT' && snapshot.metadata?.partial_content === true ? <span className="ml-1 text-status-inferred">· partial content</span> : null}{typeof snapshot.occurred_at === 'number' ? <span className="ml-1 text-text-muted">· {new Date(snapshot.occurred_at * 1000).toLocaleString()}</span> : null}{snapshot.excerpt ? <span className="mt-0.5 block line-clamp-2 text-[10px] text-text-muted">{snapshot.excerpt}</span> : null}</span>
                      </label>
                      {snapshot.external_kind === 'CALENDAR_EVENT' ? imported
                        ? <StatusBadge tone="ok">已导入</StatusBadge>
                        : calendarFuture
                          ? <SecondaryButton disabled={integrationBusy} onClick={() => scheduleCalendarSnapshot(snapshot.id)}>作为下一场</SecondaryButton>
                          : <StatusBadge tone="muted">{Boolean(calendarMeta.cancelled) ? '已取消' : snapshot.is_latest_revision === false ? '历史 revision' : '非未来事件'}</StatusBadge>
                        : null}
                    </div>
                  })}</div> : <p className="text-[11px] text-text-muted">还没有外部 snapshot。真实连接 Sync 后才会出现；本场仍可完全离线使用。</p>}
                </div>
              </>}
            </div>
            <p className="mt-3 text-[11px] text-text-muted">Session 开始时会冻结 Ready 版本、所选 Quick Notes 与显式选择的 external snapshots；后续资料替换或再次 Sync 都不会静默改写这场的 Pack。</p>
          </Section>
          <Section title="Preflight">
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="记录方式"><select className={inputCls} value={capture} onChange={(e) => setCapture(e.target.value as CaptureMode)}><option value="NOTES_ONLY">仅结构化笔记</option><option value="TRANSCRIPT">转写</option><option value="NO_CAPTURE">不记录</option></select></Field>
              <Field label="处理方式"><select className={inputCls} value={processing} onChange={(e) => setProcessing(e.target.value as ProcessingMode)}><option value="LOCAL">Local</option><option value="CLOUD">Cloud</option><option value="OFF">Off</option></select></Field>
              <Field label="帮助方式"><select className={inputCls} value={mode} onChange={(e) => setMode(e.target.value as AssistanceMode)}><option value="QUIET">Quiet</option><option value="BALANCED">Balanced</option><option value="ACTIVE">Active</option><option value="PRESENTATION">Presentation</option><option value="ONE_ON_ONE">1:1</option></select></Field>
              <Field label="屏幕上下文"><select className={inputCls} value={screenContext} onChange={(e) => setScreenContext(e.target.value as typeof screenContext)}><option value="OFF">Off</option><option value="MANUAL">Manual · 每次由我主动抓取</option><option value="AUTO">Auto（仍未接线，会阻止开始）</option></select></Field>
              <Field label="AI Assistance"><select className={inputCls} value={aiPolicy} onChange={(e) => setAiPolicy(e.target.value as typeof aiPolicy)}><option value="AI_FORBIDDEN">Forbidden · AI 全关闭</option><option value="AI_LIMITED">Limited · 仅用户主动调用</option><option value="AI_ALLOWED">Allowed · 允许自动辅助</option><option value="AI_EXPECTED">Expected · 用户报告本场预期自动辅助</option></select></Field>
              <Field label="Human Assistance"><select className={inputCls} value={humanPolicy} onChange={(e) => setHumanPolicy(e.target.value as typeof humanPolicy)}><option value="HUMAN_FORBIDDEN">Forbidden</option><option value="HUMAN_PRACTICE_ONLY">Practice only</option><option value="HUMAN_ALLOWED">Allowed（runtime 未接线，会阻止开始）</option></select></Field>
              <Field label="屏幕共享保护"><select className={inputCls} value={sharePrivacy} onChange={(e) => setSharePrivacy(e.target.value as typeof sharePrivacy)}><option value="OFF">Off</option><option value="PRIVATE_OVERLAY">Private overlay（Conversation runtime 未接线，会阻止开始）</option></select></Field>
              <Field label="外部写回"><select className={inputCls} value={externalWriteback} onChange={(e) => setExternalWriteback(e.target.value as typeof externalWriteback)}><option value="REVIEW_REQUIRED">只生成草稿，必须确认</option><option value="OFF">完全关闭</option></select></Field>
              <Field label="参与者同意状态（仅用户报告）"><select className={inputCls} value={participantConsent} onChange={(e) => setParticipantConsent(e.target.value as typeof participantConsent)}><option value="NOT_RECORDED">未记录 / 未确认</option><option value="USER_REPORTS_ALLOWED">用户报告当前场景允许</option><option value="USER_REPORTS_CONSENTED">用户报告已取得所需参与者同意</option><option value="NOT_APPLICABLE">不适用</option></select></Field>
              <Field label="透明告知计划（仅用户报告）"><select className={inputCls} value={participantTransparency} onChange={(e) => setParticipantTransparency(e.target.value as typeof participantTransparency)}><option value="NOT_RECORDED">尚未记录</option><option value="USER_WILL_NOTIFY_VERBALLY">我会口头告知</option><option value="USER_WILL_NOTIFY_IN_CHAT">我会在会议聊天中告知</option><option value="USER_REPORTS_ALREADY_NOTIFIED">我报告已完成告知</option><option value="NOT_APPLICABLE">不适用</option></select></Field>
              <div className="rounded-xl border border-bg-tertiary/70 bg-bg-secondary/25 p-3 text-[11px] text-text-muted">Speaker biometric identity、emotion/sentiment profiling、hidden-intent claims 在 v2 中固定为 OFF，不能由会话设置放开。</div>
            </div>
            <label className="mt-4 flex items-start gap-2 text-xs text-text-secondary"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5" /><span>我已确认当前场景允许我使用所选择的记录/转写方式。这个勾选不代表其他参与者已经同意，也不代表成竹已自动通知他们；上方“透明告知计划”只记录我的计划/报告。</span></label>
            <div className="mt-4 flex gap-2"><PrimaryButton data-testid="conversation-create-preflight" disabled={sessionBusy} onClick={makePreflight} icon={<ShieldCheck className="h-3.5 w-3.5" />}>{sessionBusy ? '检查中…' : '生成本场并检查'}</PrimaryButton>{preflight && !preflight.blockers.length ? <PrimaryButton data-testid="conversation-start-session" disabled={sessionBusy} onClick={start}>开始会话</PrimaryButton> : null}</div>
            {sessionError ? <div className="mt-3"><ErrorState message={sessionError} /></div> : null}
            {preflight ? <div className="mt-4 rounded-2xl border border-bg-tertiary p-3">
              <div className="space-y-1">{preflight.items.map((x) => <div key={x.key} className="flex items-center justify-between gap-3 text-xs"><span className="text-text-muted">{x.label}</span><span className={x.ok ? 'text-status-direct' : 'text-status-risk'}>{x.ok ? '✓ ' : '! '}{String(x.value)}</span></div>)}</div>
              <div className="mt-3 rounded-xl bg-bg-secondary/35 p-3 text-[11px] text-text-muted">
                <div className="font-semibold text-text-secondary">Resolved AI Behavior</div>
                <div className="mt-2 grid gap-1 sm:grid-cols-2">
                  <span>Manual Ask · {preflight.resolved_ai_behavior.manual_ask ? 'ON' : 'OFF'}</span>
                  <span>Manual Guidance · {preflight.resolved_ai_behavior.manual_guidance ? 'ON' : 'OFF'}</span>
                  <span>Auto transcript Guidance · {preflight.resolved_ai_behavior.automatic_transcript_guidance ? 'ON' : 'OFF'}</span>
                  <span>Auto candidate extraction · {preflight.resolved_ai_behavior.automatic_candidate_extraction ? 'ON' : 'OFF'}</span>
                </div>
                <p className="mt-2">{preflight.resolved_ai_behavior.expected_by_user_report ? 'Expected 只记录“用户报告本场预期 AI 辅助”；当前 Beta engine 与 Allowed 相同。' : '行为由本场 policy 显式解析，不用标签猜测。'}</p>
              </div>
              <div className="mt-3 rounded-xl bg-bg-secondary/35 p-3 text-[11px] text-text-muted">
                <div className="font-semibold text-text-secondary">Resolved Data Path</div>
                <div className="mt-2 grid gap-1 sm:grid-cols-2">
                  <span>Capture · {preflight.processing_runtime.data_path.capture}</span>
                  <span>STT · {preflight.processing_runtime.data_path.stt} ({preflight.processing_runtime.configured_stt_provider})</span>
                  <span>Inference · {preflight.processing_runtime.data_path.inference}</span>
                  <span>Retention · {preflight.processing_runtime.data_path.retention}</span>
                  <span>Write-back · {preflight.processing_runtime.data_path.writeback}</span>
                  <span>Audio retention · {preflight.processing_runtime.data_path.audio_retention}</span>
                  <span>Screen · {preflight.screen_runtime.mode === 'MANUAL' ? `${preflight.screen_runtime.route} / ${preflight.screen_runtime.model_id || preflight.screen_runtime.model_name || 'vision'}` : preflight.screen_runtime.mode}</span>
                  <span>Raw screen image · {preflight.screen_runtime.raw_image_persisted ? 'PERSISTED' : 'NOT STORED'}</span>
                </div>
                <p className="mt-2">“Local”不会把 capture / STT / inference / retention / write-back / vision 混成一个标签；任何一段与 policy 不一致都会 fail-closed。MANUAL Screen Context 只在你主动抓取时工作，原图不写入 product.db。</p>
              </div>
              {preflight.blockers.map((x) => <div key={x.key} className="mt-2 text-xs text-status-risk">{x.message}</div>)}
              {preflight.warnings.map((x, index) => <div key={`${x.key}:${index}`} className="mt-2 text-xs text-status-inferred">提醒 · {x.message}</div>)}
              <div className="mt-3 rounded-xl bg-bg-secondary/40 p-3">
                <div className="text-xs font-semibold text-text-secondary">Session Pack Preview</div>
                <div className="mt-2 grid gap-1 text-[11px] text-text-muted sm:grid-cols-2">
                  <span>Goals {preflight.pack_preview.goal_ids.length}</span>
                  <span>Ready Sources {preflight.pack_preview.sources.length}/{preflight.pack_preview.selected_source_ids.length}</span>
                  <span>Quick Notes {preflight.pack_preview.quick_notes.length}/{preflight.pack_preview.selected_quick_note_ids.length}</span>
                  <span>Participants {preflight.pack_preview.participants_count}</span>
                  <span>Confirmed items {preflight.pack_preview.confirmed_items_count}</span>
                  <span>Expression {Object.keys(preflight.pack_preview.expression_profile ?? {}).length ? '已冻结' : '默认'}</span>
                  <span>AI {preflight.pack_preview.policy.ai_assistance}</span>
                  <span>STT {preflight.pack_preview.processing_runtime.data_path.stt}</span>
                  <span>Inference {preflight.pack_preview.processing_runtime.data_path.inference}</span>
                  <span>Write-back {preflight.pack_preview.processing_runtime.data_path.writeback}</span>
                  <span>Screen {preflight.pack_preview.screen_runtime.mode === 'MANUAL' ? `${preflight.pack_preview.screen_runtime.route} · ${preflight.pack_preview.screen_runtime.fingerprint.slice(0, 8)}` : preflight.pack_preview.screen_runtime.mode}</span>
                  <span>Raw image {preflight.pack_preview.screen_runtime.raw_image_persisted ? 'stored' : 'not stored'}</span>
                </div>
                {preflight.pack_preview.sources.length ? <div className="mt-3">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-text-muted">Frozen sources</div>
                  <div className="mt-1 space-y-1">{preflight.pack_preview.sources.map((source) => <div key={source.version_id || source.material_id} className="flex flex-wrap items-center gap-1 text-[11px] text-text-secondary"><span>• {source.title}</span><span className="text-text-muted">{source.kind} · {source.usage} · v {source.version_id.slice(0, 8)} · {source.is_personal_evidence ? 'personal evidence' : 'reference'}</span></div>)}</div>
                </div> : null}
                {preflight.pack_preview.quick_notes.length ? <div className="mt-3">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-text-muted">Frozen Quick Notes · 非证据</div>
                  <div className="mt-1 space-y-1">{preflight.pack_preview.quick_notes.map((note) => <div key={note.id} className="text-[11px] text-text-secondary">• {note.title || note.id}</div>)}</div>
                </div> : null}
                {preflight.pack_preview.skipped_sources.length ? <div className="mt-3 text-[11px] text-status-inferred">Skipped Sources · {preflight.pack_preview.skipped_sources.map((x) => x.title || x.id).join(' · ')}</div> : null}
                <p className="mt-2 text-[11px] text-text-muted">点击开始后，这一组上下文、我的表达与 policy 会被冻结进 Session Pack；后续资料或表达偏好变化不会静默改写本场。</p>
              </div>
              <p className="mt-3 text-[11px] text-text-muted">{preflight.privacy_note}</p>
            </div> : null}
          </Section>
        </div>
      ) : null}

      {tab === 'sessions' ? (
        <div className="pt-3">
          {space.sessions.length ? <div className="space-y-2">{space.sessions.map((s) => (
            <div key={s.id} className="rounded-xl border border-bg-tertiary/70 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><div className="text-sm font-medium text-text-primary">{s.title}</div><div className="text-[11px] text-text-muted">{s.status} · {s.assistance_mode} · {s.capture_mode}</div></div>
                <div className="flex gap-2">{s.status !== 'ENDED' ? <SecondaryButton onClick={() => navigate(paths.conversationLive(s.id))}>进入</SecondaryButton> : <><SecondaryButton onClick={async () => setContinueData(await conversationApi.continue(s.id))}>Continue</SecondaryButton><SecondaryButton disabled={sessionBusy} onClick={() => removeSession(s.id)} icon={<Trash2 className="h-3.5 w-3.5" />}>删除</SecondaryButton></>}</div>
              </div>
            </div>
          ))}</div> : <EmptyState title="还没有会话" body="从“准备”创建本场 Preflight。" />}
          {continueData ? <div className="mt-4 rounded-2xl border border-accent-blue/25 bg-accent-blue/5 p-4">
            <h3 className="text-sm font-semibold text-text-primary">这场之后</h3>
            <p className="mt-1 text-xs text-text-muted">Decision {continueData.decisions.length} · Commitment {continueData.commitments.length} · Open Question {continueData.open_questions.length} · 待确认 {continueData.review_required}</p>
            {continueData.next_focus ? <p className="mt-3 text-sm text-text-primary">Next Focus · {continueData.next_focus.title}</p> : null}
            <div className="mt-3 flex flex-wrap gap-2">
              <SecondaryButton disabled={sessionBusy || continueData.session.policy?.external_writeback === 'OFF'} onClick={() => makeFollowupDraft(continueData.session.id)}>Follow-up Draft</SecondaryButton>
              <SecondaryButton disabled={sessionBusy || continueData.session.policy?.external_writeback === 'OFF' || !continueData.commitments.length} onClick={() => makeDerivedDraft(continueData.session.id, 'CREATE_TASK_DRAFT')}>Task Draft</SecondaryButton>
              <SecondaryButton
                disabled={sessionBusy || continueData.session.policy?.external_writeback === 'OFF' || !continueData.open_questions.some((item) => ['USER_CONFIRMED', 'USER_EDITED', 'SOURCE_CONFIRMED'].includes(item.review_status))}
                onClick={() => makeDerivedDraft(continueData.session.id, 'CREATE_ISSUE_DRAFT')}
              >Issue Draft</SecondaryButton>
              <SecondaryButton disabled={sessionBusy || continueData.session.policy?.external_writeback === 'OFF' || !continueData.decisions.length} onClick={() => makeDerivedDraft(continueData.session.id, 'UPDATE_DECISION_LOG_DRAFT')}>Decision Log Draft</SecondaryButton>
            </div>
            {continueData.session.policy?.external_writeback === 'OFF' ? <p className="mt-2 text-[11px] text-text-muted">本场 External Write-back = OFF，因此不会生成 follow-up / task / issue 草稿。</p> : null}
            {draft ? <div className="mt-3 rounded-xl border border-bg-tertiary bg-bg-primary/60 p-3" data-testid="conversation-draft-action">
              <div className="flex items-center gap-2"><StatusBadge tone={draft.status === 'APPROVED' ? 'ok' : draft.status === 'DISMISSED' ? 'muted' : 'warn'}>{draft.status}</StatusBadge><span className="text-xs font-semibold text-text-primary">{draft.title}</span><span className="text-[10px] text-text-muted">{DRAFT_EXECUTION_CAPABILITY[draft.kind]}</span></div>
              <pre className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-text-secondary">{draft.content}</pre>
              {draft.status === 'DRAFT' ? <div className="mt-3 flex gap-2"><SecondaryButton onClick={() => reviewDraft('APPROVE')}>确认草稿</SecondaryButton><SecondaryButton onClick={() => reviewDraft('DISMISS')}>丢弃</SecondaryButton></div> : null}
              {draft.status === 'APPROVED' ? <div className="mt-3 rounded-xl border border-bg-tertiary/70 bg-bg-secondary/30 p-3">
                <div className="text-xs font-semibold text-text-secondary">External Execution · 第二次显式动作</div>
                <p className="mt-1 text-[11px] text-text-muted">APPROVED 只代表本地草稿已审核。下面先创建 Execution Request；只有随后再次点击执行且 provider 返回成功，才可显示 SUCCEEDED。</p>
                {compatibleExecutionConnections.length ? <>
                  <select className={inputCls + ' mt-2'} aria-label="外部执行连接" value={executionConnectionId} onChange={(e) => { setExecutionConnectionId(e.target.value); setExecutionTarget(''); setExecution(null) }}>
                    <option value="">选择兼容的真实连接</option>
                    {compatibleExecutionConnections.map((connection) => <option key={connection.id} value={connection.id}>{connection.display_name} · {connection.provider_id} · {connection.account_hint || connection.id.slice(0, 8)}</option>)}
                  </select>
                  {executionNeedsRepository ? <input aria-label="GitHub Issue 目标仓库" className={inputCls + ' mt-2'} value={executionTarget} onChange={(e) => { setExecutionTarget(e.target.value); setExecution(null) }} placeholder="owner/repo · 第二次显式动作的目标" /> : null}
                  {executionNeedsEmail ? <input aria-label="Gmail 收件邮箱" className={inputCls + ' mt-2'} value={executionTarget} onChange={(e) => { setExecutionTarget(e.target.value); setExecution(null) }} placeholder="recipient@example.com · 单一明确收件人" /> : null}
                  {executionNeedsTodoList ? <input aria-label="Microsoft To Do 目标列表" className={inputCls + ' mt-2'} value={executionTarget} onChange={(e) => { setExecutionTarget(e.target.value); setExecution(null) }} placeholder="default 或明确 task-list id" /> : null}
                  {executionNeedsTodoList ? <p className="mt-1 text-[10px] text-text-muted">留空或填 default 会在 Execute 时解析 Microsoft built-in Tasks list；也可填明确 list id。成竹不会按列表名称猜目标。</p> : null}
                  {!execution ? <div className="mt-2"><SecondaryButton disabled={integrationBusy || !executionConnectionId || (executionNeedsRepository && !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(executionTarget.trim())) || (executionNeedsEmail && !validExecutionEmail) || (executionNeedsTodoList && !validTodoTarget)} onClick={requestExecution}>创建 Execution Request</SecondaryButton></div> : <div className="mt-3 rounded-lg bg-bg-primary/60 px-3 py-2">
                    <div className="flex flex-wrap items-center gap-2"><StatusBadge tone={execution.status === 'SUCCEEDED' ? 'ok' : ['FAILED', 'UNKNOWN_OUTCOME', 'BLOCKED'].includes(execution.status) ? 'warn' : 'muted'}>{execution.status}</StatusBadge><span className="text-[10px] text-text-muted">{execution.operation} · {execution.capability} · idempotency {execution.idempotency_key.slice(0, 8)}</span></div>
                    {execution.error ? <div className="mt-2 text-[11px] text-status-risk">{execution.error}</div> : null}
                    {outboundRedactionApplied ? <div className="mt-2 rounded-lg border border-status-risk/30 bg-status-risk/5 px-2.5 py-2 text-[11px] text-status-risk">
                      检测到 secret/token 形态的敏感值。Execution Request 中保存并实际发送给 provider 的内容已经脱敏，因此可能与刚才审核的本地 Draft 不完全一致；请在第二次 Execute 前按脱敏后的外发语义重新确认。
                    </div> : null}
                    {gmailRedactionBlocked ? <div className="mt-2 text-[11px] text-status-risk">Gmail send-only provider 不会发送被安全层改写过、但尚未重新审核的内容。请回到 Draft 移除敏感值并重新确认，再创建新的 Execution Request。</div> : null}
                    {executionCanExecute && !gmailRedactionBlocked ? <div className="mt-2"><PrimaryButton disabled={integrationBusy} onClick={executeExternal}>{execution.status === 'FAILED' ? '安全重试外部动作' : '执行外部动作'}</PrimaryButton></div> : null}
                    {execution.status === 'FAILED' && !executionRetrySafe ? <div className="mt-2 text-[11px] text-status-inferred">Provider 明确返回失败，但没有声明 retry_safe；成竹不会直接重试。</div> : null}
                    {execution.status === 'UNKNOWN_OUTCOME' ? <div className="mt-2 rounded-lg border border-status-risk/30 bg-status-risk/5 px-2.5 py-2 text-[11px] text-status-risk">
                      <div>结果不确定：外部副作用可能已经发生。请先到 provider 侧核对；此 audit row 禁止直接重试。</div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <SecondaryButton disabled={integrationBusy} onClick={() => reconcileExternal('CONFIRMED_SUCCEEDED')}>已核对：确实执行</SecondaryButton>
                        <SecondaryButton disabled={integrationBusy} onClick={() => reconcileExternal('CONFIRMED_NOT_APPLIED')}>已核对：未执行，可安全重试</SecondaryButton>
                      </div>
                      <div className="mt-2 text-[10px] text-text-muted">这两个动作只记录你在 provider 侧的核对结果，不会自动假设或重放外部动作。</div>
                    </div> : null}
                    {execution.status === 'SUCCEEDED' ? <div className="mt-2">
                      <div className="text-[11px] font-semibold text-status-direct">{executionReconciliation?.source === 'USER_REPORTED_PROVIDER_CHECK' ? '你已记录 provider-side reconciliation：确认外部动作已发生。实际执行时间未知；这不是原 adapter 的 ok=true 响应。' : 'Provider 已明确返回 ok=true；这条 execution audit 会保留，并与用户事后 reconciliation 明确区分。'}</div>
                      {executionReconciliation?.note ? <div className="mt-1 text-[10px] text-text-muted">核对说明 · {executionReconciliation.note}</div> : null}
                      {Object.keys(execution.response ?? {}).length ? <pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap text-[10px] text-text-muted">{JSON.stringify(execution.response, null, 2)}</pre> : null}
                    </div> : null}
                  </div>}
                </> : <p className="mt-2 text-[11px] text-status-inferred">当前没有同时满足 adapter available + CONNECTED + {draftCapability} grant 的账户。本地 APPROVED 草稿会保留，但不会伪装成已发送/已创建。</p>}
              </div> : null}
              <p className="mt-2 text-[11px] text-text-muted">确认草稿 ≠ 外部执行。Execution Request ≠ 执行成功。直接成功必须来自 provider adapter 明确 ok=true；UNKNOWN_OUTCOME 只能通过 provider-side reconciliation 记录“已确认发生”或“已确认未发生”。两类成功证据在 audit 中保持可区分，只有“确认未发生”才会把该 row 变成 retry_safe。</p>
            </div> : null}
            <PilotFeedbackPanel sessionId={continueData.session.id} />
            {continueData.candidates.length ? <div className="mt-4 space-y-2"><div className="text-xs font-semibold text-text-secondary">逐项确认 AI / 会中提取</div>{continueData.candidates.map((item) => <ItemRow key={item.id} item={item} onChanged={async () => { setContinueData(await conversationApi.continue(continueData.session.id)); await detail.reload(); await prepare.reload() }} />)}</div> : <p className="mt-3 text-xs text-status-direct">没有未确认事项。</p>}
          </div> : null}
        </div>
      ) : null}

      {tab === 'decisions' ? (
        <div className="pt-3">
          <Section title="Decisions">
            {space.decisions.length ? <div className="space-y-2">{space.decisions.map((x) => <ItemRow key={x.id} item={x} onChanged={() => { void detail.reload(); void prepare.reload() }} />)}</div> : <EmptyState title="还没有 Decision" body="会中抽取默认只是 Proposed；只有有来源且确认后才会升级为 Agreed。" />}
          </Section>
        </div>
      ) : null}
    </Page>
  )
}
