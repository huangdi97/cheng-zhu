import { useCallback, useEffect, useState, useRef, lazy, Suspense } from 'react'
import { Settings, SlidersHorizontal, MonitorSmartphone, PanelLeftClose, PanelLeftOpen, Minus, X, ChevronDown, Mic, Camera, Home, History, FileText, Target, BookOpenCheck, Library } from 'lucide-react'
import { useShallow } from 'zustand/react/shallow'
import { useInterviewStore } from '@/stores/configStore'
import { useUiPrefsStore } from '@/stores/uiPrefsStore'
import { useShortcutsStore } from '@/stores/shortcutsStore'
import { useOsStore } from '@/stores/osStore'
import { useInterviewWS } from '@/hooks/useInterviewWS'
import { useAppBootstrap } from '@/hooks/useAppBootstrap'
import { useOverlayWindowSync } from '@/hooks/useOverlayWindowSync'
import { updateConfigAndRefresh } from '@/lib/configSync'
import { conversationApi } from '@/lib/conversationApi'
import { hasExplicitRoute, legacyModeForRoute, navigate, paths, routeForLegacyMode, startRouterListener, useRouter, type RouteName, type ConversationTab } from '@/lib/router'
import { useT, useUiLanguage, type StringKey } from '@/lib/i18n'
import WorkbenchPopover from '@/components/WorkbenchPopover'
import OnboardingWizard from '@/components/onboarding/OnboardingWizard'
import SettingsDrawer from '@/components/SettingsDrawer'
import { shouldPromptForInterviewModel } from '@/lib/modelSetupNudge'
import SessionSettingsPopover from '@/components/SessionSettingsPopover'
import KnowledgeButton from '@/components/kb/KnowledgeButton'
import KnowledgeDrawer from '@/components/kb/KnowledgeDrawer'
import { AppToastStack } from '@/components/app/AppToastStack'
import { InitErrorScreen } from '@/components/app/InitErrorScreen'
import { ModelPriorityDropdown } from '@/components/app/ModelPriorityDropdown'
const MyChengzhu = lazy(() => import('@/components/my/MyChengzhu'))
const JobHub = lazy(() => import('@/components/hubs/Hubs').then((m) => ({ default: m.JobHub })))
const RehearseHub = lazy(() => import('@/components/hubs/Hubs').then((m) => ({ default: m.RehearseHub })))
const ReviewHub = lazy(() => import('@/components/hubs/Hubs').then((m) => ({ default: m.ReviewHub })))
const ActionHome = lazy(() => import('@/components/v13/ActionHome'))
const GoalWorkspace = lazy(() => import('@/components/v13/GoalWorkspace'))
const LibraryWorkspace = lazy(() => import('@/components/v13/LibraryWorkspace'))
const CommandPalette = lazy(() => import('@/components/v13/CommandPalette'))
const LivePinShortcut = lazy(() => import('@/components/v13/LivePinShortcut'))
const LiveConversationAssist = lazy(() => import('@/components/v13/LiveConversationAssist'))

// R2 Stage O: 首页 / 我的成竹 / 求职 / 演练 / 上场 / 复盘 / 设置.
// 设置 opens the settings drawer; 准备 lives inside each Job Goal.
const APP_MODE_TABS = [
  ['home', '首页'],
  ['goals', '求职目标'],
  ['resume-opt', '我的成竹'],
  ['prep', '练习'],
  ['library', '资料库'],
  ['history', '历史'],
] as const

const HEADER_ICON_BTN =
  'inline-flex items-center justify-center min-h-[32px] min-w-[32px] p-1.5 rounded-xl text-text-muted hover:text-text-primary hover:bg-bg-tertiary/60 transition-all duration-200 border border-transparent hover:border-bg-hover/40 flex-shrink-0'

/* 面试工作台视觉符号：对话气泡 + 文本行 */
function WorkbenchMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <path
        d="M5.5 5.2A1.7 1.7 0 0 1 7.2 3.5h9.6a1.7 1.7 0 0 1 1.7 1.7v8.6a1.7 1.7 0 0 1-1.7 1.7h-4.9l-3.5 2.9a.65.65 0 0 1-1.08-.5V15.5H7.2a1.7 1.7 0 0 1-1.7-1.7V5.2Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path d="M8.6 8h6.8M8.6 11.2h4.2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  )
}

/* MD3 导航栏（Navigation Rail）：桌面端左侧功能切换 */
const NAV_ITEMS: Array<[AppMode, string, typeof Home]> = [
  ['home', '首页', Home],
  ['goals', '求职目标', Target],
  ['resume-opt', '我的成竹', FileText],
  ['prep', '练习', BookOpenCheck],
  ['library', '资料库', Library],
  ['history', '历史', History],
]

