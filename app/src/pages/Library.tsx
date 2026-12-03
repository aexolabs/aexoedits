import { useEffect, useMemo, useRef, useState } from 'react'
import { Download, Link2, Play, Upload } from 'lucide-react'
import { api, type CatalogRow } from '../api'
import { bytes, dur, useNav, useOverview, useToast } from '../lib'
import { Card, Empty, Head, OpenFolder } from '../ui'

type Tab = 'assets' | 'fonts' | 'get' | 'docs'
const TECH = ['transitions', 'motion', 'effects', 'vfx', 'sfx', 'color', 'typography']

export default function Library() {
  const [tab, setTab] = useState<Tab>('assets')
  const lib = useOverview().ov?.library
  return <>
    <Head title="Library," dim={lib ? `${lib.total} assets.` : ''} lede="Sounds, music, overlays, templates and fonts. Client work shows only what is safe for clients (free, no attribution, no subscription).">
      <div className="seg" role="tablist" aria-label="Library">{([['assets', 'Assets', lib?.total], ['fonts', 'Fonts', lib?.fonts.length], ['get', 'Get assets'], ['docs', 'Docs']] as [Tab, string, number?][]).map(([k, l, n]) =>
        <button key={k} role="tab" aria-selected={tab === k} aria-pressed={tab === k} onClick={() => setTab(k)}>{l}{n ? <span className="n"> {n}</span> : null}</button>)}</div>
    </Head>
    {lib && tab === 'assets' && <p className="small muted" style={{ marginTop: 0 }}>{lib.total ? `${lib.ok} of ${lib.total} are safe for client work (free, no attribution, no subscription): ${lib.kinds.sfx?.total ?? 0} sound effects, ${lib.kinds.music?.total ?? 0} music tracks.`
      : 'No assets yet. Add your own sounds and music below, or paste a link in Get assets.'}</p>}
    {tab === 'assets' ? <Assets /> : tab === 'fonts' ? <Fonts /> : tab === 'get' ? <GetAssets /> : <Docs />}
  </>
}

// the app's own reading material (technique notes, lessons, spec) moved here from the sidebar
function Docs() {
  const go = useNav()
  const doc = (p: string) => go(`doc/${encodeURIComponent(p)}`, true)
  const rows: [string, string][] = [['Techniques', 'Styles/README.md'], ...TECH.map(x => [x[0].toUpperCase() + x.slice(1), `Styles/techniques/${x}.md`] as [string, string]),
    ['Lessons', 'LESSONS.md'], ['App spec', 'notes/aexoedits-spec.md'],
    ['Privacy', 'PRIVACY.md'], ['Licences', 'THIRD_PARTY.md'], ['Changes', 'CHANGELOG.md']]
  return <Card title="Docs"><ul className="list compact">{rows.map(([l, p]) => <li key={p}><span className="txt"><b>{l}</b><small className="mono">{p}</small></span>
    <span className="end"><button className="btn ghost sm" onClick={() => doc(p)}>Open doc</button></span></li>)}</ul></Card>
}

function Assets() {
  const [rows, setRows] = useState<CatalogRow[] | null>(null)
  const [q, setQ] = useState('')
  const [kind, setKind] = useState('all')
  const [mode, setMode] = useState<'client' | 'personal'>('client')
  const [playing, setPlaying] = useState('')
  const load = () => api.library().then(r => setRows(r.rows))
  useEffect(() => { load() }, [])
  const kinds = useMemo(() => [...new Set((rows || []).map(r => r.kind))].sort(), [rows])
  const shown = useMemo(() => (rows || []).filter(r => (kind === 'all' || r.kind === kind) && (mode === 'personal' || r.safe === 'True')
    && (!q || `${r.path} ${r.tags} ${r.category}`.toLowerCase().includes(q.toLowerCase()))).slice(0, 300), [rows, q, kind, mode])
  if (!rows) return <Empty>Loading…</Empty>
  return <>
    <div className="row wrap">
      <input type="search" placeholder="Search tags, names, packs…" value={q} onChange={e => setQ(e.target.value)} style={{ maxWidth: 340 }} aria-label="Search the library" />
      <div className="seg" role="group" aria-label="Licence mode">{(['client', 'personal'] as const).map(m => <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{m === 'client' ? 'Client work' : 'Personal'}</button>)}</div>
      <div className="seg" role="group" aria-label="Kind">{['all', ...kinds].map(k => <button key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{k}</button>)}</div>
      <OpenFolder path="Assets" />
    </div>
    <Importer onDone={() => setTimeout(load, 12000)} />
    <Card title={`${shown.length}${shown.length === 300 ? '+' : ''} shown of ${rows.length}`} pad={!shown.length}>
      {!shown.length ? <Empty>{rows.length ? 'Nothing matches. Clear the search or switch to Personal.' : 'No assets yet. Add files above, or get some from a link in Get assets.'}</Empty> : <div className="scroll"><table className="t"><thead><tr><th></th><th>Name</th><th>Kind</th><th>Tags</th><th>Length</th><th>Licence</th></tr></thead>
        <tbody>{shown.map(r => { const url = `/f/Assets/${r.path.replace(/\\/g, '/')}`; const audio = /\.(wav|mp3|ogg|flac|m4a|aif)$/i.test(r.path)
          return <tr key={r.path}>
            <td>{audio && <button className="btn ghost sm icon" title="Preview" aria-label="Preview" onClick={() => setPlaying(playing === url ? '' : url)}><Play /></button>}</td>
            <td style={{ maxWidth: 380, overflowWrap: 'anywhere' }}>{r.path.split(/[\\/]/).pop()}</td><td>{r.kind}</td>
            <td className="small muted" style={{ maxWidth: 260 }}>{r.tags}</td><td className="tc">{r.sec ? `${Number(r.sec).toFixed(1)} s` : ''}</td>
            <td><span className={`pill ${r.safe === 'True' ? 'ok' : 'warn'}`} title={r.license}>{r.safe === 'True' ? 'client-safe' : r.license || 'check'}</span></td></tr> })}</tbody></table></div>}
    </Card>
    {playing && <audio src={playing} autoPlay controls style={{ position: 'fixed', bottom: 84, right: 18, zIndex: 40 }} onEnded={() => setPlaying('')} />}
  </>
}

