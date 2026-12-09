import type { CheckRequest, ComplaintDraft, Job, PresignedUpload } from './types'
import {
  fixtureComplaint,
  fixtureCreateCheck,
  fixtureGetJob,
  fixtureShare,
  fixtureSharedJob,
  fixtureUploadUrl,
} from './fixtures'

const fixturesOn = () => import.meta.env.VITE_USE_FIXTURES === '1'
const baseUrl = () => (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${baseUrl()}${path}`, {
    ...init,
    // Content-Type only when there is a body: avoids a CORS preflight on GETs
    headers: init?.body ? { 'Content-Type': 'application/json', ...init.headers } : init?.headers,
  })
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') msg = body.detail
      else if (typeof body?.error === 'string') msg = body.error
    } catch {
      /* keep default message */
    }
    throw new Error(msg)
  }
  return (await res.json()) as T
}

const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body) })

export async function createCheck(body: CheckRequest): Promise<{ job_id: string }> {
  if (fixturesOn()) return fixtureCreateCheck(body)
  return post('/check', body)
}

export async function getJob(id: string): Promise<Job> {
  if (fixturesOn()) return fixtureGetJob(id)
  return request(`/jobs/${encodeURIComponent(id)}`)
}

export async function getUploadUrl(file: File): Promise<PresignedUpload> {
  if (fixturesOn()) return fixtureUploadUrl(file)
  return post('/uploads', { filename: file.name, content_type: file.type, size: file.size })
}

/** Presigned POST: fields first, file last. Returns the upload_key. */
export async function uploadFile(file: File, presign: PresignedUpload): Promise<string> {
  if (fixturesOn()) return presign.upload_key
  const form = new FormData()
  Object.entries(presign.fields).forEach(([k, v]) => form.append(k, v))
  form.append('file', file)
  const res = await fetch(presign.url, { method: 'POST', body: form })
  if (!res.ok) throw new Error(`Upload failed (${res.status})`)
  return presign.upload_key
}

export async function createShare(job_id: string): Promise<{ share_url: string }> {
  if (fixturesOn()) return fixtureShare(job_id)
  return post('/share', { job_id })
}

export async function getShare(token: string): Promise<Job> {
  if (fixturesOn()) return fixtureSharedJob(token)
  return request(`/s/${encodeURIComponent(token)}`)
}

export async function draftComplaint(job_id: string, line_no: number): Promise<ComplaintDraft> {
  if (fixturesOn()) return fixtureComplaint()
  return post('/complaint', { job_id, line_no })
}
