import { Component, type ReactNode } from 'react'

interface State {
  broken: boolean
}

/** One simple boundary around the thread so a bad payload never blanks the app. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { broken: false }

  static getDerivedStateFromError(): State {
    return { broken: true }
  }

  render() {
    if (!this.state.broken) return this.props.children
    return (
      <div role="alert" className="rounded-lg border bg-card p-4 text-[15px]">
        <p className="font-medium">This answer could not be shown.</p>
        <p className="mt-1 text-muted-foreground">Start a new check, or reload the page.</p>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="mt-3 min-h-10 rounded-md border px-3 text-[14px] font-medium hover:bg-secondary"
        >
          Reload
        </button>
      </div>
    )
  }
}
