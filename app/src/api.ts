// Typed access to the engine (tools/engine.py). Same origin in the app; vite proxies in dev.

export type Stage = 'new' | 'prepped' | 'planned' | 'replanned' | 'review' | 'notes' | 'finishing' | 'approved' | 'dropped'

export interface QueueItem {
  id: string; cmd: string[]; status: 'queued' | 'running' | 'done' | 'failed'
  added: number; started?: number; ended?: number; result?: string; not_before?: number
  size?: number; eta?: number; eta_left?: number
}
export interface Queue {
  worker: number | null; items: QueueItem[]; paused: boolean; ignore_adobe: boolean
  waiting: string | null; clears_in: number
}
export interface Job { pid: number; kind: string; vid: string; client: string; step: string; done: number; total: number
  model: string; started: number; cpu?: number; ram?: number; paused?: boolean; stopping?: boolean }
export interface Gpu { name: string; util: number | null; mem_used: number | null; mem_total: number | null; temp: number | null; power: number | null }
export interface VideoRow {
  client: string; vid: string; title: string; type: string; stage: Stage; next: string; final: string | null; footage: string
  latest: { name: string; url: string | null; sec: number; I: number | null; mtime: number } | null
  renders: number; notes: number; updated: number
  route?: string; score?: number | null  // moment shorts (from a long video): their rating
}
export interface Attention { kind: 'failed' | 'waiting' | 'gpu' | 'review'; text: string; detail?: string; id?: string; client?: string; vid?: string; route?: string }
export interface NextUp { kind: 'claude' | 'you' | 'auto'; text: string; client?: string; vid?: string; title?: string; route?: string }
export interface Overview {
  t: number; videos: VideoRow[]; attention: Attention[]; next: NextUp[]
  done: { what: string; t: number; client: string; vid: string; file: string | null; route?: string }[]
  clients: { client: string; label: string; videos: number; approved: number; review: number; working: number }[]
  queue: Queue; jobs: Job[]; gpu: Gpu | null; ollama: { up: boolean; models: { name: string; size: number; size_vram?: number }[] }
  cpu: number; ram_used: number; ram_total: number; adobe: string | null; gpu_others: string[]
  coordinator: { state: 'active' | 'idle' | 'offline' | 'off'; last: number; app_running: boolean }
  lessons: number
  library: { total: number; ok: number; kinds: Record<string, { total: number; ok: number }>; fonts: string[] }
}
export interface Note { id: string; version: number; n: number; ts: number; text: string; finalizing?: boolean; cut_approved?: boolean }
export interface Render { name: string; v: number; stage: 'cut' | 'finish' | 'full'; url: string | null; sec: number; I: number | null; TP: number | null; LRA: number | null; mtime: number; plan: string }
export interface Video extends Omit<VideoRow, 'latest' | 'renders' | 'notes'> {
  plan: string; renders: Render[]; notes: Note[]; events: { t: number; what: string }[]
  assets: { kind: string; file: string; name: string; license: string; ok: boolean; count: number }[]
  clips: { name: string; sec: number; kind: string; used: number; url: string; text: string }[]
  photos: { name: string; used: number; url: string }[]
  fonts: string[]; excluded: Record<string, string>
  moment?: Moment | null
  recommend?: { file: string; name: string; kind: string; for: string; license: string; ok: boolean; sec: string; shared: string[] }[]
  map: { clips?: Record<string, { summary?: string; caption?: string; silent?: boolean }>; photos?: Record<string, { caption?: string }> } | null
}
export interface Moment { video: string; start: number; end: number; score: number; signals: Record<string, number>; reasons: string[]; rank: number; of: number }
export interface ClipRun { video: string; sec: number; rated: number; cap: number; ts: number; moments: { vid: string | null; start: number; end: number; score: number; reasons: string[] }[] }
export interface CatalogRow { kind: string; category: string; tags: string; sec: string; res: string; audio: string; path: string; license: string; safe: string }

async function j<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  const body = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(body.error || body.result || `${r.status}`)
  return body as T
}
const post = <T,>(url: string, body: unknown) =>
  j<T>(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  overview: () => j<Overview>('/api/overview'),
  video: (c: string, v: string) => j<Video>(`/api/video/${encodeURIComponent(c)}/${encodeURIComponent(v)}`),
  library: () => j<{ summary: Overview['library']; rows: CatalogRow[] }>('/api/library'),
  doc: (path: string) => j<{ path: string; text: string }>(`/api/doc?path=${encodeURIComponent(path)}`),
  note: (client: string, vid: string, version: number, text: string, approve = false) => post<Note>('/api/notes', { client, vid, version, text, approve }),
  instruct: (c: string, v: string, text: string) => post<{ result: string; done?: string[]; unsupported?: string[] }>(`/api/edit/${encodeURIComponent(c)}/${encodeURIComponent(v)}/instruct`, { text }),
  render: (c: string, v: string) => post<{ result: string }>(`/api/edit/${encodeURIComponent(c)}/${encodeURIComponent(v)}/render`, {}),
  queue: (action: string, id = '', value: string | boolean = '') => post<{ result: string }>('/api/queue', { action, id, value }),
  job: (pid: number, action: string) => post<{ result: string }>('/api/job', { pid, action }),
  health: () => j<{ ready: boolean; rows: { key: string; label: string; level: 'ok' | 'warn' | 'bad'; text: string; fix: string }[] }>('/api/health'),
  settings: (b: { coordinator?: boolean }) => post<{ coordinator: boolean }>('/api/settings', b),
  phoneSetup: () => post<{ result: string }>('/api/phone/setup', {}),
  open: (path: string) => post<{ result: string }>('/api/open', { path }),
  unload: (model: string) => post<{ result: string }>('/api/ollama/unload', { model }),
  annotate: (b: { client: string; vid: string; version: number; t: number; png: string; w: number; h: number }) =>
    post<{ text: string; image: string; path: string }>('/api/annotate', b),
  phone: () => j<{ configured: boolean; topic: string | null; url: string | null; user: string | null }>('/api/phone'),
  phoneTest: () => post<{ result: string }>('/api/phone/test', {}),
}

// Electron bridge (electron/preload.cjs); absent in a plain browser.
export interface AexoBridge { notify(title: string, body: string): void; popOut(route: string): void
  setAutostart(on: boolean): Promise<boolean>; getAutostart(): Promise<boolean>; restartEngine?(): Promise<boolean>; platform: string }
declare global { interface Window { aexo?: AexoBridge } }
