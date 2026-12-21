import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ApiError, errorMessage } from './lib/api'
import { AuthProvider } from './lib/auth'
import { ThemeProvider } from './lib/theme'
import { WsProvider } from './lib/ws'
import { ToastProvider, notify } from './components/ui/toast'
import App from './App'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      retry: (count, err) => !(err instanceof ApiError && [401, 403, 404, 422].includes(err.status)) && count < 2,
    },
    mutations: {
      // Any action that fails without its own handler still tells the user, in plain language.
      onError: (err) => { if (!(err instanceof ApiError && err.status === 401)) notify({ tone: 'error', title: 'That action could not be completed', message: errorMessage(err) }) },
    },
  },
})

// Uncaught errors never reach users as code: they get one friendly notification instead (details stay in the
// developer console in development builds only).
let lastGlobal = 0
function friendlyFailure(reason: unknown) {
  if (import.meta.env.DEV) console.error(reason)
  if (reason instanceof ApiError) return // API failures are already reported where the request was made
  if (Date.now() - lastGlobal < 8000) return
  lastGlobal = Date.now()
  notify({ tone: 'error', title: 'Something went wrong', message: errorMessage(reason) })
}
window.addEventListener('error', (e) => { if (e.error) { e.preventDefault(); friendlyFailure(e.error) } })
window.addEventListener('unhandledrejection', (e) => { e.preventDefault(); friendlyFailure(e.reason) })

// Motion helpers, all skipped when the user prefers reduced motion:
//  - a ripple from the press point on every button;
//  - containers rise into view the first time they scroll into the viewport.
const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
if (!calm) {
  document.addEventListener('pointerdown', (e) => {
    const btn = (e.target as Element | null)?.closest?.('button, a.btn, [role="tab"]') as HTMLElement | null
    if (!btn || (btn as HTMLButtonElement).disabled || btn.closest('[data-no-ripple]')) return
    const r = btn.getBoundingClientRect()
    const size = Math.max(r.width, r.height) * 2.2
    const dot = document.createElement('span')
    dot.className = 'ripple-dot'
    dot.style.cssText = `width:${size}px;height:${size}px;left:${e.clientX - r.left - size / 2}px;top:${e.clientY - r.top - size / 2}px`
    if (getComputedStyle(btn).position === 'static') btn.style.position = 'relative'
    btn.classList.add('ripple-host')
    btn.appendChild(dot)
    dot.addEventListener('animationend', () => dot.remove())
  }, { passive: true })

  const io = new IntersectionObserver((entries) => {
    for (const en of entries) if (en.isIntersecting) { en.target.classList.add('revealed'); io.unobserve(en.target) }
  }, { threshold: 0.08, rootMargin: '0px 0px -30px 0px' })
  const watch = (root: ParentNode) => root.querySelectorAll?.('main .card:not(.reveal-ready)').forEach((el) => {
    const r = el.getBoundingClientRect()
    el.classList.add('reveal-ready')
    if (r.top < window.innerHeight) { el.classList.add('revealed'); return } // already on screen: page transition covers it
    io.observe(el)
  })
  let queued = false
  new MutationObserver(() => {
    if (queued) return
    queued = true
    requestAnimationFrame(() => { queued = false; watch(document) })
  }).observe(document.body, { childList: true, subtree: true })
}

// Cursor-following light on containers: one passive listener writes the pointer position into the hovered card.
document.addEventListener('pointermove', (e) => {
  const card = (e.target as Element | null)?.closest?.('.card') as HTMLElement | null
  if (!card) return
  const r = card.getBoundingClientRect()
  card.style.setProperty('--mx', `${e.clientX - r.left}px`)
  card.style.setProperty('--my', `${e.clientY - r.top}px`)
}, { passive: true })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <ThemeProvider>
            <WsProvider>
              <ToastProvider>
                <App />
              </ToastProvider>
            </WsProvider>
          </ThemeProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