const CONVERSATION_NAV_ITEMS: NavItem[] = [
  { key: 'conversation-home', label: 'nav.conversationHome', Icon: Home, path: paths.conversationHome(), match: ['conversation-home', 'conversation-onboarding'] },
  { key: 'spaces', label: 'nav.spaces', Icon: MessageSquareText, path: paths.conversationSpaces(), match: ['conversations', 'conversation', 'conversation-live'] },
  { key: 'me', label: 'nav.me', Icon: FileText, path: paths.me(), match: ['me'] },
  { key: 'library', label: 'nav.library', Icon: Library, path: paths.library(), match: ['library'] },
  { key: 'history', label: 'nav.history', Icon: ClipboardList, path: paths.history(), match: ['history'] },
]

type ProductProfile = 'interview' | 'conversation'

function AppNavRail({ current, profile }: { current: RouteName; profile: ProductProfile }) {
  const t = useT()
  const items = profile === 'conversation' ? CONVERSATION_NAV_ITEMS : INTERVIEW_NAV_ITEMS
  return (
    <nav aria-label={t('nav.label')} className="hidden md:flex flex-col gap-1 w-[168px] flex-shrink-0 border-r border-bg-tertiary/70 bg-bg-secondary/28 py-4 px-3 overflow-y-auto scrollbar-none">
      <ul className="flex flex-col gap-0.5 w-full">
        {items.map(({ key, label, Icon, path, match }) => {
          const active = match.includes(current)
          return (
            <li key={key} className="w-full">
              <button type="button" aria-current={active ? 'page' : undefined} onClick={() => navigate(path)} title={t(label)}
                className={`group flex items-center gap-2.5 w-full min-h-[38px] px-2.5 rounded-lg text-left transition-colors ${active ? 'bg-bg-tertiary/85 text-text-primary font-semibold' : 'text-text-muted hover:bg-bg-hover/45 hover:text-text-primary'}`}>
                <Icon className={`w-4 h-4 flex-shrink-0 ${active ? 'text-accent-blue' : 'text-text-muted group-hover:text-text-secondary'}`} aria-hidden />
                <span className="text-[13px] leading-none">{t(label)}</span>
              </button>
            </li>
          )
        })}
      </ul>
      <button type="button" aria-current={current === 'settings' ? 'page' : undefined} onClick={() => navigate(paths.settings())} title={t('nav.settings')}
        className={`mt-auto group flex items-center gap-2.5 w-full min-h-[38px] px-2.5 rounded-lg text-left transition-colors ${current === 'settings' ? 'bg-bg-tertiary/85 text-text-primary font-semibold' : 'text-text-muted hover:bg-bg-hover/45 hover:text-text-primary'}`}>
        <Settings className={`w-4 h-4 flex-shrink-0 ${current === 'settings' ? 'text-accent-blue' : 'text-text-muted group-hover:text-text-secondary'}`} aria-hidden />
        <span className="text-[13px] leading-none">{t('nav.settings')}</span>
      </button>
    </nav>
  )
}

function PageFallback() {
  const t = useT()
  return <div className="flex-1 flex items-center justify-center text-sm text-text-muted">{t('loading')}</div>
}

