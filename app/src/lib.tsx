import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, type Overview, type QueueItem } from './api'

// ---------- formatting ----------
export const ago = (ts?: number) => {
  if (!ts) return ''
  const s = Date.now() / 1000 - ts
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}
export const dur = (s: number) => s < 60 ? `${Math.max(1, Math.round(s))} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`
export const tc = (s: number) => { const m = Math.floor(s / 60); return `${String(m).padStart(2, '0')}:${(s % 60).toFixed(1).padStart(4, '0')}` }
export const gb = (mb?: number | null) => mb == null ? '–' : (mb / 1024).toFixed(1)
export const bytes = (b: number) => b > 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round(b / 1e3)} KB`
export const hhmm = (ts: number) => new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
export const jobName = (i: QueueItem) => `${i.cmd[0]} · ${i.cmd.slice(1).map(x => x.split(/[\\/]/).pop()).join(' ')}`

// ---------- storage (per-viewer conveniences only) ----------
export function stored<T>(key: string, fallback: T): T {
  try { const v = localStorage.getItem(key); return v ? JSON.parse(v) as T : fallback } catch { return fallback }
}
export function store(key: string, v: unknown) { try { localStorage.setItem(key, JSON.stringify(v)) } catch { /* private mode */ } }

// ---------- chime (synthesised, no asset) ----------
export function chime(kind: 'done' | 'failed') {
  if (!stored('aexo.chime', true)) return
  try {
    const ctx = new AudioContext()
    const notes = kind === 'done' ? [1318.5, 1975.5] : [659.3, 523.3]
    notes.forEach((f, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain()
      o.type = 'sine'; o.frequency.value = f
      const t = ctx.currentTime + i * 0.13
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.06, t + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.6)
      o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 0.65)
    })
    setTimeout(() => ctx.close(), 1200)
  } catch { /* audio blocked until the first click */ }
}

// ---------- toast ----------
const ToastCtx = createContext<(m: string) => void>(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastHost({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState('')
  const t = useRef<number>(0)
  // problems stay until closed (UI audit 63); other messages stay long enough to read
  const bad = /fail|error|can't|cannot|couldn't|could not|refus|not found|unknown|missing|too (big|long)|interrupted|isn't/i.test(msg)
  const show = useCallback((m: string) => {
    setMsg(m); clearTimeout(t.current)
    if (!/fail|error|can't|cannot|couldn't|could not|refus|not found|unknown|missing|too (big|long)|interrupted|isn't/i.test(m))
      t.current = window.setTimeout(() => setMsg(''), Math.min(9000, 2600 + 40 * m.length))
  }, [])
  return <ToastCtx.Provider value={show}>{children}{msg && <div className={`toast${bad ? ' bad' : ''}`} role={bad ? 'alert' : 'status'}>{msg}
    {bad && <button className="linkbtn" onClick={() => setMsg('')} style={{ marginLeft: 10 }}>Close</button>}</div>}</ToastCtx.Provider>
}

// ---------- live overview (polls every 3 s; notifies when queue jobs finish) ----------
const OvCtx = createContext<{ ov: Overview | null; refresh: () => void; error: string }>({ ov: null, refresh: () => {}, error: '' })
export const useOverview = () => useContext(OvCtx)
export function OverviewHost({ children }: { children: ReactNode }) {
  const [ov, setOv] = useState<Overview | null>(null)
  const [error, setError] = useState('')
  const seen = useRef<Map<string, string> | null>(null)
  const refresh = useCallback(async () => {
    try {
      const o = await api.overview()
      const prev = seen.current
      const now = new Map(o.queue.items.map(i => [i.id, i.status]))
      if (prev) for (const i of o.queue.items) {
        const was = prev.get(i.id)
        if (was && was !== i.status && (i.status === 'done' || i.status === 'failed')) {
          const title = i.status === 'done' ? `Done: ${jobName(i)}` : `Failed: ${jobName(i)}`
          window.aexo?.notify(title, i.result || '')
          chime(i.status === 'done' ? 'done' : 'failed')
        }
      }
      seen.current = now
      setOv(o); setError('')
    } catch (e) { setError(e instanceof Error ? e.message : 'engine not reachable') }
  }, [])
  useEffect(() => { refresh(); const t = setInterval(refresh, 3000); return () => clearInterval(t) }, [refresh])
  // a new build of the screens: reload by itself (the desktop app lives in the tray and the phone app stays open for days),
  // but never while you are typing something that isn't saved yet
  const build = useRef(0)
  useEffect(() => {
    const check = () => fetch('/api/build').then(r => r.json()).then(({ build: b }: { build: number }) => {
      if (!build.current) { build.current = b; return }
      const typing = [...document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('textarea, input[type=text], input[type=search]')].some(el => el.value.trim())
      if (b && b !== build.current && !typing) location.reload()
    }).catch(() => {})
    check(); const t = setInterval(check, 10000); return () => clearInterval(t)
  }, [])
  return <OvCtx.Provider value={{ ov, refresh, error }}>{children}</OvCtx.Provider>
}

// where a video opens: its review page
export const routeOf = (v: { client?: string; vid?: string; route?: string }) => v.route || `video/${v.client}/${v.vid}`

// ---------- tabs ----------
export interface Tab { id: string; route: string; title: string }
export const titleOf = (route: string): string => {
  const [p, a, b] = route.split('/')
  return ({ home: 'Home', work: a ? `Work · ${a}` : 'Work', queue: 'Queue',
    edit: b ? `Edit · ${decodeURIComponent(b).replace(/-/g, ' ')}` : 'Editor', library: 'Library', system: 'Settings', settings: 'Settings', doc: decodeURIComponent(route.slice(4)).split('/').pop() || 'Doc' } as Record<string, string>)[p]
    ?? (p === 'video' ? decodeURIComponent(b || '').replace(/-/g, ' ') : route)
}
export function useTabs() {
  const initial = location.hash.slice(1)
  const [tabs, setTabs] = useState<Tab[]>(() => initial ? [{ id: 't0', route: initial, title: titleOf(initial) }]
    : stored<Tab[]>('aexo.tabs', [{ id: 't0', route: 'home', title: 'Home' }]))
  const [active, setActive] = useState(() => initial ? 't0' : stored('aexo.active', 't0'))
  useEffect(() => { if (!initial) { store('aexo.tabs', tabs); store('aexo.active', active) } }, [tabs, active, initial])
  const cur = tabs.find(t => t.id === active) || tabs[0]
  useEffect(() => { if (cur) history.replaceState(null, '', `#${cur.route}`) }, [cur])
  const go = (route: string, newTab = false) => {
    const found = tabs.find(t => t.route === route)
    if (found) return setActive(found.id)
    if (newTab || !cur) { const id = `t${Date.now()}`; setTabs([...tabs, { id, route, title: titleOf(route) }]); return setActive(id) }
    setTabs(tabs.map(t => t.id === cur.id ? { ...t, route, title: titleOf(route) } : t))
  }
  const close = (id: string) => {
    const rest = tabs.filter(t => t.id !== id)
    if (!rest.length) rest.push({ id: `t${Date.now()}`, route: 'home', title: 'Home' })
    setTabs(rest)
    if (id === active) setActive(rest[Math.max(0, tabs.findIndex(t => t.id === id) - 1)]?.id || rest[0].id)
  }
  const move = (from: string, to: string) => {
    const a = tabs.findIndex(t => t.id === from), b = tabs.findIndex(t => t.id === to)
    if (a < 0 || b < 0 || a === b) return
    const next = [...tabs]; const [x] = next.splice(a, 1); next.splice(b, 0, x); setTabs(next)
  }
  return { tabs, cur, active, setActive, go, close, move }
}

// ---------- navigation context ----------
export const NavCtx = createContext<(route: string, newTab?: boolean) => void>(() => {})
export const useNav = () => useContext(NavCtx)