const KINDS = ['sfx', 'music', 'vfx', 'luts']
function Importer({ onDone }: { onDone: () => void }) {
  const toast = useToast()
  const [kind, setKind] = useState('sfx')
  const [cat, setCat] = useState('')
  const [lic, setLic] = useState<'client' | 'personal' | 'unknown'>('unknown')
  const [status, setStatus] = useState('')
  const inp = useRef<HTMLInputElement>(null)
  const send = async (files: FileList | null) => {
    if (!files?.length) return
    for (const f of Array.from(files)) {
      setStatus(`Adding ${f.name} (${bytes(f.size)})…`)
      const r = await fetch(`/api/assets/import?kind=${kind}&category=${encodeURIComponent(cat || 'misc')}&license=${lic}&name=${encodeURIComponent(f.name)}`, { method: 'POST', body: f })
      const j = await r.json(); if (!r.ok) { toast(j.error); setStatus(''); return }
    }
    setStatus(''); toast(`Added ${files.length} file${files.length > 1 ? 's' : ''}; the catalog updates in a few seconds`); onDone()
  }
  return <Card title="Add your own assets">
    <div className="row wrap">
      <div className="seg" role="group" aria-label="Kind">{KINDS.map(k => <button key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{k}</button>)}</div>
      <input type="text" placeholder="Folder, e.g. whooshes" value={cat} onChange={e => setCat(e.target.value)} style={{ maxWidth: 200 }} aria-label="Category" />
      <div className="seg" role="group" aria-label="Licence">{([['client', 'Free for clients'], ['personal', 'Personal only'], ['unknown', 'Not sure']] as const).map(([k, l]) =>
        <button key={k} aria-pressed={lic === k} onClick={() => setLic(k)}>{l}</button>)}</div>
      <button className="btn sm" onClick={() => inp.current?.click()}><Upload />Choose files</button>
      <input ref={inp} type="file" multiple hidden onChange={e => send(e.target.files)} accept=".wav,.mp3,.aif,.aiff,.flac,.ogg,.m4a,.mp4,.mov,.webm,.png,.jpg,.jpeg,.cube,.ttf,.otf,.zip" />
      {status && <span className="small muted">{status}</span>}
    </div>
    <p className="small muted" style={{ marginBottom: 0 }}>Files land in Assets\{kind}\imports\{cat || 'misc'} with the licence you pick, then show in search. "Not sure" keeps them out of client work.</p>
  </Card>
}

function Fonts() {
  const [fonts, setFonts] = useState<{ family: string; license: string; ok: boolean; files: { name: string; url: string }[] }[] | null>(null)
  const [text, setText] = useState('Your channel · 0:12')
  useEffect(() => { fetch('/api/fonts').then(r => r.json()).then(setFonts) }, [])
  useEffect(() => {  // register each font file once so the previews render in the real face
    fonts?.forEach(f => f.files.forEach(x => { const id = `pv-${x.url}`; if (document.getElementById(id)) return
      const s = document.createElement('style'); s.id = id; s.textContent = `@font-face{font-family:"${CSS.escape(x.url)}";src:url("${x.url}")}`; document.head.appendChild(s) }))
  }, [fonts])
  if (!fonts) return <Empty>Loading…</Empty>
  return <>
    <input type="text" value={text} onChange={e => setText(e.target.value)} aria-label="Preview text" style={{ maxWidth: 420 }} />
    <div className="grid g2">{fonts.map(f => <Card key={f.family} title={f.family} end={<span className={`pill ${f.ok ? 'ok' : 'warn'}`}>{f.license}</span>}>
      <div className="stack" style={{ gap: 6 }}>{f.files.slice(0, 4).map(x =>
        <div key={x.url}><div style={{ fontFamily: `"${CSS.escape(x.url)}", var(--font)`, fontSize: 24, lineHeight: 1.25, overflowWrap: 'anywhere' }}>{text}</div>
          <span className="small muted">{x.name}</span></div>)}</div>
    </Card>)}</div>
  </>
}

