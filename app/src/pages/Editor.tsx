import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { Copy, CopyPlus, FolderOpen, Pause, Play, Redo2, Save, Scissors, Send, Square, Trash2, Undo2, Wand2 } from 'lucide-react'
import { api } from '../api'
import { tc, useNav, useOverview, useToast } from '../lib'
import { Card, Empty, Head, STAGE } from '../ui'
import { DropZone } from '../drop'

// The editor (phase 7). The plan (edit.json) is the timeline: one layer per kind of thing, edited by hand or by
// telling the local model what to do. The preview plays light proxies of the source clips live, laid out like the
// render (4:3 picture on the 9:16 canvas, captions and titles in the bars); Render makes the real file in the queue.

type Keys = [number, number][]
type Zoom = number | [number, number] | Keys
interface Seg { type?: 'talk' | 'broll' | 'photo'; clip?: string; photo?: string; in?: number; out?: number; dur?: number; zoom?: Zoom
  x?: number; y?: number; vol?: number; vol_keys?: Keys; transition?: string; captions?: boolean; sfx?: { file: string; vol?: number; at?: number } }
interface Overlay { kind?: 'text' | 'image'; text?: string; file?: string; font?: string; pos?: string; size?: number; width?: number; opacity?: number; at?: number; dur?: number; watermark?: boolean }
interface Plan { title?: string; footage: string; segments: Seg[]; captions?: boolean; caption_style?: string; bleep?: boolean
  titles?: { text: string; at: number; dur: number; center?: boolean; font?: string }[]; sfx?: { file: string; at: number; vol?: number }[]
  overlays?: Overlay[]; music?: { file: string; vol?: number; duck?: number; start?: number; keys?: Keys }; [k: string]: unknown }
interface EditData { plan: Plan; clipwords: Record<string, [number, number, string][]>; clips: Record<string, { sec: number; url: string }>
  cut_locked: boolean; undo: number; latest: string | null; styles: string[]; positions: string[]; transitions: string[]; logo: string }
type Sel = { kind: 'seg' | 'sfx' | 'title' | 'overlay' | 'music'; i: number } | null

const segDur = (s: Seg) => s.type === 'photo' ? +(s.dur || 0) : +(s.out || 0) - +(s.in || 0)
const isKeys = (z: unknown): z is Keys => Array.isArray(z) && z.length > 0 && Array.isArray(z[0])
const lerpKeys = (k: Keys, t: number) => {
  if (t <= k[0][0]) return k[0][1]
  for (let i = 1; i < k.length; i++) if (t < k[i][0]) { const [t0, v0] = k[i - 1], [t1, v1] = k[i]; return v0 + (v1 - v0) * (t - t0) / Math.max(1e-3, t1 - t0) }
  return k[k.length - 1][1]
}
const zoomAt = (s: Seg, local: number) => {
  const z = s.zoom ?? 1
  if (isKeys(z)) return lerpKeys(z, local)
  if (Array.isArray(z)) return z[0] + (z[1] - z[0]) * Math.min(1, local / Math.max(0.01, segDur(s)))
  return +z
}
const timeline = (p: Plan) => { let t = 0; return p.segments.map((s, i) => { const a = t; t += segDur(s); return { a, b: t, i } }) }
// "logo" = the profile's logo (Settings -> Profiles), empty when it has none
const asset = (f: string, logo = '') => f === 'logo' ? (logo ? `/f/Assets/${encodeURI(logo)}` : '')
  : f.startsWith('@/') ? `/f/${encodeURI(f.slice(2))}` : `/f/Assets/${encodeURI(f)}`
const POS: Record<string, CSSProperties> = { tl: { left: '3.7%', top: '2%' }, tr: { right: '3.7%', top: '2%' }, bl: { left: '3.7%', bottom: '2%' },
  br: { right: '3.7%', bottom: '2%' }, top: { left: '50%', top: '2%', transform: 'translateX(-50%)' },
  bottom: { left: '50%', bottom: '2%', transform: 'translateX(-50%)' }, center: { left: '50%', top: '50%', transform: 'translate(-50%,-50%)' } }

interface FontFam { family: string; license: string; ok: boolean; files: { name: string; url: string; path: string }[] }
// one sound preview at a time: the first 15 s as a small mp3 (starts at once); play again or Stop to end it
let preview: HTMLAudioElement | null = null
let previewing = ''
const listeners = new Set<() => void>()
export function previewSound(path: string | null) {
  if (preview) { preview.pause(); preview = null }
  previewing = path && path !== previewing ? path : ''
  if (previewing) {
    preview = new Audio(`/api/preview?path=${encodeURIComponent(previewing)}`)
    preview.onended = () => { previewing = ''; preview = null; listeners.forEach(f => f()) }
    preview.play().catch(() => { previewing = ''; listeners.forEach(f => f()) })
  }
  listeners.forEach(f => f())
}
function usePreviewing() {
  const [, bump] = useState(0)
  useEffect(() => { const f = () => bump(x => x + 1); listeners.add(f); return () => { listeners.delete(f) } }, [])
  return previewing
}
const fontFamily = (path?: string) => path ? `af-${path.replace(/[^a-z0-9]/gi, '')}` : undefined
function useFontFaces(paths: (string | undefined)[]) {  // the preview shows the real font the render will use
  const key = [...new Set(paths.filter(Boolean))].sort().join('|')
  useEffect(() => { key.split('|').filter(Boolean).forEach(p => {
    const name = fontFamily(p)!
    if ([...document.fonts].some(f => f.family === name)) return
    new FontFace(name, `url(/f/Assets/${encodeURI(p)})`).load().then(f => document.fonts.add(f)).catch(() => {})
  }) }, [key])
}

export default function Editor({ client, vid }: { client?: string; vid?: string }) {
  return client && vid ? <EditorPage client={client} vid={vid} /> : <EditorHome />
}

