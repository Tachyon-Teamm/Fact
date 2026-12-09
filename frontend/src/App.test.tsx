import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import limits from '@config/limits.json'
import claimsDone from '@fixtures/job_done_claims.json'
import jobRunning from '@fixtures/job_running.json'
import type { Job } from '@/api/types'

const api = {
  createCheck: vi.fn(),
  getJob: vi.fn(),
  getUploadUrl: vi.fn(),
  uploadFile: vi.fn(),
  createShare: vi.fn(),
  getShare: vi.fn(),
  draftComplaint: vi.fn(),
  getHealth: vi.fn(),
  apiBase: vi.fn(),
}
vi.mock('@/api/client', () => api)
const { AppRoutes } = await import('./App')

const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const renderAt = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  )

describe('chat flow', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    localStorage.clear()
    Object.values(api).forEach((f) => f.mockReset())
  })
  afterEach(() => vi.useRealTimers())

  it('empty state: title, subtitle and an example chip that fills the composer', async () => {
    renderAt('/')
    expect(screen.getByRole('heading', { name: 'Is this true?' })).toBeInTheDocument()
    expect(screen.getByText(/We check it against official sources only/)).toBeInTheDocument()
    fireEvent.click(screen.getAllByTestId('example-chip')[0])
    expect((screen.getByRole('textbox') as HTMLTextAreaElement).value.length).toBeGreaterThan(0)
  })

  it('sends text, shows live steps, then one verdict; saves history', async () => {
    api.createCheck.mockResolvedValue({ job_id: 'j1' })
    api.getJob.mockResolvedValueOnce(jobRunning as unknown as Job).mockResolvedValue(claimsDone as unknown as Job)
    renderAt('/')
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Government is giving Rs 5000 to every woman' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await tick(0)
    expect(api.createCheck).toHaveBeenCalledWith(
      expect.objectContaining({ text: 'Government is giving Rs 5000 to every woman', url: null }),
    )
    expect(screen.getByTestId('user-message')).toHaveTextContent('Government is giving Rs 5000')
    expect(screen.getByText('Reading your input')).toBeInTheDocument()
    await tick(limits.poll_interval_ms)
    expect(screen.getAllByTestId('verdict-badge')).toHaveLength(1)
    await tick(limits.poll_interval_ms * 3)
    expect(screen.getAllByTestId('verdict-badge')).toHaveLength(1)
    expect(JSON.parse(localStorage.getItem('fact_history')!)[0].job_id).toBe('j1')
  })

  it('shows Job.error instead of a spinner', async () => {
    api.createCheck.mockResolvedValue({ job_id: 'j2' })
    api.getJob.mockResolvedValue({ job_id: 'j2', status: 'error', steps: [], result: null, error: "We couldn't read that file. Try a clearer photo." })
    renderAt('/')
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await tick(0)
    expect(screen.getByText("We couldn't read that file. Try a clearer photo.")).toBeInTheDocument()
  })

  it('"Still checking…" + Retry after 60 s', async () => {
    api.createCheck.mockResolvedValue({ job_id: 'j3' })
    api.getJob.mockResolvedValue(jobRunning as unknown as Job)
    renderAt('/')
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await tick(0)
    await tick(61_000)
    expect(screen.getByText('Still checking…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })

  it('uploads a picked file then checks it by upload_key', async () => {
    api.getUploadUrl.mockResolvedValue({ upload_key: 'uploads/k.jpg', url: 'u', fields: {} })
    api.uploadFile.mockResolvedValue('uploads/k.jpg')
    api.createCheck.mockResolvedValue({ job_id: 'j4' })
    api.getJob.mockResolvedValue(jobRunning as unknown as Job)
    renderAt('/')
    const f = new File(['x'], 'bill.jpg', { type: 'image/jpeg' })
    fireEvent.change(screen.getByTestId('file-input'), { target: { files: [f] } })
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await tick(0)
    expect(api.createCheck).toHaveBeenCalledWith(
      expect.objectContaining({ upload_key: 'uploads/k.jpg', content_type: 'image/jpeg' }),
    )
    expect(screen.getByTestId('user-message').querySelector('img')).not.toBeNull()
  })
})

describe('review fixes', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    localStorage.clear()
    Object.values(api).forEach((f) => f.mockReset())
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  const uploadImage = async () => {
    let n = 0
    vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:t${++n}`)
    const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    api.getUploadUrl.mockResolvedValue({ upload_key: 'uploads/k.jpg', url: 'u', fields: {} })
    api.uploadFile.mockResolvedValue('uploads/k.jpg')
    api.createCheck.mockResolvedValue({ job_id: 'j5' })
    api.getJob.mockResolvedValue(jobRunning as unknown as Job)
    const view = renderAt('/')
    fireEvent.change(screen.getByTestId('file-input'), { target: { files: [new File(['x'], 'bill.jpg', { type: 'image/jpeg' })] } })
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'is this right? https://x.com/p/1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await tick(0)
    const threadUrl = screen.getByTestId('user-message').querySelector('img')!.getAttribute('src')!
    return { view, revoke, threadUrl }
  }

  it('revokes thread preview URLs on New check', async () => {
    const { revoke, threadUrl } = await uploadImage()
    expect(revoke).not.toHaveBeenCalledWith(threadUrl)
    fireEvent.click(screen.getAllByRole('button', { name: 'New check' })[0])
    expect(revoke).toHaveBeenCalledWith(threadUrl)
  })

  it('revokes thread preview URLs on unmount', async () => {
    const { view, revoke, threadUrl } = await uploadImage()
    view.unmount()
    expect(revoke).toHaveBeenCalledWith(threadUrl)
  })

  it('sends a URL typed next to an attached file as url', async () => {
    await uploadImage()
    expect(api.createCheck).toHaveBeenCalledWith(
      expect.objectContaining({ upload_key: 'uploads/k.jpg', url: 'https://x.com/p/1', text: 'is this right? https://x.com/p/1' }),
    )
  })

  it('offers a Sources button on the answer when the right panel is hidden (bills too)', async () => {
    api.createCheck.mockResolvedValue({ job_id: 'j6' })
    api.getJob.mockResolvedValue(claimsDone as unknown as Job)
    renderAt('/')
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await tick(0)
    fireEvent.click(screen.getByRole('button', { name: 'Sources' }))
    await tick(0)
    expect(screen.getByRole('dialog')).toHaveTextContent('[SAMPLE] No such scheme has been announced')
  })
})

describe('share view /s/:token', () => {
  beforeEach(() => {
    vi.useRealTimers()
    Object.values(api).forEach((f) => f.mockReset())
  })

  it('renders the same cards read-only: no composer, no Share', async () => {
    api.getShare.mockResolvedValue(claimsDone as unknown as Job)
    renderAt('/s/tok123')
    expect(await screen.findByTestId('verdict-badge')).toHaveTextContent('FALSE')
    expect(api.getShare).toHaveBeenCalledWith('tok123')
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.queryByRole('button', { name: /Share/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Ask about this/ })).toBeNull()
  })
})
