import { useEffect, useState } from 'react'
import { apiBase, getHealth, type Health } from '@/api/client'

type State = { kind: 'checking' } | { kind: 'up'; h: Health } | { kind: 'down' }

/** Thin status line: is the checking engine (and, locally, the Ollama model) reachable? */
export function ModelStatus() {
  const [state, setState] = useState<State>({ kind: 'checking' })

  useEffect(() => {
    if (import.meta.env.VITE_USE_FIXTURES === '1') return
    let alive = true
    const tick = () =>
      Promise.resolve()
        .then(() => getHealth())
        .then((h) => {
          if (!h) throw new Error('no health')
          if (alive) setState({ kind: 'up', h })
        })
        .catch(() => alive && setState({ kind: 'down' }))
    tick()
    const id = window.setInterval(tick, 10000)
    return () => {
      alive = false
      window.clearInterval(id)
    }
  }, [])

  if (import.meta.env.VITE_USE_FIXTURES === '1') return null
  let dot = 'bg-muted-foreground'
  let text = 'Connecting to the checking engine…'
  if (state.kind === 'down') {
    dot = 'bg-red-600'
    text = `Engine offline at ${apiBase()}. Start it with run_local.ps1`
  } else if (state.kind === 'up') {
    const { h } = state
    if (h.local && h.model_ready === false) {
      dot = 'bg-amber-500'
      text = `Engine running, but local model ${h.model} is not available in Ollama`
    } else {
      dot = 'bg-green-600'
      text = h.local ? `Local model online: ${h.model}` : `Engine online: ${h.model}`
    }
  }
  return (
    <div role="status" className="flex h-7 shrink-0 items-center gap-2 border-b px-4 text-xs text-muted-foreground">
      <span aria-hidden className={`size-2 rounded-full ${dot}`} />
      <span className="truncate">{text}</span>
    </div>
  )
}