// ---------------------------------------------------------------- the list + upload
function EditorHome() {
  const { ov } = useOverview()
  const go = useNav()
  const vids = (ov?.videos || []).filter(v => v.stage !== 'dropped').sort((a, b) => b.updated - a.updated)
  return <>
    <Head title="Editor," dim="say what you want." lede="Drop a video and tell the editor what to do with it, or open any video and edit its layers by hand. The local tools do the work; you judge the result." />
    <DropZone />
    <Card title="Open a video">
      {vids.length ? <ul className="list">{vids.slice(0, 40).map(v => <li key={v.client + v.vid} className="click" onClick={() => go(`edit/${v.client}/${v.vid}`, true)}>
        <span className="txt"><b>{v.title}</b><small>{v.client} · {v.latest ? `${v.latest.name} · ${tc(v.latest.sec)}` : 'not rendered yet'} · {STAGE[v.stage].label}</small></span></li>)}</ul>
        : <Empty>No videos yet: upload one.</Empty>}
    </Card>
  </>
}

// ---------------------------------------------------------------- the editor
function EditorPage({ client, vid }: { client: string; vid: string }) {
  const toast = useToast()
  const [d, setD] = useState<EditData | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [dirty, setDirty] = useState(false)
  const [sel, setSel] = useState<Sel>(null)
  const [t, setT] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [clip, setClipboard] = useState<Seg | null>(null)
  const [say, setSay] = useState('')
  const [busy, setBusy] = useState('')
  const [log, setLog] = useState<string[]>([])
  const [redo, setRedo] = useState<Plan[]>([])
  const [fonts, setFonts] = useState<FontFam[]>([])
  const [saveAs, setSaveAs] = useState<{ name: string; client: string } | null>(null)
  const { ov } = useOverview()
  const go = useNav()
  useEffect(() => { fetch('/api/fonts').then(r => r.json()).then(x => Array.isArray(x) && setFonts(x)).catch(() => {}) }, [])
  useEffect(() => () => previewSound(null), [])  // leaving the editor stops a sound preview
  const base = `/api/edit/${encodeURIComponent(client)}/${encodeURIComponent(vid)}`
  const load = () => fetch(base).then(r => r.json()).then((x: EditData & { error?: string }) => { if (x.error) { toast(x.error); return } setD(x); setPlan(x.plan); setDirty(false) })
  useEffect(() => { load() }, [client, vid]) // eslint-disable-line react-hooks/exhaustive-deps

  const tl = useMemo(() => plan ? timeline(plan) : [], [plan])
  const total = tl.length ? tl[tl.length - 1].b : 0
  const change = (f: (p: Plan) => void) => setPlan(p => { if (!p) return p; const n = structuredClone(p); f(n); setDirty(true); setRedo([]); return n })

  const post = async (path: string, body: unknown) => {
    const r = await fetch(base + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const j = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(j.error || `${r.status}`)
    return j
  }
  const doSaveAs = async () => {
    if (!plan || !saveAs) return
    try { const j = await post('/saveas', { plan, name: saveAs.name, client: saveAs.client }); toast(j.result); setSaveAs(null); go(`edit/${j.client}/${j.vid}`, true) }
    catch (e) { toast(e instanceof Error ? e.message : 'not saved') }
  }
  const save = async (why = 'edited by hand in the editor') => {
    if (!plan) return
    setBusy('save')
    try { const j = await post('/save', { plan, why }); setPlan(j.plan); setDirty(false); toast(j.cut_reopened ? 'Saved: the cut is reopened (picture changed)' : `Saved to ${client}/edits/${vid}/edit.json`); load() }
    catch (e) { toast(e instanceof Error ? e.message : 'not saved') } finally { setBusy('') }
  }
  const instruct = async () => {
    if (!say.trim()) return
    setBusy('ai')
    try {
      if (dirty) await post('/save', { plan, why: 'saved before an instruction' })
      const j = await post('/instruct', { text: say })
      setLog(l => [`“${say}”`, ...(j.done || []).map((x: string) => `✓ ${x}`), ...(j.unsupported || []).map((x: string) => `✗ ${x}`), ...l].slice(0, 30))
      if (j.plan) { setPlan(j.plan); setDirty(false) }
      setSay(''); load()
    } catch (e) { toast(e instanceof Error ? e.message : 'failed') } finally { setBusy('') }
  }
  const undo = async () => {
    if (dirty) { load(); return }  // unsaved edits: back to the saved plan
    try { const prev = plan; const j = await post('/undo', {}); if (prev) setRedo(r => [prev, ...r]); setPlan(j.plan); toast('Undone'); load() }
    catch (e) { toast(e instanceof Error ? e.message : 'nothing to undo') }
  }
  const render = async () => {
    try { if (dirty) await save(); const j = await post('/render', {}); toast(j.result) } catch (e) { toast(e instanceof Error ? e.message : 'failed') }
  }

  // ---- timeline actions (on the plan, saved with Save)
  const segAt = (time: number) => tl.find(x => time >= x.a && time < x.b) || tl[tl.length - 1]
  const split = () => change(p => {
    const x = timeline(p).find(x => t > x.a + 0.05 && t < x.b - 0.05); if (!x) return
    const s = p.segments[x.i], local = t - x.a, a = structuredClone(s), b = structuredClone(s)
    if (s.type === 'photo') { a.dur = +local.toFixed(3); b.dur = +(segDur(s) - local).toFixed(3) } else { a.out = b.in = +((s.in || 0) + local).toFixed(3) }
    delete b.sfx; delete b.transition
    p.segments.splice(x.i, 1, a, b)
  })
  const del = () => { if (!sel) return; change(p => {
    if (sel.kind === 'seg' && p.segments.length > 1) p.segments.splice(sel.i, 1)
    if (sel.kind === 'sfx') p.sfx?.splice(sel.i, 1)
    if (sel.kind === 'title') p.titles?.splice(sel.i, 1)
    if (sel.kind === 'overlay') p.overlays?.splice(sel.i, 1)
    if (sel.kind === 'music') delete p.music
  }); setSel(null) }
  const copy = () => { if (sel?.kind === 'seg' && plan) { setClipboard(structuredClone(plan.segments[sel.i])); toast('Copied the shot') } }
  const paste = () => { if (!clip) return; const at = sel?.kind === 'seg' ? sel.i + 1 : segAt(t).i + 1; change(p => p.segments.splice(at, 0, structuredClone(clip))) }
  const dup = () => { if (sel?.kind !== 'seg' || !plan) return; const s = structuredClone(plan.segments[sel.i]); change(p => p.segments.splice(sel.i + 1, 0, s)) }
  const redoStep = () => { const [n, ...rest] = redo; if (n) { setPlan(n); setDirty(true); setRedo(rest) } }

  useEffect(() => {  // keyboard: space play, S split, Del delete, Ctrl+C/V/D, Ctrl+Z undo, Ctrl+S save
    const k = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest('input,textarea,select')) return
      if (e.key === ' ') { e.preventDefault(); setPlaying(x => !x) }
      else if (e.key === 's' && !e.ctrlKey) split()
      else if (e.key === 'Delete' || e.key === 'Backspace') del()
      else if (e.ctrlKey && e.key === 'c') copy()
      else if (e.ctrlKey && e.key === 'v') paste()
      else if (e.ctrlKey && e.key === 'd') { e.preventDefault(); dup() }
      else if (e.ctrlKey && e.shiftKey && (e.key === 'Z' || e.key === 'z')) { e.preventDefault(); redoStep() }
      else if (e.ctrlKey && e.key === 'y') { e.preventDefault(); redoStep() }
      else if (e.ctrlKey && e.key === 'z') { e.preventDefault(); undo() }
      else if (e.ctrlKey && e.shiftKey && (e.key === 'S' || e.key === 's')) { e.preventDefault(); setSaveAs({ name: `${vid}-copy`, client }) }
      else if (e.ctrlKey && e.key === 's') { e.preventDefault(); save() }
      else if (e.key === 'Escape') { setPlaying(false); previewSound(null) }
    }
    addEventListener('keydown', k); return () => removeEventListener('keydown', k)
  })

  if (!d || !plan) return <Empty>Loading the editor…</Empty>
  return <>
    <Head title={plan.title || vid.replace(/-/g, ' ')} lede={<>{tc(total)} · {plan.segments.length} shots{d.cut_locked ? ' · cut approved (changing the picture reopens it)' : ''}{dirty ? ' · unsaved changes' : ''}</>}>
      <div className="row wrap">
        <button className="btn ghost sm" onClick={undo} title="Undo (Ctrl+Z)"><Undo2 />Undo</button>
        <button className="btn ghost sm" onClick={redoStep} disabled={!redo.length} title="Redo"><Redo2 />Redo</button>
        <button className="btn sm" onClick={() => save()} disabled={!dirty || !!busy} title={`Save to ${client}/edits/${vid}/edit.json (Ctrl+S)`}><Save />Save</button>
        <button className="btn ghost sm" onClick={() => setSaveAs({ name: `${vid}-copy`, client })} title="Save as a new project (Ctrl+Shift+S)">Save as…</button>
        <button className="btn ember sm" onClick={render} disabled={!!busy}><Play />Render</button>
        <button className="btn ghost sm" onClick={() => api.open(`${client}/renders/${vid}`).catch(() => toast('no renders yet'))} title={`${client}/renders/${vid}`}><FolderOpen />Renders</button>
        <button className="btn ghost sm" onClick={() => api.open(`${client}/edits/${vid}`)} title={`${client}/edits/${vid}`}><FolderOpen />Project</button>
      </div>
    </Head>
    {saveAs && <Card title="Save as a new project" end={<button className="linkbtn" onClick={() => setSaveAs(null)}>cancel</button>}>
      <div className="fields">
        <label className="fld"><span>Name</span><input type="text" autoFocus value={saveAs.name} onChange={e => setSaveAs({ ...saveAs, name: e.target.value })}
          onKeyDown={e => { if (e.key === 'Enter') doSaveAs(); if (e.key === 'Escape') setSaveAs(null) }} /></label>
        <label className="fld"><span>Client</span><select value={saveAs.client} onChange={e => setSaveAs({ ...saveAs, client: e.target.value })}>
          {(ov?.clients || [{ client, label: client }]).map(c => <option key={c.client} value={c.client}>{c.label}</option>)}</select></label>
      </div>
      <p className="small muted">Saves to <span className="mono">{saveAs.client}/edits/{saveAs.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')}/edit.json</span>: same footage, a fresh project (no renders, notes or approval).</p>
      <button className="btn sm" onClick={doSaveAs}><Save />Save as</button>
    </Card>}
    <div className="editor">
      <Preview d={d} plan={plan} t={t} setT={setT} playing={playing} setPlaying={setPlaying} total={total} />
      <div className="stack">
        <Card title="Tell the editor" end={<Wand2 size={16} aria-hidden="true" />}>
          <textarea value={say} onChange={e => setSay(e.target.value)} placeholder="e.g. animate the captions with a bounce, add a @yourchannel watermark top right, clip it to 30 seconds, replace the sound at 0:12 with a cash register ding, swap the music for something upbeat"
            onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) instruct() }} aria-label="What to do" />
          <div className="row" style={{ marginTop: 8 }}><button className="btn ember sm" onClick={instruct} disabled={busy === 'ai' || !say.trim()}><Send />{busy === 'ai' ? 'Working…' : 'Do it'}</button>
            <span className="small muted">The local model turns it into checked changes; you review the render.</span></div>
          <details className="small muted" style={{ marginTop: 6 }}><summary aria-label="Keyboard shortcuts" style={{ cursor: 'pointer' }}>? Keys</summary>
            Space play · Esc stop · S cut · Del delete · Ctrl+C / V / D copy, paste, duplicate · Ctrl+Z undo · Ctrl+Y redo · Ctrl+S save · Ctrl+Shift+S save as · Ctrl+Enter do it</details>
          {log.length > 0 && <ul className="list compact" style={{ marginTop: 8 }}>{log.map((x, i) => <li key={i}><span className="txt small">{x}</span></li>)}</ul>}
        </Card>
        <Inspector d={d} plan={plan} sel={sel} t={t} tl={tl} change={change} fonts={fonts} />
      </div>
    </div>
    <Card title="Timeline" end={<span className="row">
        <button className="btn ghost sm" onClick={() => setPlaying(!playing)} aria-label={playing ? 'Pause' : 'Play'} title="Space">{playing ? <Pause /> : <Play />}</button>
        <button className="btn ghost sm" onClick={() => { setPlaying(false); setT(0); previewSound(null) }} aria-label="Stop" title="Stop and back to the start (Esc)"><Square /></button>
        <button className="btn ghost sm" onClick={split} title="Split at the playhead (S)"><Scissors />Cut</button>
        <button className="btn ghost sm" onClick={copy} disabled={sel?.kind !== 'seg'} title="Copy (Ctrl+C)"><Copy />Copy</button>
        <button className="btn ghost sm" onClick={paste} disabled={!clip} title="Paste (Ctrl+V)">Paste</button>
        <button className="btn ghost sm" onClick={dup} disabled={sel?.kind !== 'seg'} title="Duplicate (Ctrl+D)"><CopyPlus />Duplicate</button>
        <button className="btn ghost sm" onClick={del} disabled={!sel} title="Delete"><Trash2 />Delete</button></span>}>
      <Tracks plan={plan} tl={tl} total={total} t={t} setT={setT} sel={sel} setSel={setSel} change={change} />
    </Card>
  </>
}

