import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import LocalAsrPackCard from './LocalAsrPackCard'
import type { LocalAsrPackStatus } from '@/lib/api'

const apiMock = vi.hoisted(() => ({
  getLocalAsrPack: vi.fn(),
  installLocalAsrPack: vi.fn(),
  uninstallLocalAsrPack: vi.fn(),
}))

vi.mock('@/lib/api', () => ({
  api: apiMock,
}))

function makeStatus(overrides: Partial<LocalAsrPackStatus> = {}): LocalAsrPackStatus {
  return {
    schema: 1,
    pack_version: 'v1',
    install_dir: 'C:\\Users\\demo\\AppData\\Roaming\\chengzhu\\stt-pack',
    models_dir: 'C:\\Users\\demo\\AppData\\Roaming\\chengzhu\\stt-pack\\models',
    bundled: false,
    installed: false,
    importable: false,
    installed_at: null,
    installed_files: null,
    installed_bytes: null,
    needs_download: true,
    wheels: 24,
    pack_bytes: 91_000_000,
    model: 'base',
    model_present: false,
    models_cached: [],
    state: 'idle',
    phase: null,
    progress: 0,
    bytes: 0,
    total: 0,
    files_done: 0,
    files_total: 24,
    error: null,
    ...overrides,
  }
}

const READY: LocalAsrPackStatus = makeStatus({
  installed: true,
  importable: true,
  installed_at: '2025-01-01T00:00:00Z',
  installed_files: 24,
  installed_bytes: 120_000_000,
  needs_download: false,
  state: 'ready',
  model: 'base',
  model_present: true,
})

describe('LocalAsrPackCard', () => {
  beforeEach(() => {
    apiMock.getLocalAsrPack.mockReset()
    apiMock.installLocalAsrPack.mockReset()
    apiMock.uninstallLocalAsrPack.mockReset()
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('renders nothing when the installer already bundles the runtime', async () => {
    apiMock.getLocalAsrPack.mockResolvedValue(
      makeStatus({ bundled: true, installed: true, importable: true, needs_download: false, state: 'ready' }),
    )

    render(<LocalAsrPackCard />)

    await waitFor(() => expect(apiMock.getLocalAsrPack).toHaveBeenCalledTimes(1))
    expect(screen.queryByTestId('local-asr-pack-card')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('shows the download size on the one-click button and starts the install', async () => {
    apiMock.getLocalAsrPack.mockResolvedValue(makeStatus())
    apiMock.installLocalAsrPack.mockResolvedValue(
      makeStatus({ state: 'downloading', phase: 'wheels', total: 91_000_000, files_done: 0, files_total: 24 }),
    )

    render(<LocalAsrPackCard model="base" />)

    const primary = await screen.findByRole('button', { name: '下载并安装（约 86.8 MB）' })
    expect(screen.getByText(/24 个组件文件/)).toBeInTheDocument()
    expect(screen.getByText(/需要联网下载，组件会写入应用的用户数据目录/)).toBeInTheDocument()
    expect(screen.getByTitle('C:\\Users\\demo\\AppData\\Roaming\\chengzhu\\stt-pack')).toBeInTheDocument()

    fireEvent.click(primary)

    await waitFor(() => expect(apiMock.installLocalAsrPack).toHaveBeenCalledWith('base'))
    expect(await screen.findByText('正在下载组件（0/24）')).toBeInTheDocument()
  })

  it('renders byte progress while downloading wheels and an indeterminate bar for the model phase', async () => {
    apiMock.getLocalAsrPack.mockResolvedValueOnce(
      makeStatus({
        state: 'downloading',
        phase: 'wheels',
        total: 50_000_000,
        bytes: 12_500_000,
        progress: 0.25,
        files_done: 7,
        files_total: 24,
      }),
    )

    const first = render(<LocalAsrPackCard />)

    expect(await screen.findByText('正在下载组件（7/24）')).toBeInTheDocument()
    expect(screen.getByText('11.9 MB / 47.7 MB')).toBeInTheDocument()
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '25')
    expect(screen.getByRole('button', { name: '安装中…' })).toBeDisabled()

    first.unmount()

    apiMock.getLocalAsrPack.mockResolvedValue(
      makeStatus({ state: 'installing', phase: 'model', model: 'small', total: 0, bytes: 0 }),
    )

    render(<LocalAsrPackCard />)

    expect(await screen.findByText('正在下载 small 语音模型')).toBeInTheDocument()
    expect(screen.getByRole('progressbar')).not.toHaveAttribute('aria-valuenow')
  })

  it('shows the backend error and retries the download', async () => {
    apiMock.getLocalAsrPack.mockResolvedValue(
      makeStatus({ state: 'error', error: '下载失败：连接被重置（wheels 12/24）' }),
    )
    apiMock.installLocalAsrPack.mockResolvedValue(
      makeStatus({ state: 'downloading', phase: 'wheels', total: 1_000_000, files_done: 0, files_total: 24 }),
    )

    render(<LocalAsrPackCard />)

    expect(await screen.findByText(/下载失败：连接被重置（wheels 12\/24）/)).toBeInTheDocument()
    expect(screen.getByText('下载失败')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '重试' }))

    await waitFor(() => expect(apiMock.installLocalAsrPack).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('正在下载组件（0/24）')).toBeInTheDocument()
  })

  it('offers 卸载 in the ready state and uninstalls after confirmation', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
    apiMock.getLocalAsrPack.mockResolvedValue(READY)
    apiMock.uninstallLocalAsrPack.mockResolvedValue(makeStatus())

    render(<LocalAsrPackCard />)

    expect(await screen.findByText('已安装')).toBeInTheDocument()
    expect(screen.getByText(/模型已就绪/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '卸载' }))

    expect(confirmSpy).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(apiMock.uninstallLocalAsrPack).toHaveBeenCalledTimes(1))
    expect(await screen.findByRole('button', { name: '下载并安装（约 86.8 MB）' })).toBeInTheDocument()
  })

  it('polls the status while installing and stops once the pack is ready', async () => {
    vi.useFakeTimers()
    apiMock.getLocalAsrPack.mockResolvedValueOnce(
      makeStatus({ state: 'downloading', phase: 'wheels', total: 1000, bytes: 500, progress: 0.5, files_done: 3 }),
    )
    apiMock.getLocalAsrPack.mockResolvedValue(READY)

    render(<LocalAsrPackCard />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    expect(apiMock.getLocalAsrPack).toHaveBeenCalledTimes(1)
    expect(screen.getByText('正在下载组件（3/24）')).toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1500)
    })

    expect(apiMock.getLocalAsrPack).toHaveBeenCalledTimes(2)
    expect(screen.getByText('已安装')).toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000)
    })

    expect(apiMock.getLocalAsrPack).toHaveBeenCalledTimes(2)
  })
})