interface Inspect { url: string; name: string; size: number; type: string; host: string; license: 'client' | 'personal' | 'unknown'; license_note: string; allowed: boolean; why: string }
interface Dl { id: string; name: string; host: string; size: number; done: number; speed: number; eta: number | null; status: string; dest?: string; error?: string; started: number }

function GetAssets() {
  const toast = useToast()
  const [url, setUrl] = useState('')
  const [info, setInfo] = useState<Inspect | null>(null)
  const [kind, setKind] = useState('sfx')
  const [cat, setCat] = useState('downloads')
  const [lic, setLic] = useState<'client' | 'personal' | 'unknown'>('unknown')
  const [dls, setDls] = useState<{ items: Dl[]; month_mb: number } | null>(null)
  const poll = () => fetch('/api/assets/downloads').then(r => r.json()).then(setDls)
  useEffect(() => { poll(); const t = setInterval(poll, 1500); return () => clearInterval(t) }, [])
  const check = async () => {
    setInfo(null)
    const r = await fetch('/api/assets/inspect', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url }) })
    const j = await r.json(); if (!r.ok) return toast(j.error)
    setInfo(j); setLic(j.license)
  }
  const go = async () => {
    if (!info) return
    const r = await fetch('/api/assets/download', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: info.url, name: info.name, size: info.size, kind, category: cat, license: lic }) })
    const j = await r.json(); toast(r.ok ? 'Downloading' : j.error); if (r.ok) { setInfo(null); setUrl('') }
  }
  return <>
    <Card title="Get a free asset" end={dls && <span className="pill">{dls.month_mb} MB downloaded this month</span>}>
      <div className="stack">
        <form className="row" onSubmit={e => { e.preventDefault(); check() }}>
          <input type="text" placeholder="Paste a direct file link (Pixabay, Mixkit, Freesound…)" value={url} onChange={e => setUrl(e.target.value)} aria-label="Link" />
          <button className="btn" disabled={!url.trim()}><Link2 />Check</button>
        </form>
        {info && <div className="card flat" style={{ padding: 14 }}><div className="stack">
          <div className="row wrap"><b>{info.name}</b><span className="pill">{info.size ? bytes(info.size) : 'size unknown'}</span><span className="pill">{info.type || 'unknown type'}</span><span className="pill">{info.host}</span></div>
          <span className={`small ${info.license === 'client' ? '' : 'muted'}`}>{info.license_note}</span>
          {info.size > 0 && <span className="small muted">About {dur(info.size / 1.25e6)} at 10 Mbit/s.</span>}
          {info.allowed ? <div className="row wrap">
            <div className="seg" role="group" aria-label="Kind">{KINDS.map(k => <button key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{k}</button>)}</div>
            <input type="text" value={cat} onChange={e => setCat(e.target.value)} style={{ maxWidth: 180 }} aria-label="Folder" />
            <div className="seg" role="group" aria-label="Licence">{([['client', 'Free for clients'], ['personal', 'Personal only'], ['unknown', 'Not sure']] as const).map(([k, l]) =>
              <button key={k} aria-pressed={lic === k} onClick={() => setLic(k)}>{l}</button>)}</div>
            <button className="btn" onClick={go}><Download />Download {info.size ? bytes(info.size) : ''}</button>
          </div> : <span className="pill warn">{info.why}</span>}
        </div></div>}
        <p className="small muted" style={{ margin: 0 }}>Nothing downloads until you press Download. Only audio, video, image, font, LUT and zip files; links to this PC or your network are refused.</p>
      </div>
    </Card>
    <Card title="Downloads">
      {dls?.items.length ? <ul className="list">{dls.items.map(d => <li key={d.id} style={{ flexWrap: 'wrap' }}>
        <span className={`tally ${d.status === 'done' ? 'ok' : d.status === 'failed' ? 'live' : 'warn'}`} />
        <span className="txt"><b>{d.name}</b><small>{d.host} · {bytes(d.done)}{d.size ? ` of ${bytes(d.size)}` : ''}{d.status === 'downloading' ? ` · ${bytes(d.speed)}/s${d.eta ? ` · ${dur(d.eta)} left` : ''}` : ''}{d.error ? ` · ${d.error}` : ''}</small></span>
        <span className="end">{d.dest && <OpenFolder path={d.dest} label="Show" />}</span>
        {d.status === 'downloading' && d.size > 0 && <div className="meter" style={{ width: '100%' }}><i style={{ width: `${(100 * d.done) / d.size}%` }} /></div>}</li>)}</ul>
        : <Empty>Nothing downloaded yet.</Empty>}
    </Card>
  </>
}