// ---------------------------------------------------------------- live preview from proxies
function Preview({ d, plan, t, setT, playing, setPlaying, total }: { d: EditData; plan: Plan; t: number; setT: (t: number) => void
  playing: boolean; setPlaying: (b: boolean) => void; total: number }) {
  const vids = useRef<Record<string, HTMLVideoElement | null>>({})
  const music = useRef<HTMLAudioElement>(null)
  const last = useRef(0)
  const fired = useRef(new Set<number>())
  const sounds = useRef<Record<string, HTMLAudioElement>>({})  // preloaded, so a sound plays on its frame, not after a download
  useFontFaces([...(plan.titles || []).map(x => x.font), ...(plan.overlays || []).map(o => o.font)])
  const [showRender, setShowRender] = useState(false)
  const tl = timeline(plan)
  const cur = tl.find(x => t >= x.a && t < x.b) || tl[tl.length - 1]
  const s = plan.segments[cur?.i ?? 0]
  const local = t - (cur?.a ?? 0)

  const tNow = useRef(t)
  tNow.current = t
  useEffect(() => {  // the playback clock: wall time since Play, so redraws never slow it down
    if (!playing) return
    let raf = 0
    const t0 = tNow.current, wall0 = performance.now()
    last.current = wall0
    const step = (now: number) => {
      const nt = Math.min(total, t0 + (now - wall0) / 1000)
      setT(nt)
      if (nt >= total) { setPlaying(false); return }
      raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [playing, total]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {  // keep the active clip in step with the clock (seek only when it drifts)
    Object.entries(vids.current).forEach(([name, v]) => {
      if (!v) return
      if (name !== s?.clip || s?.type === 'photo') { if (!v.paused) v.pause(); return }
      const want = (s.in || 0) + local
      if (Math.abs(v.currentTime - want) > 0.25) v.currentTime = want
      v.volume = Math.max(0, Math.min(1, s.vol_keys ? lerpKeys(s.vol_keys, local) : s.vol ?? 1))
      if (playing && v.paused) v.play().catch(() => {}); if (!playing && !v.paused) v.pause()
    })
    const m = music.current
    if (m && plan.music) {
      const talk = s?.type === 'talk'
      const vol = plan.music.keys ? lerpKeys(plan.music.keys, t) : plan.music.vol ?? 0.3
      m.volume = Math.max(0, Math.min(1, talk ? Math.min(vol, plan.music.duck ?? 0.1) : vol))
      const want = (plan.music.start || 0) + t
      if (Math.abs(m.currentTime - want) > 0.3) m.currentTime = want
      if (playing && m.paused) m.play().catch(() => {}); if (!playing && !m.paused) m.pause()
    }
    if (playing) {  // sound effects as the playhead passes them
      const hits = [...(plan.sfx || []).map(x => ({ at: x.at, f: x.file, v: x.vol ?? 0.5 })),
        ...tl.filter(x => plan.segments[x.i].sfx).map(x => ({ at: x.a + (plan.segments[x.i].sfx!.at || 0), f: plan.segments[x.i].sfx!.file, v: plan.segments[x.i].sfx!.vol ?? 0.5 }))]
      hits.forEach((h, k) => { if (t >= h.at && t - h.at < 0.12 && !fired.current.has(k)) { fired.current.add(k); const a = sounds.current[h.f] || new Audio(asset(h.f)); a.currentTime = 0; a.volume = Math.min(1, h.v); a.play().catch(() => {}) } })
    } else { fired.current.clear(); Object.values(sounds.current).forEach(a => a.pause()) }
    for (const f of new Set([...(plan.sfx || []).map(x => x.file), ...plan.segments.filter(x => x.sfx).map(x => x.sfx!.file)]))
      if (!sounds.current[f]) { const a = new Audio(asset(f)); a.preload = 'auto'; sounds.current[f] = a }
  })

  // captions: words of the current talk shot, three at a time, current word highlighted
  const cap = (() => {
    if (plan.captions === false || !s || s.type === 'photo' || s.captions === false || (s.type !== 'talk' && !s.captions)) return null
    const ws = (d.clipwords[s.clip || ''] || []).filter(w => w[0] >= (s.in || 0) - 0.05 && w[1] <= (s.out || 0) + 0.05)
    const k = ws.findIndex(w => (s.in || 0) + local >= w[0] && (s.in || 0) + local < w[1] + 0.25)
    if (k < 0) return null
    const c0 = k - (k % 3), chunk = ws.slice(c0, c0 + 3)
    const bleep = plan.bleep !== false
    return chunk.map((w, i) => { let txt = w[2].replace(/[.,]$/, '').toUpperCase(); if (bleep) txt = txt.replace(/(FUCK|SHIT|BITCH|ASSHOLE)\w*|\bDAMN\b/g, m => m[0] + '*'.repeat(m.length - 1))
      return plan.caption_style === 'karaoke' || i <= k - c0 ? <span key={i} style={{ color: c0 + i === k ? '#F07A1A' : '#fff', display: 'inline-block',
        transform: c0 + i === k && plan.caption_style !== 'plain' && plan.caption_style !== 'karaoke' ? 'scale(1.12)' : undefined }}>{txt} </span> : null })
  })()
  const z = s ? zoomAt(s, local) : 1
  const titles = (plan.titles || []).filter(x => t >= x.at && t < x.at + x.dur)
  const overlays = (plan.overlays || []).filter(o => t >= (o.at || 0) && t < (o.at || 0) + (o.dur ?? total))
  const clipsUsed = [...new Set(plan.segments.map(x => x.clip).filter(Boolean))] as string[]

  return <Card title="Preview" end={<span className="row">
      {d.latest && <button className="btn ghost sm" onClick={() => setShowRender(!showRender)} aria-pressed={showRender}>{showRender ? 'Live preview' : 'Last render'}</button>}
      <span className="tc muted">{tc(t)} / {tc(total)}</span></span>}>
    {showRender && d.latest ? <video src={d.latest} controls playsInline className="canvas916" /> :
    <div className="canvas916" onClick={() => setPlaying(!playing)} role="button" aria-label={playing ? 'Pause' : 'Play'} tabIndex={0}>
      <div className="pic43">
        {clipsUsed.map(c => <video key={c} ref={el => { vids.current[c] = el }} src={d.clips[c]?.url} preload="auto" playsInline
          style={{ visibility: s?.clip === c && s.type !== 'photo' ? 'visible' : 'hidden', objectPosition: `${(s?.x ?? 0.5) * 100}% ${(s?.y ?? 0.5) * 100}%`,
            transform: `scale(${z})`, transformOrigin: `${(s?.x ?? 0.5) * 100}% ${(s?.y ?? 0.5) * 100}%` }} />)}
        {s?.type === 'photo' && s.photo && <img alt="" src={s.photo.startsWith('@/') ? `/f/${encodeURI(s.photo.slice(2))}` : `/f/${encodeURI(plan.footage)}/${encodeURI(s.photo)}`}
          style={{ transform: `scale(${z})` }} />}
        {s?.transition && local < 0.25 && <div className="trans" style={{ background: s.transition === 'flash' ? '#fff' : '#000', opacity: 1 - local / 0.25 }} />}
      </div>
      <div className="bar-top">{titles.map((x, i) => <span key={i} className={x.center ? 'endcard' : 'title'} style={x.font ? { fontFamily: fontFamily(x.font), transform: 'none' } : undefined}>{x.text.replace(/\{[^}]*\}/g, '').replace(/\\N/g, ' ')}</span>)}</div>
      <div className="bar-bottom">{cap && <span>{cap}</span>}</div>
      {overlays.map((o, i) => o.kind === 'image' ? <img key={i} alt="" src={asset(o.file || '', d.logo)} style={{ position: 'absolute', width: `${(o.width || 220) / 10.8}%`, opacity: o.opacity ?? 0.85, ...POS[o.pos || 'br'] }} />
        : <span key={i} className="ovtext" style={{ fontSize: `${(o.size || 44) / 19.2}cqh`, opacity: o.opacity ?? 0.85, fontFamily: fontFamily(o.font), ...POS[o.pos || 'br'] }}>{o.text}</span>)}
      {plan.music && <audio ref={music} src={asset(plan.music.file)} preload="auto" />}
    </div>}
    <input type="range" min={0} max={total} step={0.01} value={t} onChange={e => { setT(+e.target.value) }} aria-label="Playhead" style={{ width: '100%', marginTop: 8 }} />
  </Card>
}

// ---------------------------------------------------------------- the layers
function Tracks({ plan, tl, total, t, setT, sel, setSel, change }: { plan: Plan; tl: { a: number; b: number; i: number }[]; total: number; t: number
  setT: (t: number) => void; sel: Sel; setSel: (s: Sel) => void; change: (f: (p: Plan) => void) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const [zoom, setZoom] = useState(1)
  const pct = (s: number) => `${100 * s / Math.max(0.01, total)}%`
  const timeOf = (clientX: number) => { const r = box.current!.getBoundingClientRect(); return Math.max(0, Math.min(total, (clientX - r.left) / r.width * total)) }
  const drag = (e: React.PointerEvent, onMove: (dt: number) => void) => {  // drag = move in time; Save writes it
    e.stopPropagation(); const x0 = e.clientX, w = box.current!.getBoundingClientRect().width
    const move = (m: PointerEvent) => onMove((m.clientX - x0) / w * total)
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up) }
    addEventListener('pointermove', move); addEventListener('pointerup', up)
  }
  const is = (k: NonNullable<Sel>['kind'], i: number) => sel?.kind === k && sel.i === i
  const hits = [...(plan.sfx || []).map((x, i) => ({ at: x.at, i, free: true, f: x.file })),
    ...tl.filter(x => plan.segments[x.i].sfx).map(x => ({ at: x.a + (plan.segments[x.i].sfx!.at || 0), i: x.i, free: false, f: plan.segments[x.i].sfx!.file }))]
  const words = plan.captions !== false
  return <div>
    <div className="row" style={{ marginBottom: 6 }}><span className="small muted">Zoom</span><input type="range" min={1} max={8} step={0.5} value={zoom} onChange={e => setZoom(+e.target.value)} aria-label="Timeline zoom" /></div>
    <div className="tlwrap"><div className="tracks" ref={box} style={{ width: `${100 * zoom}%` }} onPointerDown={e => { if (e.target === e.currentTarget || (e.target as HTMLElement).classList.contains('lane')) setT(timeOf(e.clientX)) }}>
      <div className="lane" data-name="Video">{tl.map(x => { const s = plan.segments[x.i]; return <button key={x.i} className={`blk ${s.type || 'talk'} ${is('seg', x.i) ? 'on' : ''}`} style={{ left: pct(x.a), width: pct(x.b - x.a) }}
        onClick={e => { e.stopPropagation(); setSel({ kind: 'seg', i: x.i }) }} title={`${s.clip || s.photo} · ${(x.b - x.a).toFixed(1)} s`}>
        {s.transition && <i className="tr-mark" title={s.transition} />}{(s.clip || s.photo || '').replace(/\.\w+$/, '')}
        <span className="handle" onPointerDown={e => { const d0 = segDur(s); drag(e, dt => change(p => { const q = p.segments[x.i]; const nd = Math.max(0.3, d0 + dt)
          if (q.type === 'photo') q.dur = +nd.toFixed(2); else q.out = +Math.max((q.in || 0) + 0.3, (q.in || 0) + nd).toFixed(2) })) }} aria-label="Trim the end" /></button> })}</div>
      <div className="lane" data-name="Captions">{words && tl.filter(x => plan.segments[x.i].type === 'talk' && plan.segments[x.i].captions !== false).map(x =>
        <span key={x.i} className="blk cap" style={{ left: pct(x.a), width: pct(x.b - x.a) }}>{plan.caption_style || 'pop'}</span>)}</div>
      <div className="lane" data-name="Titles">{(plan.titles || []).map((x, i) => <button key={i} className={`blk title ${is('title', i) ? 'on' : ''}`} style={{ left: pct(x.at), width: pct(x.dur) }}
        onClick={e => { e.stopPropagation(); setSel({ kind: 'title', i }) }} onPointerDown={e => { const a0 = x.at; drag(e, dt => change(p => { p.titles![i].at = +Math.max(0, a0 + dt).toFixed(2) })) }}>{x.text.replace(/\{[^}]*\}/g, '')}</button>)}</div>
      <div className="lane" data-name="VFX">{(plan.overlays || []).map((o, i) => <button key={i} className={`blk vfx ${is('overlay', i) ? 'on' : ''}`} style={{ left: pct(o.at || 0), width: pct(o.dur ?? total - (o.at || 0)) }}
        onClick={e => { e.stopPropagation(); setSel({ kind: 'overlay', i }) }}>{o.watermark ? 'watermark' : o.kind === 'image' ? 'image' : o.text}</button>)}</div>
      <div className="lane" data-name="SFX">{hits.map(h => <button key={`${h.free}${h.i}`} className={`dot ${h.free && is('sfx', h.i) ? 'on' : ''}`} style={{ left: pct(h.at) }}
        title={`${h.f.split('/').pop()} at ${h.at.toFixed(2)} s`} onClick={e => { e.stopPropagation(); h.free ? setSel({ kind: 'sfx', i: h.i }) : setSel({ kind: 'seg', i: h.i }) }}
        onPointerDown={e => { if (!h.free) return; const a0 = h.at; drag(e, dt => change(p => { p.sfx![h.i].at = +Math.max(0, Math.min(total, a0 + dt)).toFixed(2) })) }} />)}</div>
      <div className="lane" data-name="Music">{plan.music && <button className={`blk music ${is('music', 0) ? 'on' : ''}`} style={{ left: 0, width: '100%' }} onClick={e => { e.stopPropagation(); setSel({ kind: 'music', i: 0 }) }}>
        {plan.music.file.split('/').pop()?.replace(/\.\w+$/, '')} · {plan.music.keys ? `${plan.music.keys.length} volume keys` : `vol ${plan.music.vol ?? 0.3}`}</button>}</div>
      <div className="playhead" style={{ left: pct(t) }} />
    </div></div>
  </div>
}

