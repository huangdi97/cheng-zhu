import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle, Download, Loader2, Trash2, Volume2 } from 'lucide-react'

import { api } from '@/lib/api'
import type { LocalAsrPackStatus } from '@/lib/api'
import { GradientCard, StatusBadge } from './shared'

/** 下载/安装进行中的轮询间隔。 */
const POLL_MS = 1500

function formatBytes(bytes: number | null | undefined): string {
  const value = Number(bytes)
  if (!Number.isFinite(value) || value <= 0) return '0 MB'
  return `${(value / 1024 / 1024).toFixed(1)} MB`
}

function readError(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message
  if (typeof error === 'string' && error.trim()) return error
  return fallback
}

/**
 * 本地语音识别组件（faster-whisper 运行时 + Whisper 模型）。
 *
 * 安装包不再内置这部分运行时，这里给用户一个一键下载入口：安装期间按 1500ms
 * 轮询后端状态，装完自动停下；安装包已内置（bundled）时整块不渲染。
 */
export default function LocalAsrPackCard({ model }: { model?: string }) {
  const [status, setStatus] = useState<LocalAsrPackStatus | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [pending, setPending] = useState<'install' | 'uninstall' | null>(null)
  // 慢请求守卫：上一轮 GET 还没回来时直接跳过，轮询不会叠加。
  const inFlightRef = useRef(false)
  const pendingRef = useRef<'install' | 'uninstall' | null>(null)
  const mountedRef = useRef(true)

  const refresh = useCallback(async () => {
    if (inFlightRef.current) return
    inFlightRef.current = true
    try {
      const next = await api.getLocalAsrPack()
      if (!mountedRef.current) return
      setStatus(next)
      setLoadError(null)
    } catch (error) {
      if (!mountedRef.current) return
      setLoadError(readError(error, '读取本地语音组件状态失败'))
    } finally {
      inFlightRef.current = false
    }
  }, [])

  useEffect(() => {
    mountedRef.current = true
    void refresh()
    return () => {
      mountedRef.current = false
    }
  }, [refresh])

  const running = status?.state === 'downloading' || status?.state === 'installing'

  useEffect(() => {
    if (!running) return undefined
    const timer = window.setInterval(() => {
      void refresh()
    }, POLL_MS)
    return () => window.clearInterval(timer)
  }, [refresh, running])

  const runAction = useCallback(
    async (kind: 'install' | 'uninstall') => {
      if (pendingRef.current) return
      pendingRef.current = kind
      setPending(kind)
      setActionError(null)
      try {
        const next =
          kind === 'install'
            ? await api.installLocalAsrPack(model)
            : await api.uninstallLocalAsrPack()
        if (!mountedRef.current) return
        setStatus(next)
        setLoadError(null)
      } catch (error) {
        if (!mountedRef.current) return
        setActionError(readError(error, kind === 'install' ? '启动下载失败' : '卸载失败'))
      } finally {
        pendingRef.current = null
        if (mountedRef.current) setPending(null)
      }
    },
    [model],
  )

  const handleUninstall = () => {
    if (
      !window.confirm('卸载本地语音识别组件？已下载的模型文件会一并删除，下次使用需要重新下载。')
    ) {
      return
    }
    void runAction('uninstall')
  }

  if (!status) {
    // 首次状态还没回来：不占位，避免设置页闪一个空卡片。
    if (!loadError) return null
    return (
      <div data-testid="local-asr-pack-card">
        <GradientCard className="px-4 py-3">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-xs font-medium text-text-secondary">
                <Volume2 className="h-3.5 w-3.5 flex-shrink-0 text-text-muted" aria-hidden="true" />
                本地语音识别组件
              </p>
              <p className="mt-1 break-words text-[10px] leading-4 text-accent-red">{loadError}</p>
            </div>
            <button
              type="button"
              onClick={() => void refresh()}
              className="shrink-0 rounded-lg border border-bg-hover px-2.5 py-1 text-[11px] font-medium text-text-secondary transition-colors hover:bg-bg-hover/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue/40"
            >
              重试
            </button>
          </div>
        </GradientCard>
      </div>
    )
  }

  // 安装包自带运行时：这一版不需要下载 UI。
  if (status.bundled) return null

  const busy = Boolean(running) || pending !== null
  const installed = status.installed
  const hasTotal = status.total > 0
  const percent = hasTotal
    ? Math.max(0, Math.min(100, Math.round((Number(status.progress) || 0) * 100)))
    : 0
  const phaseLabel =
    status.phase === 'wheels'
      ? `正在下载组件（${status.files_done}/${status.files_total}）`
      : status.phase === 'model'
        ? `正在下载 ${status.model} 语音模型`
        : status.state === 'installing'
          ? '正在安装组件…'
          : '正在准备下载…'
  const errorMessage = actionError ?? status.error
  const failed = Boolean(errorMessage) || status.state === 'error'
  const badge = running
    ? { status: 'checking' as const, label: '下载中' }
    : installed
      ? { status: 'ok' as const, label: '已安装' }
      : failed
        ? { status: 'error' as const, label: '下载失败' }
        : { status: 'idle' as const, label: '未安装' }
  const installLabel = failed
    ? '重试'
    : `下载并安装（约 ${formatBytes(status.pack_bytes)}）`

  return (
    <div data-testid="local-asr-pack-card">
      <GradientCard className="space-y-2.5 px-4 py-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-xs font-medium text-text-primary">
              <Volume2 className="h-3.5 w-3.5 flex-shrink-0 text-text-muted" aria-hidden="true" />
              本地语音识别组件
            </p>
            <p className="mt-1 text-[11px] leading-4 text-text-muted">
              {installed
                ? '运行时和模型已装在本机，Whisper 识别不再依赖云端。'
                : '当前安装包未内置 faster-whisper 运行时，Whisper 本地识别需要先下载一次组件。'}
            </p>
          </div>
          <StatusBadge status={badge.status} label={badge.label} />
        </div>

        {running && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2 text-[11px] text-text-secondary">
              <span className="flex min-w-0 items-center gap-1.5">
                <Loader2
                  className="h-3 w-3 flex-shrink-0 animate-spin text-accent-blue"
                  aria-hidden="true"
                />
                <span className="truncate">{phaseLabel}</span>
              </span>
              {hasTotal && (
                <span className="flex-shrink-0 font-mono text-[10px] text-text-muted">{percent}%</span>
              )}
            </div>
            <div
              className="h-1.5 w-full overflow-hidden rounded-full bg-bg-hover/70"
              role="progressbar"
              aria-label="本地语音识别组件安装进度"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={hasTotal ? percent : undefined}
            >
              {hasTotal ? (
                <div
                  className="h-full rounded-full bg-accent-blue transition-[width] duration-300 ease-out motion-reduce:transition-none"
                  style={{ width: `${Math.max(2, percent)}%` }}
                />
              ) : (
                <div className="h-full w-1/3 rounded-full bg-accent-blue/70 motion-safe:animate-pulse" />
              )}
            </div>
            {hasTotal && (
              <p className="font-mono text-[10px] text-text-muted">
                {formatBytes(status.bytes)} / {formatBytes(status.total)}
              </p>
            )}
          </div>
        )}

        {failed && errorMessage && (
          <p className="flex items-start gap-1.5 text-[11px] leading-4 text-accent-red">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" aria-hidden="true" />
            <span className="min-w-0 break-words">{errorMessage}</span>
          </p>
        )}

        {installed && !running && (
          <div className="space-y-1.5">
            <p className="text-[11px] leading-4 text-text-secondary">
              模型：
              <span className="font-medium text-text-primary">{status.model}</span>
              <span className="text-text-muted"> · </span>
              {status.model_present ? '模型已就绪' : '首次使用时会自动下载模型'}
            </p>
            {(status.installed_files != null || status.installed_bytes != null) && (
              <p className="font-mono text-[10px] text-text-muted">
                {status.installed_files != null ? `${status.installed_files} 个文件` : ''}
                {status.installed_files != null && status.installed_bytes != null ? ' · ' : ''}
                {status.installed_bytes != null ? formatBytes(status.installed_bytes) : ''}
              </p>
            )}
          </div>
        )}

        {!installed && !running && (
          <p className="text-[11px] leading-4 text-text-secondary">
            {status.wheels} 个组件文件 · 约 {formatBytes(status.pack_bytes)} · 下载完成后 Whisper
            完全在本机运行。
          </p>
        )}

        <p className="text-[10px] leading-4 text-text-muted">
          {installed
            ? '组件位于应用的用户数据目录，卸载后会一并回收。'
            : '需要联网下载，组件会写入应用的用户数据目录。'}
        </p>
        {status.install_dir && (
          <p className="truncate font-mono text-xs text-text-muted" title={status.install_dir}>
            {status.install_dir}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          {!installed && (
            <button
              type="button"
              onClick={() => void runAction('install')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-accent-blue/30 bg-accent-blue/15 px-3 py-1.5 text-xs font-medium text-accent-blue transition-colors hover:bg-accent-blue/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue/40 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {busy ? '安装中…' : installLabel}
            </button>
          )}
          {installed && (
            <button
              type="button"
              onClick={handleUninstall}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-bg-hover px-2.5 py-1 text-[11px] font-medium text-text-secondary transition-colors hover:border-accent-red/40 hover:text-accent-red focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-red/40 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {pending === 'uninstall' ? (
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
              ) : (
                <Trash2 className="h-3 w-3" aria-hidden="true" />
              )}
              卸载
            </button>
          )}
        </div>
      </GradientCard>
    </div>
  )
}
