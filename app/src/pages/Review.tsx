import { useCallback, useEffect, useRef, useState, type MutableRefObject } from 'react'
import { Columns2, Eraser, PenLine, Repeat2, Sparkles, X } from 'lucide-react'
import { api, type Render, type Video } from '../api'
import { useToast } from '../lib'

// ---------- timestamps in notes: [0:12.4] or [0:10.0–0:14.2] ----------
export const fmtStamp = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`
const STAMP = /\[(\d+):(\d{1,2}(?:\.\d+)?)(?:\s*[-–]\s*(\d+):(\d{1,2}(?:\.\d+)?))?\]/g
export function stamps(text: string) {
  return [...text.matchAll(STAMP)].map(m => ({ t0: +m[1] * 60 + +m[2], t1: m[3] ? +m[3] * 60 + +m[4] : null, raw: m[0], at: m.index! }))
}

const FPS = 30
const srcOf = (v: Video, r?: Render) => !r ? null : r.url || (v.final && v.stage === 'approved' && r.v === v.renders.at(-1)?.v ? `/f/${v.final}` : null)

type Mode = 'single' | 'flip' | 'side'

// a note that already says when (a stamp, a time, or words for a part or moment) keeps it; others get the playhead
// time on save. approved/recut/dropped are commands, not notes about a moment.
const WHEN = /\d+:\d{2}|\b\d+(\.\d+)?\s*(s|secs?|seconds?|mins?|minutes?)\b|\b(start|beginning|end|ending|intro|outro|opening|throughout|whole|overall|entire|everywhere|every|all the|first|last|second half|earlier|later|slideshow|moment|part|section|during|while|when|until|between|(after|before) the)\b/i
export const needsTime = (text: string) => !stamps(text).length && !WHEN.test(text) && !/^\s*(approved|recut|dropped)\b/i.test(text)

export default function Review({ v, version, setVersion, onInsert, seekRef, timeRef }: {
  v: Video; version: number | null; setVersion: (n: number) => void
  onInsert: (text: string) => void; seekRef: MutableRefObject<(t: number) => void>; timeRef?: MutableRefObject<() => number>
}) {
  const toast = useToast()
  const playable = v.renders.filter(r => srcOf(v, r))
  const A = v.renders.find(r => r.v === version) || v.renders.at(-1)
  const [mode, setMode] = useState<Mode>('single')
  const [bVer, setBVer] = useState<number | null>(() => playable.filter(r => r.v !== A?.v).at(-1)?.v ?? null)
  const B = v.renders.find(r => r.v === bVer)
  const [showB, setShowB] = useState(false)
  const [t, setT] = useState(0)
  const [dur, setDur] = useState(0)
  const [inOut, setInOut] = useState<[number | null, number | null]>([null, null])
  const [draw, setDraw] = useState(false)
  const [busy, setBusy] = useState(false)
  const a = useRef<HTMLVideoElement>(null)
  const b = useRef<HTMLVideoElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const twin = mode !== 'single' && !!srcOf(v, B)
  const shown = mode === 'flip' && showB ? b : a          // the video you are looking at
  const shownVer = mode === 'flip' && showB ? B : A

  // A is the master clock; B mirrors it (same frame for flip, side by side in step)
  const sync = useCallback(() => {
    const m = a.current, s = b.current
    if (!m || !s || !twin) return
    if (Math.abs(s.currentTime - m.currentTime) > 0.06) s.currentTime = m.currentTime
    if (m.paused !== s.paused) m.paused ? s.pause() : s.play().catch(() => {})
    s.playbackRate = m.playbackRate
  }, [twin])
  useEffect(() => {
    if (a.current) a.current.muted = mode === 'flip' && showB
    if (b.current) b.current.muted = !(mode === 'flip' && showB)
  }, [mode, showB])

  const seek = useCallback((s: number) => { if (a.current) { a.current.currentTime = Math.max(0, s); sync() } }, [sync])
  seekRef.current = seek
  if (timeRef) timeRef.current = () => a.current?.currentTime || 0

  const insertStamp = useCallback(() => {
    const [i, o] = inOut
    const now = a.current?.currentTime || 0
    onInsert(i != null && o != null && o > i ? `[${fmtStamp(i)}–${fmtStamp(o)}] ` : `[${fmtStamp(now)}] `)
  }, [inOut, onInsert])

  // ---------- keys (ignored while typing) ----------
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = document.activeElement
      if (el && (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') || e.ctrlKey || e.metaKey || e.altKey) return
      const m = a.current
      if (!m) return
      const k = e.key.toLowerCase()
      const step = (d: number) => { m.pause(); m.currentTime = Math.max(0, m.currentTime + d); sync() }
      const acts: Record<string, () => void> = {
        j: () => step(-2), k: () => { m.paused ? m.play() : m.pause(); sync() },
        l: () => { if (m.paused) { m.playbackRate = 1; m.play() } else m.playbackRate = m.playbackRate >= 2 ? 1 : m.playbackRate + 0.5; sync() },
        ' ': () => { m.paused ? m.play() : m.pause(); sync() },
        ',': () => step(-1 / FPS), '.': () => step(1 / FPS),
        // read the playhead now: a state updater runs later, after the next seek
        i: () => { const now = m.currentTime; setInOut(([, o]) => [now, o]) }, o: () => { const now = m.currentTime; setInOut(([i]) => [i, now]) },
        m: insertStamp, f: () => { if (twin || srcOf(v, B)) { setMode('flip'); setShowB(x => !x) } },
        s: () => setMode(x => x === 'side' ? 'single' : 'side'), d: () => setDraw(x => !x),
        escape: () => { setDraw(false); setInOut([null, null]) },
      }
      if (acts[k]) { e.preventDefault(); acts[k]() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [insertStamp, sync, twin, v, B])

  // ---------- drawing ----------
  useEffect(() => {
    const c = canvas.current, vid = shown.current
    if (!draw || !c || !vid) return
    vid.pause(); sync()
    c.width = vid.clientWidth; c.height = vid.clientHeight
    const g = c.getContext('2d')!
    g.lineCap = 'round'; g.lineJoin = 'round'; g.lineWidth = 5; g.strokeStyle = '#FF3B3B'
    let down = false
    const pos = (e: PointerEvent) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
    const start = (e: PointerEvent) => { down = true; c.setPointerCapture(e.pointerId); const [x, y] = pos(e); g.beginPath(); g.moveTo(x, y) }
    const move = (e: PointerEvent) => { if (!down) return; const [x, y] = pos(e); g.lineTo(x, y); g.stroke() }
    const end = () => { down = false }
    c.addEventListener('pointerdown', start); c.addEventListener('pointermove', move); c.addEventListener('pointerup', end)
    return () => { c.removeEventListener('pointerdown', start); c.removeEventListener('pointermove', move); c.removeEventListener('pointerup', end) }
  }, [draw, shown, sync])

  const describe = async () => {
    const c = canvas.current, vid = shown.current
    if (!c || !vid || !shownVer) return
    setBusy(true)
    try {
      const r = await api.annotate({ client: v.client, vid: v.vid, version: shownVer.v, t: vid.currentTime, png: c.toDataURL('image/png'), w: c.width, h: c.height })
      onInsert(`[${fmtStamp(vid.currentTime)}] Marked on ${shownVer.name}: ${r.text} (drawing: ${r.path}) `)
      toast('Added to your note'); c.getContext('2d')!.clearRect(0, 0, c.width, c.height); setDraw(false)
    } catch (e) { toast(e instanceof Error ? e.message : 'could not describe it') } finally { setBusy(false) }
  }

  if (!A) return <p className="empty">Render v1 first.</p>
  const srcA = srcOf(v, A), srcB = srcOf(v, B)
  const noteMarks = v.notes.filter(n => n.version === A.v).flatMap(n => stamps(n.text).map(s => ({ ...s, id: n.id })))
  const pct = (s: number) => dur ? `${Math.min(100, (100 * s) / dur)}%` : '0%'
  const pick = (cur: number | null, set: (n: number) => void, label: string) =>
    <div className="seg" role="group" aria-label={label}>{v.renders.slice(-6).map(r =>
      <button key={r.v} aria-pressed={r.v === cur} disabled={!srcOf(v, r)} title={srcOf(v, r) ? '' : 'video cleaned up'} onClick={() => set(r.v)}
        style={!srcOf(v, r) ? { opacity: .4 } : undefined}>{r.name}{r.stage === 'cut' ? ' cut' : ''}</button>)}</div>

  return <div className="stack review">
    <div className="row wrap" style={{ justifyContent: 'space-between' }}>
      <div className="row wrap">{pick(A.v, setVersion, 'Version A')}
        {mode !== 'single' && <><span className="muted small">vs</span>{pick(bVer, setBVer, 'Version B')}</>}</div>
      <div className="row">
        <div className="seg" role="group" aria-label="Compare">
          <button aria-pressed={mode === 'single'} onClick={() => setMode('single')}>Single</button>
          <button aria-pressed={mode === 'flip'} onClick={() => setMode('flip')} disabled={playable.length < 2} title="F flips"><Repeat2 size={13} /> Flip</button>
          <button aria-pressed={mode === 'side'} onClick={() => setMode('side')} disabled={playable.length < 2} title="S"><Columns2 size={13} /> Side</button>
        </div>
        <button className={`btn sm ${draw ? '' : 'ghost'}`} onClick={() => setDraw(!draw)} disabled={!srcA} title="D"><PenLine />Draw</button>
      </div>
    </div>

    {!srcA ? <p className="empty">This version's video was cleaned up; its plan and notes are kept.</p> :
      <div className={`players ${mode === 'side' && twin ? 'side' : ''}`} ref={box}>
        <div className="pl" style={mode === 'flip' && showB ? { visibility: 'hidden', position: 'absolute', inset: 0 } : undefined}>
          {mode !== 'single' && <span className="tag-v">{A.name}</span>}
          <video ref={a} src={srcA} controls playsInline preload="metadata" onTimeUpdate={e => { setT(e.currentTarget.currentTime); sync() }}
            onLoadedMetadata={e => setDur(e.currentTarget.duration)} onPlay={sync} onPause={sync} onSeeked={sync} onRateChange={sync} />
          {draw && !(mode === 'flip' && showB) && <canvas ref={canvas} className="ink" aria-label="Draw on the frame" />}
        </div>
        {twin && <div className="pl" style={mode === 'flip' && !showB ? { visibility: 'hidden', position: 'absolute', inset: 0 } : undefined}>
          <span className="tag-v">{B!.name}</span>
          <video ref={b} src={srcB!} preload="metadata" muted playsInline controls={false} />
          {draw && mode === 'flip' && showB && <canvas ref={canvas} className="ink" aria-label="Draw on the frame" />}
        </div>}
      </div>}

    {srcA && <div className="tl" onClick={e => { const r = e.currentTarget.getBoundingClientRect(); seek(((e.clientX - r.left) / r.width) * dur) }}
      role="slider" aria-label="Timeline" aria-valuemin={0} aria-valuemax={Math.round(dur)} aria-valuenow={Math.round(t)} tabIndex={0}>
      {inOut[0] != null && inOut[1] != null && inOut[1]! > inOut[0]! && <span className="io" style={{ left: pct(inOut[0]!), width: `calc(${pct(inOut[1]!)} - ${pct(inOut[0]!)})` }} />}
      {noteMarks.map((m, k) => <span key={k} className={`mk ${m.t1 != null ? 'range' : ''}`} title={`${m.id} ${m.raw}`}
        style={m.t1 != null ? { left: pct(m.t0), width: `calc(${pct(m.t1)} - ${pct(m.t0)})` } : { left: pct(m.t0) }} />)}
      <span className="ph" style={{ left: pct(t) }} />
    </div>}

    <div className="row wrap small" style={{ justifyContent: 'space-between' }}>
      <span className="tc muted">{fmtStamp(t)} / {fmtStamp(dur || 0)}{inOut[0] != null ? ` · in ${fmtStamp(inOut[0])}` : ''}{inOut[1] != null ? ` · out ${fmtStamp(inOut[1])}` : ''}{mode === 'flip' ? ` · showing ${showB ? B?.name : A.name}` : ''}</span>
      <span className="row wrap">
        <button className="btn ghost sm" onClick={insertStamp} title="M">Pin {inOut[0] != null && inOut[1] != null ? 'range' : 'time'} to note</button>
        {(inOut[0] != null || inOut[1] != null) && <button className="btn ghost sm icon" title="Clear in/out (Esc)" onClick={() => setInOut([null, null])}><X /></button>}
        {mode === 'flip' && <button className="btn ghost sm" onClick={() => setShowB(!showB)}><Repeat2 />Flip</button>}
      </span>
    </div>
    {draw && <div className="row wrap drawbar">
      <span className="small">Draw on the frame to point at the problem, then let the local model describe it into your note.</span>
      <span className="row"><button className="btn ghost sm" onClick={() => { const c = canvas.current; c?.getContext('2d')?.clearRect(0, 0, c.width, c.height) }}><Eraser />Clear</button>
        <button className="btn sm" onClick={describe} disabled={busy}><Sparkles />{busy ? 'Describing…' : 'Describe & add'}</button></span>
    </div>}
    <p className="small muted keys">Keys: <b>K</b>/space play · <b>J</b> back 2 s · <b>L</b> play/faster · <b>,</b> <b>.</b> frame step · <b>I</b>/<b>O</b> in/out · <b>M</b> pin to note · <b>F</b> flip · <b>S</b> side by side · <b>D</b> draw</p>
  </div>
}