// ---------------------------------------------------------------- the inspector
function FontPick({ fonts, value, free, onPick }: { fonts: FontFam[]; value?: string; free: boolean; onPick: (p?: string) => void }) {
  return <label className="fld"><span>Font</span><select value={value || ''} onChange={e => onPick(e.target.value || undefined)}>
    <option value="">brand default</option>
    {fonts.map(f => <optgroup key={f.family} label={`${f.family}${free && !f.ok ? ' (not for client work)' : ''}`}>
      {f.files.filter(x => /\.(ttf|otf)$/i.test(x.path)).map(x => <option key={x.path} value={x.path} disabled={free && !f.ok}>{x.name}</option>)}</optgroup>)}
  </select></label>
}

function Inspector({ d, plan, sel, t, tl, change, fonts }: { d: EditData; plan: Plan; sel: Sel; t: number; tl: { a: number; b: number; i: number }[]; change: (f: (p: Plan) => void) => void; fonts: FontFam[] }) {
  const free = !!plan.free_only
  const num = (v: unknown, def = 0) => (v === undefined || v === null || v === '' ? def : +(v as number))
  const field = (label: string, value: number | string, set: (v: string) => void, opts: { step?: number; type?: string } = {}) =>
    <label className="fld"><span>{label}</span><input type={opts.type || 'number'} step={opts.step ?? 0.01} value={value} onChange={e => set(e.target.value)} /></label>
  const add = (f: (p: Plan) => void) => change(f)
  const globalCard = <Card title="Whole video">
    <div className="fields">
      <label className="fld"><span>Captions</span><select value={plan.captions === false ? 'off' : plan.caption_style || 'pop'}
        onChange={e => change(p => { if (e.target.value === 'off') p.captions = false; else { p.captions = true; p.caption_style = e.target.value } })}>
        <option value="off">off</option>{d.styles.map(s => <option key={s}>{s}</option>)}</select></label>
      <label className="fld"><span>Bleep swearing</span><input type="checkbox" checked={plan.bleep !== false} onChange={e => change(p => { p.bleep = e.target.checked })} /></label>
    </div>
    <div className="row wrap" style={{ marginTop: 8 }}>
      <button className="btn ghost sm" onClick={() => add(p => { (p.titles ||= []).push({ text: 'Title', at: +t.toFixed(2), dur: 2.8 }) })}>Add title</button>
      <button className="btn ghost sm" onClick={() => add(p => { (p.overlays ||= []).push({ kind: 'text', text: 'Text', at: +t.toFixed(2), dur: 3, pos: 'center', size: 64, opacity: 1 }) })}>Add text</button>
      <button className="btn ghost sm" onClick={() => add(p => { (p.overlays ||= []).push({ kind: 'text', text: '@yourchannel', pos: 'br', size: 40, opacity: 0.8, watermark: true }) })}>Add watermark</button>
      <SoundPick kind="sfx" label="Add sound" onPick={f => add(p => { (p.sfx ||= []).push({ file: f, at: +t.toFixed(2), vol: 0.5 }) })} />
      {!plan.music && <SoundPick kind="music" label="+ Music" onPick={f => add(p => { p.music = { file: f, vol: 0.3, duck: 0.1, start: 0 } })} />}
    </div>
  </Card>
  if (!sel) return <>{globalCard}<Card><Empty>Click a block on the timeline to edit it. Space plays, S cuts at the playhead.</Empty></Card></>
  let body = null
  if (sel.kind === 'seg') {
    const s = plan.segments[sel.i]; if (!s) return globalCard
    const x = tl[sel.i], local = Math.max(0, Math.min(segDur(s), t - x.a))
    const keyHere = (name: 'zoom' | 'vol_keys', v: number) => change(p => { const q = p.segments[sel.i]; const cur = q[name]
      const keys: Keys = isKeys(cur) ? cur.filter(k => Math.abs(k[0] - local) > 0.05) : name === 'zoom' ? [[0, zoomAt(q, 0)], [segDur(q), zoomAt(q, segDur(q))]] : []
      keys.push([+local.toFixed(2), v]); keys.sort((a, b) => a[0] - b[0]); (q as Record<string, unknown>)[name] = keys })
    body = <Card title={`Shot ${sel.i + 1} · ${s.type || 'talk'}`}>
      <div className="fields">
        {s.type === 'photo' ? field('Length (s)', num(s.dur), v => change(p => { p.segments[sel.i].dur = Math.max(0.3, +v) }))
          : <>{field('In (s)', num(s.in), v => change(p => { p.segments[sel.i].in = Math.max(0, +v) }))}{field('Out (s)', num(s.out), v => change(p => { p.segments[sel.i].out = Math.min(d.clips[s.clip || '']?.sec ?? 1e9, +v) }))}</>}
        {field('Zoom now', +zoomAt(s, local).toFixed(3), v => keyHere('zoom', Math.max(1, Math.min(3, +v))), { step: 0.01 })}
        {field('Frame x (0-1)', num(s.x, 0.5), v => change(p => { p.segments[sel.i].x = Math.max(0, Math.min(1, +v)) }), { step: 0.05 })}
        {field('Frame y (0-1)', num(s.y, 0.5), v => change(p => { p.segments[sel.i].y = Math.max(0, Math.min(1, +v)) }), { step: 0.05 })}
        {s.type !== 'photo' && field('Volume now', +(s.vol_keys ? lerpKeys(s.vol_keys, local) : s.vol ?? 1).toFixed(2), v => keyHere('vol_keys', Math.max(0, Math.min(4, +v))), { step: 0.05 })}
        <label className="fld"><span>Transition in</span><select value={s.transition || ''} onChange={e => change(p => { if (e.target.value) p.segments[sel.i].transition = e.target.value; else delete p.segments[sel.i].transition })}>
          <option value="">none</option>{d.transitions.map(x => <option key={x}>{x}</option>)}</select></label>
      </div>
      <p className="small muted">“Zoom now” and “Volume now” set a keyframe at the playhead ({local.toFixed(2)} s into this shot).
        {isKeys(s.zoom) && <> Zoom keys: {s.zoom.map(k => `${k[0]}s→${k[1]}`).join(', ')} <button className="linkbtn" onClick={() => change(p => { p.segments[sel.i].zoom = [1, 1.05] })}>clear</button></>}
        {s.vol_keys && <> Volume keys: {s.vol_keys.length} <button className="linkbtn" onClick={() => change(p => { delete p.segments[sel.i].vol_keys })}>clear</button></>}</p>
      {s.sfx && <p className="small">Sound on the cut: {s.sfx.file.split('/').pop()} <SoundPick kind="sfx" label="Replace" onPick={f => change(p => { p.segments[sel.i].sfx!.file = f })} />
        <button className="linkbtn" onClick={() => change(p => { delete p.segments[sel.i].sfx })}>remove</button></p>}
    </Card>
  } else if (sel.kind === 'sfx') {
    const x = plan.sfx?.[sel.i]; if (!x) return globalCard
    body = <Card title="Sound effect"><div className="fields">
      {field('At (s)', x.at, v => change(p => { p.sfx![sel.i].at = Math.max(0, +v) }))}{field('Volume', x.vol ?? 0.5, v => change(p => { p.sfx![sel.i].vol = Math.max(0, Math.min(2, +v)) }), { step: 0.05 })}</div>
      <p className="small">{x.file.split('/').pop()} <SoundPick kind="sfx" label="Replace" onPick={f => change(p => { p.sfx![sel.i].file = f })} /></p></Card>
  } else if (sel.kind === 'title') {
    const x = plan.titles?.[sel.i]; if (!x) return globalCard
    body = <Card title="Title (top bar)"><div className="fields">{field('Text', x.text, v => change(p => { p.titles![sel.i].text = v.slice(0, 80) }), { type: 'text' })}
      {field('At (s)', x.at, v => change(p => { p.titles![sel.i].at = Math.max(0, +v) }))}{field('Length (s)', x.dur, v => change(p => { p.titles![sel.i].dur = Math.max(0.3, +v) }))}
      <FontPick fonts={fonts} value={x.font} free={free} onPick={f => change(p => { if (f) p.titles![sel.i].font = f; else delete p.titles![sel.i].font })} /></div>
      {x.font && <p className="small muted">In a picked font the title is drawn upright (the brand font keeps its tilt).</p>}</Card>
  } else if (sel.kind === 'overlay') {
    const o = plan.overlays?.[sel.i]; if (!o) return globalCard
    body = <Card title={o.watermark ? 'Watermark' : 'Overlay'}><div className="fields">
      {o.kind !== 'image' && field('Text', o.text || '', v => change(p => { p.overlays![sel.i].text = v.slice(0, 120) }), { type: 'text' })}
      {o.kind !== 'image' && <FontPick fonts={fonts} value={o.font} free={free} onPick={f => change(p => { if (f) p.overlays![sel.i].font = f; else delete p.overlays![sel.i].font })} />}
      <label className="fld"><span>Position</span><select value={o.pos || 'br'} onChange={e => change(p => { p.overlays![sel.i].pos = e.target.value })}>{d.positions.map(x => <option key={x}>{x}</option>)}</select></label>
      {field(o.kind === 'image' ? 'Width (px)' : 'Size (px)', o.kind === 'image' ? o.width || 220 : o.size || 44, v => change(p => { if (o.kind === 'image') p.overlays![sel.i].width = Math.max(40, Math.min(1080, +v)); else p.overlays![sel.i].size = Math.max(12, Math.min(200, +v)) }), { step: 1 })}
      {field('Opacity', o.opacity ?? 0.85, v => change(p => { p.overlays![sel.i].opacity = Math.max(0, Math.min(1, +v)) }), { step: 0.05 })}
      {field('At (s)', o.at || 0, v => change(p => { p.overlays![sel.i].at = Math.max(0, +v) }))}
      {field('Length (s, empty = to the end)', o.dur ?? '', v => change(p => { if (v === '') delete p.overlays![sel.i].dur; else p.overlays![sel.i].dur = Math.max(0.3, +v) }))}</div></Card>
  } else if (sel.kind === 'music' && plan.music) {
    const m = plan.music
    body = <Card title="Music"><div className="fields">
      {field('Volume', m.vol ?? 0.3, v => change(p => { p.music!.vol = Math.max(0, Math.min(1.5, +v)); delete p.music!.keys }), { step: 0.05 })}
      {field('Under talk', m.duck ?? 0.1, v => change(p => { p.music!.duck = Math.max(0, Math.min(1, +v)) }), { step: 0.05 })}
      {field('Start in the song (s)', m.start || 0, v => change(p => { p.music!.start = Math.max(0, +v) }), { step: 0.5 })}</div>
      <div className="row wrap" style={{ marginTop: 8 }}>
        <button className="btn ghost sm" onClick={() => change(p => { const k: Keys = (p.music!.keys || [[0, p.music!.vol ?? 0.3]]).filter(x => Math.abs(x[0] - t) > 0.05); k.push([+t.toFixed(2), p.music!.vol ?? 0.3]); p.music!.keys = k.sort((a, b) => a[0] - b[0]) })}>Volume keyframe here</button>
        {m.keys && <button className="btn ghost sm" onClick={() => change(p => { delete p.music!.keys })}>Clear keyframes</button>}
        <SoundPick kind="music" label="Replace music" onPick={f => change(p => { p.music!.file = f; p.music!.start = 0 })} /></div>
      {m.keys && <p className="small muted">Keys: {m.keys.map(k => `${k[0]}s→${k[1]}`).join(', ')}</p>}</Card>
  }
  return <>{body}{globalCard}</>
}

