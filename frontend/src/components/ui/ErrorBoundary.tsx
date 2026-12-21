import { Component, type ErrorInfo, type ReactNode } from 'react'
import { AlertTriangle } from 'lucide-react'

/** Contains rendering errors to the page that caused them, so the shell and navigation keep working. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Page error', error, info.componentStack)
  }

  componentDidUpdate(prev: { resetKey?: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null })
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div role="alert" className="card flex flex-col items-center gap-3 p-10 text-center">
        <AlertTriangle className="h-7 w-7 text-critical" />
        <p className="text-sm font-medium">This page failed to render</p>
        <p className="max-w-lg text-xs text-fg-2">{this.state.error.message}</p>
        <button className="rounded-lg border border-line px-3 py-1.5 text-sm hover:border-primary" onClick={() => this.setState({ error: null })}>Try again</button>
      </div>
    )
  }
}
