const KEY = 'fact_client_id'

/** Anonymous per-device id (no login, D-025). */
export function getClientId(): string {
  try {
    const existing = localStorage.getItem(KEY)
    if (existing) return existing
    const id = crypto.randomUUID()
    localStorage.setItem(KEY, id)
    return id
  } catch {
    return crypto.randomUUID()
  }
}