// a sound/music picker: describe it, pick from the library's client-safe matches (with a listen button)
function SoundPick({ kind, label, onPick }: { kind: 'sfx' | 'music'; label: string; onPick: (f: string) => void }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [rows, setRows] = useState<{ path: string; name: string; sec: string }[]>([])
  const now = usePreviewing()
  useEffect(() => { if (!open) return; const h = setTimeout(() => fetch(`/api/assets/search?kind=${kind}&q=${encodeURIComponent(q)}`).then(r => r.json()).then(x => Array.isArray(x) && setRows(x)), 250); return () => clearTimeout(h) }, [q, open, kind])
  if (!open) return <button className="btn ghost sm" onClick={() => setOpen(true)}>{label}</button>
  return <div className="picker">
    <input type="search" autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder={kind === 'music' ? 'describe the music' : 'describe the sound, e.g. soft whoosh'} aria-label="Search sounds" />
    {now && <div className="row"><span className="small muted">Playing {now.split('/').pop()}</span><button className="btn ghost sm" onClick={() => previewSound(null)}><Square />Stop</button></div>}
    <ul className="list compact">{rows.map(r => <li key={r.path}><button className="btn ghost sm" onClick={() => previewSound(r.path)} aria-label={now === r.path ? `Stop ${r.name}` : `Listen to ${r.name}`} title={now === r.path ? 'Stop' : 'Listen (first 15 s)'}>{now === r.path ? <Square /> : <Play />}</button>
      <span className="txt small">{r.name}{r.sec ? ` · ${(+r.sec).toFixed(1)} s` : ''}</span><button className="btn sm" onClick={() => { previewSound(null); onPick(r.path); setOpen(false) }}>Use</button></li>)}</ul>
    <button className="linkbtn" onClick={() => { previewSound(null); setOpen(false) }}>close</button>
  </div>
}
