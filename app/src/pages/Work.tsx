import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ArrowUpRight, Check, Download, FileOutput, Image as ImageIc, Lock, Play, Send, Upload } from 'lucide-react'
import { api, type ClipRun, type Moment, type Video, type VideoRow } from '../api'
import { ago, routeOf, tc, useNav, useOverview, useToast } from '../lib'
import { Card, DropButton, DroppedBanner, Empty, Head, OpenFolder, STAGE, Tally } from '../ui'
import Review, { fmtStamp, needsTime, stamps } from './Review'

const SIGNALS: [string, string, number][] = [['hook', 'Hook', 25], ['payoff', 'Payoff', 20], ['energy', 'Energy', 20],
  ['emotion', 'Emotion', 15], ['standalone', 'Standalone', 10], ['pace', 'Pace', 10]]
const mmss = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`

// a moment short's rating: six signals anyone can read, and the reasons in words
function MomentCard({ m }: { m: Moment }) {
  return <Card className="deep" title={`Moment score · ${m.rank} of ${m.of}`} end={<span className="pill">{mmss(m.start)}–{mmss(m.end)} in the long video</span>}>
    <div className="row" style={{ alignItems: 'baseline', gap: 10 }}><span style={{ font: '650 40px/1 var(--font)' }}>{m.score}</span><span className="muted">/100</span></div>
    <ul className="list compact" style={{ marginTop: 10 }}>{SIGNALS.map(([k, label, max]) => <li key={k}>
      <span className="txt"><b>{label}</b></span><span className="meter" style={{ width: 120 }} role="img" aria-label={`${label} ${m.signals[k] ?? 0} of ${max}`}>
        <i style={{ width: `${100 * (m.signals[k] ?? 0) / max}%` }} /></span><span className="tc muted" style={{ width: 48, textAlign: 'right' }}>{m.signals[k] ?? 0}/{max}</span></li>)}</ul>
    {m.reasons.length > 0 && <p className="small" style={{ marginBottom: 0 }}>Why: {m.reasons.join('; ')}.</p>}
  </Card>
}

// long video -> moment shorts: upload (PC or phone) and every clip run with its moments
function LongVideos({ client }: { client: string }) {
  const toast = useToast()
  const go = useNav()
  const inp = useRef<HTMLInputElement>(null)
  const [runs, setRuns] = useState<ClipRun[]>([])
  const [pct, setPct] = useState<number | null>(null)
  const load = () => fetch(`/api/clips?client=${encodeURIComponent(client)}`).then(r => r.json()).then(x => Array.isArray(x) && setRuns(x)).catch(() => {})
  useEffect(() => { load() }, [client]) // eslint-disable-line react-hooks/exhaustive-deps
  const send = (f: File | undefined) => {
    if (!f) return
    const x = new XMLHttpRequest()
    x.open('POST', `/api/clip/upload?client=${encodeURIComponent(client)}&name=${encodeURIComponent(f.name)}`)
    x.upload.onprogress = e => e.lengthComputable && setPct(Math.round(100 * e.loaded / e.total))
    x.onload = () => { setPct(null); try { const j = JSON.parse(x.responseText); toast(j.result || j.error) } catch { toast('upload failed') }; load() }
    x.onerror = () => { setPct(null); toast('upload failed') }
    x.send(f)
  }
  return <Card title="Long videos" end={<span className="row">
      <input ref={inp} type="file" hidden accept=".mp4,.mov,.m4v,.mkv,video/*" onChange={e => send(e.target.files?.[0])} />
      <button className="btn sm" onClick={() => inp.current?.click()} disabled={pct !== null}><Upload />{pct !== null ? `Uploading ${pct}%` : 'Clip video'}</button></span>}>
    <p className="small muted" style={{ marginTop: 0 }}>Every good moment becomes its own short (7 at most), rated 0–100 on hook, payoff, energy, emotion, standalone and pace. Their cuts go to the queue by themselves.</p>
    {runs.length ? <ul className="list">{runs.map(r => <li key={r.video} style={{ flexDirection: 'column', alignItems: 'stretch' }}>
      <span className="txt"><b>{r.video.split('/').pop()}</b><small>{mmss(r.sec)} · {r.rated} windows rated · {r.moments.length} moment{r.moments.length === 1 ? '' : 's'} · {ago(r.ts)}</small></span>
      <div className="chips">{r.moments.map(m => <button key={m.start} className="pill" onClick={() => m.vid && go(`video/${client}/${m.vid}`, true)}
        title={m.reasons.join('; ')}>{mmss(m.start)} · {m.score}</button>)}</div></li>)}</ul>
      : <Empty>No long videos yet.</Empty>}
  </Card>
}

// Adobe round trip: export a version for Premiere/After Effects, bring a hand edit back as the next version
function AdobeCard({ client, vid, version }: { client: string; vid: string; version: number }) {
  const toast = useToast()
  const [out, setOut] = useState<{ result: string; folder: string; files: string[] } | null>(null)
  const [busy, setBusy] = useState('')
  const inp = useRef<HTMLInputElement>(null)
  const exp = async () => {
    setBusy('Exporting…')
    const r = await fetch('/api/adobe', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ client, vid, version }) })
    const j = await r.json(); setBusy(''); if (!r.ok) return toast(j.error); setOut(j)
  }
  const back = async (files: FileList | null) => {
    const f = files?.[0]; if (!f) return
    setBusy(`Uploading ${f.name}…`)
    const r = await fetch(`/api/handedit?client=${encodeURIComponent(client)}&vid=${encodeURIComponent(vid)}&name=${encodeURIComponent(f.name)}`, { method: 'POST', body: f })
    const j = await r.json(); setBusy(''); toast(j.result || j.error)
  }
  return <Card title="Adobe">
    <div className="stack">
      <div className="row wrap">
        <button className="btn sm" onClick={exp} disabled={!!busy}><FileOutput />Export v{version} for Premiere + AE</button>
        <button className="btn ghost sm" onClick={() => inp.current?.click()} disabled={!!busy}><Upload />Bring back a hand edit</button>
        <input ref={inp} type="file" hidden accept=".mp4,.mov,.m4v" onChange={e => back(e.target.files)} />
        {busy && <span className="small muted">{busy}</span>}
      </div>
      {out && <div className="small"><b>{out.result}.</b> {out.files.map(f => f.split('/').pop()).join(', ')} <OpenFolder path={out.folder} label="Show" />
        <p className="muted" style={{ margin: '6px 0 0' }}>Premiere: File, Import the .xml, then the .srt (drag it onto the timeline as captions). After Effects: File, Scripts, Run Script File, pick the .jsx.</p></div>}
      <p className="small muted" style={{ margin: 0 }}>A hand edit comes back as the next version; it is measured (length, cuts, loudness, sound) and the changes are written into its plan, and your phone gets a ping.</p>
    </div>
  </Card>
}

// Footage viewer: watch any source clip or photo and ask Claude to include or drop it (saves a locked note on the
// latest version). Assets used in the plan with their licence. (Moved here from the retired Edit Desk.)
function Footage({ v, onNote }: { v: Video; onNote: () => void }) {
  const toast = useToast()
  const [sel, setSel] = useState('')
  const latest = v.renders.at(-1)
  const items = [...v.clips.map(c => ({ ...c, photo: false })), ...v.photos.map(p => ({ ...p, sec: 0, kind: 'photo', text: '', photo: true }))]
  const cur = items.find(x => x.name === sel)
  const info = (x: typeof items[number]) => {
    const m = x.photo ? v.map?.photos?.[x.name] : v.map?.clips?.[x.name]
    return [x.photo ? 'photo' : tc(x.sec), !x.photo && (m as { silent?: boolean } | undefined)?.silent ? 'no recorded sound' : '',
      v.excluded[x.name] ? `removed by you (${v.excluded[x.name]})` : x.used ? `used ${x.photo ? '' : tc(x.used)}`.trim() : 'not used',
      (m as { summary?: string } | undefined)?.summary || m?.caption || ''].filter(Boolean).join(' · ')
  }
  const ask = async (x: typeof items[number]) => {
    if (!latest) return
    const text = x.used ? `Drop ${x.name} from the next version (picked in the footage viewer).` : `Include ${x.name} in the next version (picked in the footage viewer).`
    try { const n = await api.note(v.client, v.vid, latest.v, text); toast(`Saved ${n.id}`); onNote() } catch (e) { toast(e instanceof Error ? e.message : 'could not save') }
  }
  return <div className="grid g2" style={{ gridTemplateColumns: 'minmax(0, 1.6fr) minmax(0, 1fr)' }}>
    <Card title="Footage" end={<span className="chip">{v.clips.filter(c => c.used).length}/{v.clips.length} clips · {v.photos.filter(p => p.used).length}/{v.photos.length} photos used</span>}>
      <div className="stack">
        {cur && <div className="stack" style={{ gap: 8 }}>
          {cur.photo ? <img src={cur.url} alt={cur.name} style={{ borderRadius: 18, maxHeight: 'calc(50vh / var(--z))', objectFit: 'contain', background: '#000' }} />
            : <video src={cur.url} controls playsInline preload="metadata" key={cur.url} />}
          <div className="row wrap"><b>{cur.name}</b><span className="small muted clamp2" style={{ flex: 1 }}>{info(cur)}</span>
            {!v.excluded[cur.name] && latest && <button className="btn sm" onClick={() => ask(cur)}>{cur.used ? 'Drop' : 'Include'} {cur.photo ? 'photo' : 'clip'}</button>}</div>
        </div>}
        <ul className="list compact scroll" style={{ maxHeight: 'calc(42vh / var(--z))' }}>{items.map(x => <li key={x.name} className="click" onClick={() => setSel(x.name === sel ? '' : x.name)} aria-current={x.name === sel}>
          <span className={`tally ${v.excluded[x.name] ? 'live' : x.used ? 'ok' : ''}`} />
          {x.photo ? <ImageIc size={14} aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}
          <span className="txt"><b>{x.name}</b><small className="clamp2">{info(x)}</small></span></li>)}</ul>
      </div>
    </Card>
    <Assets v={v} onNote={onNote} />
  </div>
}

// Sounds in the plan, playable, with Drop (a note for the next version), and unused library sounds that could
// replace them below (same kind, most shared tags; client-safe only for free_only profiles).
function Assets({ v, onNote }: { v: Video; onNote: () => void }) {
  const toast = useToast()
  const [sel, setSel] = useState('')
  const latest = v.renders.at(-1)
  const noted = (f: string) => v.notes.some(n => n.text.includes(f))
  const ask = async (text: string) => {
    if (!latest) return
    try { const n = await api.note(v.client, v.vid, latest.v, text); toast(`Saved ${n.id}`); onNote() } catch (e) { toast(e instanceof Error ? e.message : 'could not save') }
  }
  const row = (a: { file: string; name: string; kind: string; license: string; ok: boolean }, sub: string, act: ReactNode) => <li key={a.file}
    className="click" onClick={() => setSel(a.file === sel ? '' : a.file)} aria-current={a.file === sel} style={{ flexWrap: 'wrap' }}>
    <span className={`tally ${a.ok ? 'ok' : 'live'}`} /><Play size={14} aria-hidden="true" />
    <span className="txt"><b>{a.name}</b><small className="clamp2">{sub}</small></span>
    <span className={`pill ${a.ok ? 'ok' : 'live'}`}>{a.ok ? 'free' : 'check'}</span>
    {a.file === sel && <div className="row wrap" style={{ width: '100%' }} onClick={e => e.stopPropagation()}>
      <audio src={encodeURI(`/f/Assets/${a.file}`)} controls autoPlay preload="none" style={{ flex: 1, minWidth: 180 }} />{latest && act}</div>}
  </li>
  const rec = v.recommend || []
  return <Card title="Assets in this plan" end={<span className="chip">{v.assets.length}</span>}>
    {v.assets.length ? <ul className="list compact">{v.assets.map(a => row(a, `${a.kind} · ${a.count}× · ${a.license.replace(/ \(.*\)$/, '')}${noted(`Drop ${a.file}`) ? ' · drop asked' : ''}`,
      <button className="btn sm" disabled={noted(`Drop ${a.file}`)} onClick={() => ask(`Drop ${a.file} from the next version (picked in assets).`)}>Drop {a.kind === 'sfx' ? 'sound' : a.kind}</button>))}</ul>
      : <Empty>No sfx or music in this plan.</Empty>}
    {v.fonts.length > 0 && <div className="chips" style={{ marginTop: 10 }}>{v.fonts.map(f => <span key={f} className="pill">{f.replace(/\.[ot]tf$/, '').replace(/[-_]/g, ' ')}</span>)}</div>}
    {rec.length > 0 && <>
      <h3 className="small" style={{ margin: '14px 0 4px' }}>Recommended</h3>
      <ul className="list compact scroll" style={{ maxHeight: 'calc(40vh / var(--z))' }}>{rec.map(a => row(a,
        `for ${a.for.split('/').pop()?.replace(/\.\w+$/, '')}${a.sec ? ` · ${tc(+a.sec)}` : ''}${a.shared.length ? ` · ${a.shared.slice(0, 3).join(', ')}` : ''}`,
        <button className="btn sm" onClick={() => ask(`Use ${a.file} instead of ${a.for} in the next version (recommended in assets).`)}>Use this</button>))}</ul>
    </>}
  </Card>
}

// note text with its [m:ss.s] timestamps turned into chips that seek the player
function withStamps(text: string, seek: (t: number) => void): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  for (const s of stamps(text)) {
    out.push(text.slice(last, s.at))
    out.push(<button key={s.at} className="stampc" onClick={() => seek(s.t0)} title="Jump there">{s.raw.slice(1, -1)}</button>)
    last = s.at + s.raw.length
  }
  out.push(text.slice(last))
  return out
}

export default function Work({ client }: { client?: string }) {
  const { ov } = useOverview()
  const go = useNav()
  const [stage, setStage] = useState('all')
  const vids = useMemo(() => (ov?.videos || []).filter(v => (!client || v.client === client) && (stage === 'all' || v.stage === stage))
    .sort((a, b) => b.updated - a.updated), [ov, client, stage])
  if (!ov) return null
  const label = client ? ov.clients.find(c => c.client === client)?.label || client : 'All work'
  const all = ov.videos.filter(v => !client || v.client === client)
  const n = (st: string) => all.filter(v => v.stage === st).length
  const open = (v: typeof all[number]) => go(routeOf(v), true)
  return <>
    <Head title={`${label},`} dim={`${all.length} video${all.length === 1 ? '' : 's'}.`} lede="Open a video in its own tab to review it, leave notes or approve it.">
      {client && <OpenFolder path={`${client}/edits`} label="Edits folder" />}
    </Head>
    {client && <LongVideos client={client} />}
    <div className="row wrap" style={{ justifyContent: 'space-between' }}>
      <h2>{stage === 'all' ? 'Every video' : STAGE[stage as keyof typeof STAGE].label}<span className="muted" style={{ fontWeight: 500 }}> · newest first</span></h2>
      <div className="seg" role="group" aria-label="Filter by stage">
        {['all', 'review', 'notes', 'approved', 'dropped'].map(s => <button key={s} aria-pressed={stage === s} onClick={() => setStage(s)}>{s === 'all' ? 'All' : STAGE[s as keyof typeof STAGE].label}
          <span className="n"> {s === 'all' ? all.length : n(s)}</span></button>)}
      </div>
    </div>
    {vids.length ? <div className="grid g3 vgrid">{vids.map(v => {
      const k = Math.min(8, v.renders)
      return <div key={v.client + v.vid} className={`card vcard click ${v.stage === 'dropped' ? 'dropped' : ''}`} role="button" tabIndex={0} onClick={() => open(v)} onKeyDown={e => e.key === 'Enter' && open(v)}>
        <div className="row"><span className="chip"><Tally tone={STAGE[v.stage].tone} label={STAGE[v.stage].label} />{STAGE[v.stage].label}</span><span className="arrow" aria-hidden="true"><ArrowUpRight /></span></div>
        <h2>{v.title}{v.score != null && <span className="pill" style={{ marginLeft: 8, verticalAlign: 'middle' }} title="moment score">{v.score}/100</span>}</h2>
        <p className="small muted vnext">{v.next}</p>
        <div className="vfoot">
          <span className="vers" role="img" aria-label={`${v.renders} version${v.renders === 1 ? '' : 's'}`} title={`${v.renders} versions · ${v.notes} notes`}>
            {Array.from({ length: k }, (_, i) => <i key={i} className={i === k - 1 ? (v.stage === 'approved' ? 'on' : v.stage === 'review' ? 'rev' : '') : ''} />)}</span>
          <span className="tc muted">{v.latest ? `${v.latest.name} · ${tc(v.latest.sec)}` : 'no render yet'}</span>
        </div>
        {next(v)}
      </div> })}</div> : <Card><Empty>{all.length ? 'No videos at this stage.' : 'No videos yet. Drop a video or a folder of clips on Home to start one.'}</Empty></Card>}
  </>
}

// one next step per card (UI audit 48), two words each
function NextStep({ v }: { v: VideoRow }) {
  const toast = useToast()
  const go = useNav()
  const stop = (f: () => void) => (e: React.MouseEvent) => { e.stopPropagation(); f() }
  const render = () => api.render(v.client, v.vid).then(r => toast(r.result)).catch(e => toast(e.message))
  const b = v.stage === 'planned' ? ['Render cut', render] : v.stage === 'replanned' ? ['Render video', render]
    : v.stage === 'review' ? ['Review video', () => go(routeOf(v))] : v.stage === 'notes' ? ['Apply notes', () => go(routeOf(v))]
    : v.stage === 'approved' && v.final ? ['Open final', () => api.open(v.final!).catch(e => toast(e.message))] : null
  return b ? <button className="btn sm next" onClick={stop(b[1] as () => void)}>{b[0] as string}</button> : null
}
const next = (v: VideoRow) => <NextStep v={v} />

export function VideoPage({ client, vid }: { client: string; vid: string }) {
  const go = useNav()
  const [v, setV] = useState<Video | null>(null)
  const [err, setErr] = useState('')
  const [ver, setVer] = useState<number | null>(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const seekRef = useRef<(t: number) => void>(() => {})
  const timeRef = useRef<() => number>(() => 0)
  const toast = useToast()
  const { ov } = useOverview()
  const load = () => api.video(client, vid).then(x => { setV(x); setVer(p => p ?? x.renders.at(-1)?.v ?? null) }).catch(e => setErr(e.message))
  const stamp = ov?.videos.find(x => x.client === client && x.vid === vid)?.updated
  useEffect(() => { load() }, [client, vid, stamp]) // eslint-disable-line react-hooks/exhaustive-deps
  if (err) return <Empty>{err}</Empty>
  if (!v) return <Empty>Loading…</Empty>
  const r = v.renders.find(x => x.v === ver) || v.renders.at(-1)
  const notes = v.notes.filter(n => n.version === r?.v)
  const earlier = v.notes.filter(n => n.version < (r?.v ?? 0)).sort((a, b) => b.ts - a.ts)
  const latestShown = r?.v === v.renders.at(-1)?.v
  const approve = async () => {
    if (!r) return
    setBusy(true)
    try { const n = await api.note(client, vid, r.v, 'approved', true); toast(n.cut_approved ? `Cut ${r.name} approved: the finish renders next` : `Approved: making the final from ${r.name}`); load() }
    catch (e) { toast(e instanceof Error ? e.message : 'could not approve') } finally { setBusy(false) }
  }
  const apply = async () => {
    setBusy(true)
    try {
      const j = await api.instruct(client, vid, notes.map(n => n.text).join('\n'))
      if (j.done?.length) { await api.render(client, vid); toast(`Changed: ${j.done.join('; ')}. v${(r?.v ?? 0) + 1} renders next.`) }
      else toast(`Nothing to change automatically${j.unsupported?.length ? `: ${j.unsupported.join('; ')}` : ''}. Open editor to do it by hand.`)
      load()
    } catch (e) { toast(e instanceof Error ? e.message : 'could not apply the notes') } finally { setBusy(false) }
  }
  const save = async () => {
    if (!text.trim() || !r) return
    const t = timeRef.current()
    const at = needsTime(text) && t > 0 ? fmtStamp(t) : ''
    try {
      const n = await api.note(client, vid, r.v, at ? `[${at}] ${text.trim()}` : text)
      toast(n.cut_approved ? `Cut ${r.name} approved: the finish renders next` : n.finalizing ? `Approved: finalizing ${r.name} in the queue` : `Saved ${n.id}${at ? ` at ${at}` : ''}`); setText(''); load()
    } catch (e) { toast(e instanceof Error ? e.message : 'could not save') }
  }
  return <>
    <Head title={v.title} lede={<><span className="chip" style={{ marginRight: 8 }}><Tally tone={STAGE[v.stage].tone} />{STAGE[v.stage].label}</span>{v.next}</>}>
      <div className="row wrap">
        <button className="btn sm" onClick={() => go(`edit/${client}/${vid}`, true)}>Open editor</button>
        <details className="more"><summary className="btn ghost sm" aria-label="More actions">⋯</summary>
          <div className="menu">
            <OpenFolder path={`${client}/edits/${vid}`} label="Open plan" />
            <OpenFolder path={`${client}/renders/${vid}`} label="Open renders" />
            {v.footage && <OpenFolder path={v.footage} label="Open footage" />}
            {v.final && <OpenFolder path={v.final} label="Open final" />}
            {v.stage !== 'dropped' && <DropButton onDrop={() => api.note(client, vid, v.renders.at(-1)?.v ?? 0, 'dropped').then(() => { toast('Dropped'); load() }).catch(e => toast(e.message))} />}
          </div></details>
      </div>
    </Head>
    {v.stage === 'dropped' && <DroppedBanner onClear={() => fetch('/api/clear', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ client, vid }) })
      .then(r => r.json()).then(j => { toast(j.result || j.error); load() })} />}
    {v.stage === 'approved' && <div className="lock" style={{ flexWrap: 'wrap' }}><Lock size={16} aria-hidden="true" />
      <span className="small" style={{ flex: 1, minWidth: 220 }}><b>{v.renders.at(-1)?.name} is approved and locked.</b> Nothing re-renders it by accident. Leave a note with a change to reopen it.</span></div>}
    <div className="grid g2" style={{ gridTemplateColumns: 'minmax(0, 1.6fr) minmax(0, 1fr)' }}>
      <Card title={r ? `${r.name}${r.stage === 'cut' ? ' · cut (picture only)' : r.stage === 'finish' ? ' · finished' : ''} · ${tc(r.sec)}` : 'No render yet'}
        end={r?.I != null ? <span className="pill" title={`${r.I} LUFS (target -14)`}>{Math.abs(r.I + 14) <= 1 ? 'loudness ok' : `loudness ${r.I > -14 ? '+' : ''}${(r.I + 14).toFixed(1)} dB`}</span> : undefined}>
        <Review v={v} version={r?.v ?? null} setVersion={setVer} seekRef={seekRef} timeRef={timeRef}
          onInsert={s => { setText(x => (x && !x.endsWith(' ') && !x.endsWith('\n') ? x + ' ' : x) + s); setTimeout(() => document.getElementById('note')?.focus(), 0) }} />
        {(r?.url || v.final) && <div className="row wrap" style={{ marginTop: 10 }}>
          {r?.url && <a className="btn ghost sm" href={r.url} download={`${vid}-${r.name}.mp4`}><Download />Download {r.name}</a>}
          {v.final && <a className="btn ghost sm" href={`/f/${v.final}`} download><Download />Download final</a>}
        </div>}
        {r?.plan && <p className="small" style={{ whiteSpace: 'pre-wrap', marginBottom: 0 }}>{r.plan}</p>}
      </Card>
      <Card title={`Notes on ${r?.name || '–'}`} end={<span className="pill">{notes.length}</span>}>
        <div className="stack">
          {r && latestShown && v.stage !== 'approved' && v.stage !== 'dropped' && <div className="decide">
            <button className="btn ember" onClick={approve} disabled={busy}><Check aria-hidden="true" />{r.stage === 'cut' ? 'Approve cut' : 'Approve final'}</button>
            {notes.length > 0 && <button className="btn sm" onClick={apply} disabled={busy} title="The local model turns these notes into plan changes, then the next version renders">{busy ? 'Working…' : 'Apply notes'}</button>}
            <span className="small muted">{r.stage === 'cut' ? 'Approving locks the picture; captions, sound and music are added next.' : 'Approving makes the final file.'} Or write what to change below.</span>
          </div>}
          {notes.length ? <ul className="list">{notes.map(n => <li key={n.id}><span className="tc muted">{n.id}</span><span className="txt">
            <b style={{ whiteSpace: 'pre-wrap', fontWeight: 500 }}>{withStamps(n.text, t0 => seekRef.current(t0))}</b><small>{ago(n.ts)}</small></span></li>)}</ul>
            : <Empty>No notes on this version yet.</Empty>}
          {r && <>
            <label className="small" htmlFor="note">{r.stage === 'cut' ? 'This is the cut: picture and timing only.' : `What should change in ${r.name}?${r.stage === 'finish' ? ' Start with "recut" to reopen the cut.' : ''}`} The player's time is saved with the note unless the note says when.</label>
            <textarea id="note" value={text} onChange={e => setText(e.target.value)} placeholder="[0:12.4] the music drops here" />
            <div className="row"><button className="btn ember" onClick={save} disabled={!text.trim()}><Send />Save note</button>
              {!text.trim() && <span className="small muted">Write a note to save it.</span>}</div>
          </>}
          {earlier.length > 0 && <>
            <h3 className="small" style={{ margin: '6px 0 0' }}>Earlier notes</h3>
            <ul className="list compact scroll" style={{ maxHeight: 'calc(36vh / var(--z))' }}>{earlier.map(n => <li key={n.id}><span className="tc muted">{n.id}</span>
              <span className="txt" style={{ flexDirection: 'column', alignItems: 'stretch' }}><b style={{ whiteSpace: 'pre-wrap', fontWeight: 500 }}>{n.text}</b><small>{ago(n.ts)}</small></span></li>)}</ul>
          </>}
        </div>
      </Card>
    </div>
    {r && latestShown && v.stage !== 'approved' && v.stage !== 'dropped' && <div className="phonebar">
      <button className="btn sm" onClick={() => { const n = document.getElementById('note'); n?.scrollIntoView({ behavior: 'smooth', block: 'center' }); setTimeout(() => n?.focus(), 300) }}>Add note</button>
      <button className="btn ember sm" onClick={approve} disabled={busy}>{r.stage === 'cut' ? 'Approve cut' : 'Approve final'}</button></div>}
    {v.moment && <MomentCard m={v.moment} />}
    {r && <AdobeCard client={client} vid={vid} version={r.v} />}
    <Footage v={v} onNote={load} />
    <Card title="Work log"><ul className="list">{v.events.slice(0, 12).map((e, k) => <li key={k}><span className="tc muted" style={{ width: 90 }}>{ago(e.t)}</span><span className="txt"><b style={{ fontWeight: 500 }}>{e.what}</b></span></li>)}</ul></Card>
  </>
}