export default function App() {
  useInterviewWS()
  const { config, openModelsDrawer } = useInterviewStore(
    useShallow((s) => ({ config: s.config, openModelsDrawer: s.openModelsDrawer })),
  )
  const sttLoaded = useInterviewStore((s) => s.sttLoaded)
  const sttLoading = useInterviewStore((s) => s.sttLoading)
  const sttActiveProvider = useInterviewStore((s) => s.sttActiveProvider)
  const isRecording = useInterviewStore((s) => s.isRecording)
  const isPaused = useInterviewStore((s) => s.isPaused)
  const isExamMode = config?.written_exam_mode === true
  const route = useRouter((s) => s.route)
  const [productProfile, setProductProfile] = useState<ProductProfile>(() => {
    try { return window.localStorage.getItem('chengzhu-product-profile') === 'conversation' ? 'conversation' : 'interview' }
    catch { return 'interview' }
  })
  const t = useT()
  const uiLanguage = useUiLanguage()
  const appMode = useUiPrefsStore((s) => s.appMode)
  const assistTranscriptCollapsed = useUiPrefsStore((s) => s.assistTranscriptCollapsed)
  const toggleAssistTranscriptCollapsed = useUiPrefsStore((s) => s.toggleAssistTranscriptCollapsed)
  const memoVisible = useOsStore((s) => s.memoVisible)
  const toggleMemoVisible = useOsStore((s) => s.toggleMemoVisible)
  const openGoLive = useOsStore((s) => s.openGoLive)
  const setCommandPalette = useOsStore((s) => s.setCommandPalette)
  const setPinDialog = useOsStore((s) => s.setPinDialog)
  const inLive = route.name === 'live'
  const inConversationLive = route.name === 'conversation-live'
  useOverlayWindowSync(isRecording, appMode)

  const [sessionPopoverOpen, setSessionPopoverOpen] = useState(false)
  const [moduleMenuOpen, setModuleMenuOpen] = useState(false)
  const modelChangeSavingRef = useRef(false)
  const pendingModelChangeRef = useRef<number | null>(null)
  const sessionAnchorRef = useRef<HTMLButtonElement | null>(null)
  const moduleMenuRef = useRef<HTMLDivElement | null>(null)
  const { initError } = useAppBootstrap()

  // Router: listen to back/forward; migrate a v1.2 install (no hash) from its stored appMode.
  useEffect(() => {
    const stop = startRouterListener()
    if (!hasExplicitRoute()) navigate(routeForLegacyMode(useUiPrefsStore.getState().appMode), { replace: true })
    return stop
  }, [])
  // Route adapter: keep the legacy appMode in step for v1.2 hooks and components.
  useEffect(() => {
    const mode = legacyModeForRoute(route)
    if (useUiPrefsStore.getState().appMode !== mode) useUiPrefsStore.setState({ appMode: mode })
  }, [route])

  // A profile is a work surface, not a separate account. Shared Me/Library/Settings
  // preserve the user's last choice; profile-specific routes are authoritative.
  useEffect(() => {
    const conversationRoute = ['conversation-home', 'conversation-onboarding', 'conversations', 'conversation', 'conversation-live'].includes(route.name)
    const interviewRoute = ['home', 'goals', 'goal', 'practice', 'reflection', 'live'].includes(route.name)
    const next: ProductProfile | null = conversationRoute ? 'conversation' : interviewRoute ? 'interview' : null
    if (next && next !== productProfile) {
      setProductProfile(next)
      try { window.localStorage.setItem('chengzhu-product-profile', next) } catch { /* localStorage unavailable */ }
    }
  }, [route.name, productProfile])

  const switchProfile = useCallback((next: ProductProfile) => {
    setProductProfile(next)
    try { window.localStorage.setItem('chengzhu-product-profile', next) } catch { /* localStorage unavailable */ }
    if (next === 'conversation') {
      let optedIn = false
      try { optedIn = window.localStorage.getItem('chengzhu-conversation-optin') === '1' } catch { /* storage unavailable */ }
      navigate(optedIn ? paths.conversationHome() : paths.conversationOnboarding())
      return
    }
    navigate(paths.home())
  }, [])

  const startConversation = useCallback(() => {
    if (route.name === 'conversation' && route.params.spaceId) {
      navigate(paths.conversationSpace(route.params.spaceId, 'prepare'))
      return
    }
    navigate(paths.conversationSpaces(undefined, { new: '1' }))
  }, [route.name, route.params])

  useEffect(() => {
    document.documentElement.lang = uiLanguage
  }, [uiLanguage])

  useEffect(() => {
    if (!moduleMenuOpen) return
    const onPointerDown = (event: MouseEvent) => {
      if (!moduleMenuRef.current?.contains(event.target as Node)) setModuleMenuOpen(false)
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setModuleMenuOpen(false) }
    window.addEventListener('mousedown', onPointerDown)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('mousedown', onPointerDown)
      window.removeEventListener('keydown', onKey)
    }
  }, [moduleMenuOpen])
  useEffect(() => { setModuleMenuOpen(false) }, [route.path])

  useEffect(() => {
    if (!window.electronAPI?.getShortcuts) return
    window.electronAPI.getShortcuts()
      .then((shortcuts) => useShortcutsStore.getState().setShortcuts(shortcuts))
      .catch(() => {})
  }, [])

  useEffect(() => {
    const api = window.electronAPI
    if (!api?.onConversationReminderOpen) return
    return api.onConversationReminderOpen(({ spaceId }) => {
      setProductProfile('conversation')
      try { window.localStorage.setItem('chengzhu-product-profile', 'conversation') } catch { /* storage unavailable */ }
      navigate(paths.conversationSpace(spaceId, 'prepare'))
    })
  }, [])

  useEffect(() => {
    const api = window.electronAPI
    if (!api?.syncConversationReminders) return

    let disposed = false
    const sync = async () => {
      let enabled = false
      try { enabled = window.localStorage.getItem('chengzhu-conversation-reminders') === '1' } catch { /* storage unavailable */ }
      if (!enabled) {
        await api.syncConversationReminders?.({ enabled: false, items: [] }).catch(() => {})
        return
      }
      try {
        const result = await conversationApi.reminders(30, 100)
        if (disposed) return
        await api.syncConversationReminders?.({
          enabled: true,
          leadMinutes: 10,
          items: result.items.map((item) => ({
            session_id: item.session_id,
            space_id: item.space_id,
            scheduled_at: item.scheduled_at,
          })),
        })
      } catch {
        // Reminder discovery is optional product surface; never block the shell.
      }
    }

    void sync()
    const onChanged = () => { void sync() }
    window.addEventListener('chengzhu-conversation-reminders-changed', onChanged)
    const timer = window.setInterval(() => { void sync() }, 5 * 60 * 1000)
    return () => {
      disposed = true
      window.removeEventListener('chengzhu-conversation-reminders-changed', onChanged)
      window.clearInterval(timer)
    }
  }, [route.path])

  const hasGuided = useRef(false)
  useEffect(() => {
    if (hasGuided.current) return
    // Conversation Beta can run on local deterministic logic without any LLM
    // API key. Never block its deep-linked pages with the Interview model drawer.
    if (shouldPromptForInterviewModel(config, productProfile, route.name)) {
      hasGuided.current = true
      openModelsDrawer()
    }
  }, [config, productProfile, route.name, openModelsDrawer])

  // Global shortcuts: Ctrl+K command palette · Ctrl+, settings · Ctrl+P pin (practice/live) ·
  // Ctrl+Shift+J transcript panel (live).
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey
      if (!mod || e.altKey) return
      const key = e.key.toLowerCase()
      if (key === 'k' && !e.shiftKey) {
        e.preventDefault()
        setCommandPalette(true)
        return
      }
      if (key === ',' && !e.shiftKey) {
        e.preventDefault()
        navigate(paths.settings())
        return
      }
      if (key === 'p' && !e.shiftKey) {
        const os = useOsStore.getState()
        if (os.live || os.activePracticeId) {
          e.preventDefault()
          setPinDialog(true)
        }
        return
      }
      if (key === 'j' && e.shiftKey && inLive) {
        const target = e.target as HTMLElement | null
        const tag = target?.tagName?.toLowerCase()
        if (tag === 'input' || tag === 'textarea' || target?.isContentEditable) return
        e.preventDefault()
        toggleAssistTranscriptCollapsed()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [inLive, setCommandPalette, setPinDialog, toggleAssistTranscriptCollapsed])

  const handleModelChange = useCallback(async (active_model: number) => {
    pendingModelChangeRef.current = active_model
    if (modelChangeSavingRef.current) return
    modelChangeSavingRef.current = true
    try {
      while (pendingModelChangeRef.current !== null) {
        const nextActiveModel = pendingModelChangeRef.current
        pendingModelChangeRef.current = null
        const targetModel = useInterviewStore.getState().config?.models?.[nextActiveModel]
        if (!targetModel) {
          useInterviewStore.getState().setToastMessage('未找到该模型，请刷新配置后重试')
          continue
        }
        if (targetModel.enabled === false) {
          useInterviewStore.getState().setToastMessage('该模型已停用，请先在设置中启用后再设为优先')
          continue
        }
        try {
          await updateConfigAndRefresh({ active_model: nextActiveModel })
          useInterviewStore.getState().setToastMessage(`已设为优先答题模型：${targetModel.name}`)
        } catch (error) {
          useInterviewStore.getState().setToastMessage(error instanceof Error ? error.message : '设置优先模型失败')
        }
      }
    } finally {
      modelChangeSavingRef.current = false
    }
  }, [])

  const modelHealth = useInterviewStore((s) => s.modelHealth)
  const modelHealthDetail = useInterviewStore((s) => s.modelHealthDetail)
  const modelHealthLatency = useInterviewStore((s) => s.modelHealthLatency)
  const fallbackToast = useInterviewStore((s) => s.fallbackToast)
  const toastMessage = useInterviewStore((s) => s.toastMessage)
  const toasts = useInterviewStore((s) => s.toasts)
  const dismissToast = useInterviewStore((s) => s.dismissToast)
  const wsIsLeader = useInterviewStore((s) => s.wsIsLeader)
  const activeNavItems = productProfile === 'conversation' ? CONVERSATION_NAV_ITEMS : INTERVIEW_NAV_ITEMS
  const currentNav = activeNavItems.find((n) => n.match.includes(route.name))
  const currentLabel = inLive
    ? t('action.goLive')
    : inConversationLive
      ? t('action.startConversation')
      : route.name === 'settings'
        ? t('nav.settings')
        : currentNav
          ? t(currentNav.label)
          : t(productProfile === 'conversation' ? 'nav.conversationHome' : 'nav.home')

  useEffect(() => {
    if (!fallbackToast) return
    const timer = setTimeout(() => useInterviewStore.getState().setFallbackToast(null), 4000)
    return () => clearTimeout(timer)
  }, [fallbackToast])
  useEffect(() => {
    if (!toastMessage) return
    const timer = setTimeout(() => useInterviewStore.getState().setToastMessage(null), 2000)
    return () => clearTimeout(timer)
  }, [toastMessage])

  const toastTimersRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map())
  useEffect(() => {
    const timers = toastTimersRef.current
    const currentIds = new Set(toasts.map((x) => x.id))
    for (const [id, timer] of timers) {
      if (!currentIds.has(id)) { clearTimeout(timer); timers.delete(id) }
    }
    for (const x of toasts) {
      if (!timers.has(x.id)) {
        const timer = setTimeout(() => useInterviewStore.getState().dismissToast(x.id), x.ttlMs)
        timers.set(x.id, timer)
      }
    }
  }, [toasts])
  useEffect(() => () => {
    for (const timer of toastTimersRef.current.values()) clearTimeout(timer)
    toastTimersRef.current.clear()
  }, [])
  if (initError) {
    return <InitErrorScreen initError={initError} />
  }

  return (
    <div className="h-screen flex flex-col app-shell overflow-hidden noise-bg">
      <header className="app-drag-region header-gradient flex flex-row items-center justify-between gap-2 px-3 md:px-5 py-3 flex-shrink-0 min-w-0">
        <div className="flex items-center gap-2 md:gap-2.5 flex-shrink min-w-0 overflow-hidden">
          <div className="flex items-center gap-2.5">
            <div className="sig-tile w-8 h-8 rounded-xl">
              <WorkbenchMark className="w-4 h-4" />
            </div>
            {/* SAFETY: keep the brand as the shell's only level-1 heading so the
                document keeps a landmark for screen readers. */}
            <h1 className="text-sm font-bold hidden lg:block flex-shrink-0 tracking-tight">成竹</h1>
          </div>

          <div className="app-no-drag relative ml-1 hidden sm:block">
            <label className="sr-only" htmlFor="product-profile">{t('action.profile')}</label>
            <select id="product-profile" value={productProfile} onChange={(e) => switchProfile(e.target.value as ProductProfile)}
              className="rounded-xl border border-bg-hover/40 bg-bg-tertiary/45 px-2.5 py-1.5 text-xs font-medium text-text-primary outline-none focus:border-accent-blue/60"
              aria-label={t('action.profile')}>
              <option value="interview">面试</option>
              <option value="conversation">对话 Beta</option>
            </select>
          </div>

          <div className="relative ml-1 md:hidden" ref={moduleMenuRef}>
            <button type="button" onClick={() => setModuleMenuOpen((prev) => !prev)} aria-haspopup="menu" aria-expanded={moduleMenuOpen} aria-label={t('action.modules')}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-xs font-medium transition-colors ${moduleMenuOpen ? 'border-accent-blue/40 bg-accent-blue/10 text-accent-blue' : 'border-bg-hover/30 bg-bg-tertiary/60 text-text-primary'}`}>
              <MonitorSmartphone className="h-3.5 w-3.5" aria-hidden />
              <span className="max-w-[88px] truncate">{currentLabel}</span>
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${moduleMenuOpen ? 'rotate-180' : ''}`} aria-hidden />
            </button>
            {moduleMenuOpen ? (
              <div role="menu" aria-label={t('nav.label')} className="absolute left-0 top-[calc(100%+0.5rem)] z-40 min-w-[180px] glass-popover rounded-2xl p-2 animate-fade-up">
                {[...activeNavItems, { key: 'settings', label: 'nav.settings' as StringKey, Icon: Settings, path: paths.settings(), match: ['settings'] as RouteName[] }].map((item) => (
                  <button key={item.key} type="button" role="menuitem" onClick={() => { navigate(item.path); setModuleMenuOpen(false) }}
                    className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-sm transition-colors ${item.match.includes(route.name) ? 'bg-container-primary text-container-on-primary' : 'text-text-secondary hover:bg-bg-hover hover:text-text-primary'}`}>
                    <span>{t(item.label)}</span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          {inLive ? (
            isRecording ? (
              <div className={`flex items-center gap-1.5 ml-1.5 flex-shrink-0 rounded-lg px-2 py-1 border animate-fade-up ${isPaused ? 'bg-accent-amber/10 border-accent-amber/30' : 'bg-accent-red/10 border-accent-red/30'}`}
                role="status" aria-live="polite" title={isPaused ? '录音已暂停' : isExamMode ? '笔试进行中' : '正在录音中'}>
                <span className={`relative inline-flex w-1.5 h-1.5 rounded-full ${isPaused ? 'bg-accent-amber' : 'bg-accent-red'}`} aria-hidden />
                <span className={`text-[10px] font-semibold leading-none hidden sm:inline ${isPaused ? 'text-accent-amber' : 'text-accent-red'}`}>{isPaused ? 'PAUSED' : isExamMode ? 'EXAM' : 'REC'}</span>
              </div>
            ) : (
              <div className="flex items-center gap-1.5 ml-1.5 flex-shrink-0 bg-bg-tertiary/30 rounded-lg px-2 py-1 border border-bg-hover/20"
                title={sttLoaded ? 'STT 就绪 · 等待录音' : sttLoading ? 'STT 模型加载中…' : 'STT 模型尚未加载，首次录音时会自动加载'}>
                <div className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${sttLoaded ? (sttActiveProvider === 'whisper' ? 'bg-accent-amber' : 'bg-accent-green') : sttLoading ? 'bg-accent-amber animate-pulse' : 'bg-accent-red'}`} aria-hidden />
                <span className="text-[10px] text-text-muted hidden md:inline font-medium">{sttLoaded ? 'STT 就绪' : sttLoading ? '加载中' : '未加载'}</span>
              </div>
            )
          ) : null}
        </div>

        <div className="flex items-center gap-1.5 md:gap-2 flex-shrink-0 flex-nowrap justify-end">
          {inLive && config?.models && config.models.length > 0 && (
            <ModelPriorityDropdown config={config} modelHealth={modelHealth} modelHealthDetail={modelHealthDetail} modelHealthLatency={modelHealthLatency} onModelChange={handleModelChange} />
          )}
          {inLive ? <WorkbenchPopover memoPinned={memoVisible} onToggleMemoPin={toggleMemoVisible} /> : null}
          {inLive ? (
            <div className="relative">
              <button ref={sessionAnchorRef} type="button" onClick={() => setSessionPopoverOpen((v) => !v)} title="会场设置：Think / 岗位 / 语言 / Token" aria-haspopup="dialog" aria-expanded={sessionPopoverOpen} aria-label="打开会场设置"
                className={`relative inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs border transition-all duration-200 flex-shrink-0 ${sessionPopoverOpen ? 'border-accent-blue/50 bg-accent-blue/10 text-accent-blue' : 'border-bg-hover/50 bg-bg-tertiary/50 text-text-secondary hover:border-accent-blue/40 hover:text-text-primary'}`}>
                <SlidersHorizontal className="w-3.5 h-3.5" aria-hidden />
                <span className="font-medium hidden sm:inline">会场</span>
              </button>
              <SessionSettingsPopover open={sessionPopoverOpen} onClose={() => setSessionPopoverOpen(false)} anchorRef={sessionAnchorRef} />
            </div>
          ) : null}
          {inLive && (
            <button type="button" onClick={toggleAssistTranscriptCollapsed} className={`hidden md:inline-flex ${HEADER_ICON_BTN}`}
              title={assistTranscriptCollapsed ? '显示实时转录面板 (Ctrl+Shift+J)' : '隐藏实时转录面板 (Ctrl+Shift+J)'}
              aria-label={assistTranscriptCollapsed ? '显示实时转录面板' : '隐藏实时转录面板'} aria-expanded={!assistTranscriptCollapsed}>
              {assistTranscriptCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
            </button>
          )}
          {appMode !== 'assist' && (
            <button
              type="button"
              onClick={() => setAppMode('assist')}
              className="app-no-drag inline-flex items-center gap-1.5 rounded-xl bg-container-primary px-3 py-1.5 text-xs font-semibold text-container-on-primary shadow-sm"
              title="进入 Preflight / Live"
            >
              <Mic className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">上场</span>
            </button>
          )}
          <KnowledgeButton />
          <button type="button" onClick={() => setCommandPalette(true)} className={`inline-flex ${HEADER_ICON_BTN}`} title={`${t('action.commands')} (Ctrl+K)`} aria-label={t('action.commands')}>
            <CommandIcon className="w-4 h-4" aria-hidden />
          </button>
          {!inLive && productProfile === 'interview' ? (
            <button type="button" onClick={() => openGoLive()} data-testid="go-live"
              className="btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold min-h-[32px]">
              <Radio className="h-3.5 w-3.5" aria-hidden /> {t('action.goLive')}
            </button>
          ) : null}
          {!inConversationLive && productProfile === 'conversation' ? (
            <button type="button" onClick={startConversation} data-testid="start-conversation"
              className="btn-primary inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold min-h-[32px]">
              <Radio className="h-3.5 w-3.5" aria-hidden /> 开始
            </button>
          ) : null}
          {window.electronAPI && (
            <>
              <button type="button" onClick={() => window.electronAPI?.minimizeWindow()} className={`inline-flex ${HEADER_ICON_BTN}`} title="最小化" aria-label={t('action.minimize')}>
                <Minus className="w-4 h-4" />
              </button>
              <button type="button" onClick={() => window.electronAPI?.quitApp()} className={`inline-flex ${HEADER_ICON_BTN} hover:border-accent-red/40 hover:text-accent-red`} title="退出" aria-label={t('action.quit')}>
                <X className="w-4 h-4" />
              </button>
            </>
          )}
        </div>
      </header>

      <div className="flex flex-1 min-h-0">
        <AppNavRail current={route.name} profile={productProfile} />
        <div className="flex flex-col flex-1 min-w-0 min-h-0">

      {/* ── Assist Mode ── */}
      {/* v1.3 Action Home */}
      {appMode === 'home' && (
        <Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-text-muted">正在恢复求职上下文…</div>}>
          <ActionHome />
        </Suspense>
      )}

      {appMode === 'assist' && (
        <>
          {/* Assist sub-mode: voice / screenshot */}
          <div className="flex items-center gap-1.5 px-3 md:px-5 py-2.5 border-b border-bg-tertiary/70 bg-bg-secondary/40 flex-shrink-0">
            <button
              type="button"
              onClick={() => setAssistMode('voice')}
              aria-pressed={assistMode === 'voice'}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${assistMode === 'voice' ? 'bg-container-primary text-container-on-primary font-semibold' : 'text-text-muted hover:text-text-primary'}`}
            >
              <Mic className="w-3.5 h-3.5" aria-hidden />
              语音模式
            </button>
            <button
              type="button"
              onClick={() => setAssistMode('screenshot')}
              aria-pressed={assistMode === 'screenshot'}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors ${assistMode === 'screenshot' ? 'bg-container-primary text-container-on-primary font-semibold' : 'text-text-muted hover:text-text-primary'}`}
            >
              <Camera className="w-3.5 h-3.5" aria-hidden />
              截图模式
            </button>
          </div>
          <LivePackBar />
          {assistMode === 'voice' ? (
            <>
          <SessionClaimWarnings />
          <CoachCues />
          <Suspense fallback={null}><LiveConversationAssist /></Suspense>
          {/* Mobile tab switcher */}
          <div className="flex md:hidden border-b border-bg-tertiary flex-shrink-0" role="tablist" aria-label="实时辅助面板">
            <button role="tab" aria-selected={mobileTab === 'transcript'} onClick={() => setMobileTab('transcript')}
              className={`flex-1 py-2 text-xs font-medium text-center transition-colors ${mobileTab === 'transcript' ? 'text-accent-blue border-b-2 border-accent-blue' : 'text-text-muted'}`}>
              {isExamMode ? '答题记录' : '实时转录'}
            </button>
            <button role="tab" aria-selected={mobileTab === 'answer'} onClick={() => setMobileTab('answer')}
              className={`flex-1 py-2 text-xs font-medium text-center transition-colors ${mobileTab === 'answer' ? 'text-accent-blue border-b-2 border-accent-blue' : 'text-text-muted'}`}>
              AI 答案
            </button>
          </div>

          <div
            ref={assistSplitContainerRef}
            className="flex-1 hidden md:flex overflow-hidden min-h-0"
          >
            {!assistTranscriptCollapsed && (
              <>
            <div
              className="flex flex-col min-w-0 flex-shrink-0 border-r border-bg-tertiary animate-slide-left"
              style={{
                width: `${assistSplitPct}%`,
                minWidth: '220px',
                maxWidth: '62%',
              }}
            >
              <TranscriptionPanel />
            </div>
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label="拖动调节转录区与答案区宽度"
              aria-valuemin={24}
              aria-valuemax={62}
              aria-valuenow={Math.round(assistSplitPct)}
              tabIndex={0}
              className="w-1 flex-shrink-0 cursor-col-resize group relative z-10 outline-none focus-visible:ring-2 focus-visible:ring-accent-blue/50 focus-visible:ring-inset bg-bg-hover/30 hover:bg-accent-blue/20 active:bg-accent-blue/40 transition-all duration-150"
              title="拖动调节左右宽度；双击恢复默认比例"
              onMouseDown={(e) => {
                e.preventDefault()
                assistSplitDragging.current = true
                document.body.style.cursor = 'col-resize'
                document.body.style.userSelect = 'none'
              }}
              onDoubleClick={(e) => {
                e.preventDefault()
                const c = 32
                assistSplitPctRef.current = c
                persistAssistSplitPct(c)
              }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
                  e.preventDefault()
                  const delta = e.key === 'ArrowLeft' ? -2 : 2
                  const c = Math.min(62, Math.max(24, assistSplitPctRef.current + delta))
                  assistSplitPctRef.current = c
                  persistAssistSplitPct(c)
                }
                if (e.key === 'Home' || e.key === 'End') {
                  e.preventDefault()
                  const c = e.key === 'Home' ? 24 : 62
                  assistSplitPctRef.current = c
                  persistAssistSplitPct(c)
                }
              }}
            >
              <span
                className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-bg-hover group-hover:bg-accent-blue/50 pointer-events-none"
                aria-hidden
              />
            </div>
              </>
            )}
            <div className="flex-1 flex flex-col min-w-0 min-h-0">
              <AnswerPanel />
            </div>
            {memoVisible && (
              <div className="flex flex-col w-72 flex-shrink-0 border-l border-bg-tertiary min-w-0 min-h-0 animate-slide-left">
                <MemoPanel />
              </div>
            )}
          </div>

          <div className="flex-1 flex md:hidden overflow-hidden min-h-0">
            {mobileTab === 'transcript' ? <TranscriptionPanel /> : <AnswerPanel />}
          </div>

          {/* 仅手机端：由服务端截本机主屏左半幅送 VL，手机不调用系统截图 */}
          {mobileTab === 'answer' && (
            <div className="md:hidden flex-shrink-0 px-3 py-3 border-t border-bg-tertiary bg-bg-secondary/95 backdrop-blur-sm">
              <button
                type="button"
                disabled={serverScreenLoading}
                onClick={handleServerScreenAsk}
                className="w-full flex items-center justify-center gap-3 min-h-[52px] py-3.5 rounded-xl bg-accent-blue text-white text-base font-semibold shadow-sm disabled:opacity-60 active:scale-[0.99] transition-transform"
              >
                <MonitorSmartphone className="w-5 h-5 flex-shrink-0" />
                {serverScreenLoading ? '截图审题提交中…' : '服务端截图审题'}
              </button>
              <p className="text-[10px] text-text-muted text-center mt-1.5 leading-snug px-0.5">
                在后台子进程截主屏左半幅，该请求不写访问日志以减少终端抢焦点。若仍被终端打断，可用 <code className="text-[10px] bg-bg-tertiary px-0.5 rounded">IA_ACCESS_LOG=0</code> 启动后端关闭全部 HTTP 访问日志。须配置识图模型与屏幕录制权限。
              </p>
            </div>
          )}

            <QuestionBoundaryPanel />
            <CopilotHintPanel />
            <ControlBar />
            </>
          ) : (
            <ScreenshotModePanel
              serverScreenLoading={serverScreenLoading}
              onAsk={handleServerScreenAsk}
            />
          )}
      </>
      )}

      {/* ── 历史 / Reflection ── */}
      {(appMode === 'history' || appMode === 'review' || appMode === 'knowledge') && (
        <Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-text-muted">加载历史中…</div>}>
          <ReviewHub />
        </Suspense>
      )}

      {/* ── 我的成竹 ── */}
      {appMode === 'resume-opt' && (
        <Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-text-muted">加载我的成竹中…</div>}>
          <MyChengzhu />
        </Suspense>
      )}

      {/* ── Goal-centered 求职目标 ── */}
      {(appMode === 'goals' || appMode === 'job-tracker') && (
        <Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-text-muted">加载求职目标中…</div>}>
          <GoalWorkspace />
        </Suspense>
      )}

      {/* ── 资料库：Knowledge / Quick Notes / Question Banks ── */}
      {appMode === 'library' && (
        <Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-text-muted">加载资料库中…</div>}>
          <LibraryWorkspace />
        </Suspense>
      )}

      {/* ── 演练 ── */}
      {appMode === 'prep' && (
        <Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-text-muted">加载演练中…</div>}>
          <RehearseHub />
        </Suspense>
      )}

      <AppToastStack
        wsIsLeader={wsIsLeader}
        fallbackToast={fallbackToast}
        toasts={toasts}
        dismissToast={dismissToast}
      />

      <SettingsDrawer />
      <KnowledgeDrawer />
      <OnboardingWizard />
      <Suspense fallback={null}><CommandPalette /></Suspense>
      <Suspense fallback={null}><LivePinShortcut /></Suspense>
        </div>
      </div>
    </div>
  )
}
