import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { refreshAccessToken, tokenStore } from './api'
import { useAuth } from './auth'

type Listener = (msg: WsMessage) => void
export interface WsMessage { channel: 'stream' | 'notifications' | 'jobs' | 'system'; type: string; data: any }

interface WsState { status: 'connecting' | 'open' | 'closed'; subscribe: (fn: Listener) => () => void }
const WsContext = createContext<WsState | null>(null)

/** One authenticated WebSocket per session with exponential-backoff reconnect. */
export function WsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const qc = useQueryClient()
  const [status, setStatus] = useState<WsState['status']>('closed')
  const listeners = useRef(new Set<Listener>())

  useEffect(() => {
    if (!user) return
    let ws: WebSocket | null = null
    let stopped = false
    let attempt = 0
    let timer: ReturnType<typeof setTimeout>

    const connect = async () => {
      let token = tokenStore.get()
      if (!token) token = await refreshAccessToken()
      if (!token || stopped) return
      setStatus('connecting')
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}`)
      ws.onopen = () => { attempt = 0; setStatus('open') }
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data) as WsMessage
        if (msg.channel === 'notifications') {
          qc.invalidateQueries({ queryKey: ['notifications'] })
          if (msg.type === 'alert') qc.invalidateQueries({ queryKey: ['alerts'] })
        }
        if (msg.channel === 'jobs' && msg.type !== 'job_progress') {
          qc.invalidateQueries({ queryKey: ['jobs'] })
          qc.invalidateQueries({ queryKey: ['ml'] })
        }
        listeners.current.forEach((fn) => fn(msg))
      }
      ws.onclose = async (ev) => {
        setStatus('closed')
        if (stopped) return
        if (ev.code === 4401) await refreshAccessToken()
        attempt += 1
        timer = setTimeout(connect, Math.min(30000, 1000 * 2 ** Math.min(attempt, 5)))
      }
    }
    connect()
    const ping = setInterval(() => { if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'ping' })) }, 25000)
    return () => { stopped = true; clearTimeout(timer); clearInterval(ping); ws?.close() }
  }, [user, qc])

  const subscribe = (fn: Listener) => { listeners.current.add(fn); return () => { listeners.current.delete(fn) } }
  return <WsContext.Provider value={{ status, subscribe }}>{children}</WsContext.Provider>
}

export function useWs() {
  const ctx = useContext(WsContext)
  if (!ctx) throw new Error('useWs outside WsProvider')
  return ctx
}

export function useWsListener(fn: Listener, deps: unknown[] = []) {
  const { subscribe } = useWs()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => subscribe(fn), deps)
}
