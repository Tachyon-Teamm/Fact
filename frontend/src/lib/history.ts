export interface HistoryEntry {
  job_id: string
  preview: string
  at: number
}

const KEY = 'fact_history'
const MAX_ENTRIES = 50
const PREVIEW_CHARS = 120

export function loadHistory(): HistoryEntry[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(raw) ? raw.filter((e) => e && typeof e.job_id === 'string') : []
  } catch {
    return []
  }
}

export function addHistory(entry: HistoryEntry): HistoryEntry[] {
  const preview = entry.preview.length > PREVIEW_CHARS ? `${entry.preview.slice(0, PREVIEW_CHARS - 1)}…` : entry.preview
  const next = [{ ...entry, preview }, ...loadHistory().filter((e) => e.job_id !== entry.job_id)].slice(0, MAX_ENTRIES)
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    /* storage full or blocked: history is best effort */
  }
  return next
}
