import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type CatalogRow } from '../api'
import { ago, bytes, useOverview, useToast } from '../lib'
import { Card, Empty, Head, Tally } from '../ui'

const post = async (url: string, body: unknown) => {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw Object.assign(new Error(j.error || `${r.status}`), { body: j, status: r.status })
  return j
}

// the guide log of one profile: the rules the planner, the local model and any coordinator follow
function Guide({ client, onClose }: { client: string; onClose: () => void }) {
  const toast = useToast()
  const [text, setText] = useState<string | null>(null), [path, setPath] = useState('')
  useEffect(() => { fetch(`/api/profile/${encodeURIComponent(client)}/guide`).then(r => r.json()).then(j => { setText(j.text ?? ''); setPath(j.path || '') }) }, [client])
  const save = () => post(`/api/profile/${encodeURIComponent(client)}/guide`, { text }).then(j => toast(j.result)).catch(e => toast(e.message))
  if (text === null) return <p className="small muted">Loading the guide…</p>
  return <div style={{ marginTop: 10 }}>
    <p className="small muted" style={{ marginTop: 0 }}>Plain lines under each heading are your rules: the planner, the local model and any coordinator follow them. Lines between the <span className="mono">learned</span> markers are rewritten after each approval and hand edit. File: <span className="mono">{path}</span></p>
    <textarea value={text} onChange={e => setText(e.target.value)} aria-label={`Guide for ${client}`} spellCheck rows={18} style={{ width: '100%', fontFamily: 'var(--mono, monospace)', fontSize: 13 }}
      onKeyDown={e => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save() } }} />
    <div className="row" style={{ gap: 8, marginTop: 6 }}><button className="btn sm" onClick={save}>Save guide</button><button className="linkbtn" onClick={onClose}>close</button></div>
  </div>
}

// manage profiles (types of work): add, rename, edit the guide, remove (to the Recycle Bin, after typing the name)
function Clients() {
  const toast = useToast()
  const { refresh } = useOverview()
  const [rows, setRows] = useState<{ client: string; label: string; videos: number; approved: number; path: string }[]>([])
  const [name, setName] = useState(''), [label, setLabel] = useState('')
  const [removing, setRemoving] = useState<{ client: string; typed: string } | null>(null)
  const [guide, setGuide] = useState('')
  const load = () => fetch('/api/clients').then(r => r.json()).then(x => Array.isArray(x) && setRows(x))
  useEffect(() => { load() }, [])
  const act = (body: object, done?: () => void) => post('/api/clients', body).then(j => { toast(j.result); load(); refresh(); done?.() }).catch(e => toast(e.message))
  return <Card title="Profiles" end={<span className="pill">{rows.length}</span>}>
    <ul className="list">{rows.map(c => <li key={c.client}>
      <span className="txt"><b>{c.label}</b><small>{c.client} · {c.videos} video{c.videos === 1 ? '' : 's'} · {c.approved} final</small></span>
      <span className="end">
        <button className="btn ghost sm" onClick={() => { const l = prompt(`New name shown for ${c.client}`, c.label); if (l) act({ action: 'label', name: c.client, label: l }) }}>Rename</button>
        <button className="btn ghost sm" aria-pressed={guide === c.client} onClick={() => setGuide(guide === c.client ? '' : c.client)}>Guide</button>
        <button className="btn ghost sm" onClick={() => api.open(c.path).catch(e => toast(e.message))}>Open</button>
        <button className="btn ghost sm" onClick={() => setRemoving({ client: c.client, typed: '' })}>Remove</button></span></li>)}</ul>
    {guide && <Guide client={guide} key={guide} onClose={() => setGuide('')} />}
    {removing && <div className="lock dropped" style={{ flexWrap: 'wrap' }}>
      <span className="small" style={{ flex: 1, minWidth: 220 }}>Remove <b>{removing.client}</b>? Its folder (plans, notes, renders, finals) goes to the Recycle Bin. Type the name to confirm:</span>
      <input type="text" value={removing.typed} onChange={e => setRemoving({ ...removing, typed: e.target.value })} aria-label="Type the profile name" style={{ width: 180 }} />
      <button className="btn sm" disabled={removing.typed !== removing.client} onClick={() => act({ action: 'remove', name: removing.client, confirm: removing.typed }, () => setRemoving(null))}>Remove</button>
      <button className="linkbtn" onClick={() => setRemoving(null)}>cancel</button></div>}
    <div className="fields" style={{ marginTop: 10 }}>
      <label className="fld"><span>New profile (folder)</span><input type="text" value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Podcast clips" /></label>
      <label className="fld"><span>Name shown</span><input type="text" value={label} onChange={e => setLabel(e.target.value)} placeholder="e.g. Weekly podcast" /></label>
    </div>
    <button className="btn sm" style={{ marginTop: 8 }} disabled={!name.trim()} onClick={() => act({ action: 'add', name: name.trim(), label: label.trim() }, () => { setName(''); setLabel('') })}>Add profile</button>
    <p className="small muted" style={{ marginBottom: 0 }}>A profile is one type of work (a client, a channel, a format) with its own guide, look and learned habits. New ones start from the General guide.</p>
  </Card>
}

// manage assets: find, mark client-safe or not, remove (refused while a plan uses it), add with a licence
function Assets() {
  const toast = useToast()
  const inp = useRef<HTMLInputElement>(null)
  const [rows, setRows] = useState<CatalogRow[]>([])
  const [q, setQ] = useState(''), [kind, setKind] = useState('all'), [safe, setSafe] = useState('all')
  const [add, setAdd] = useState({ kind: 'sfx', category: 'misc', license: 'client' })
  const [confirm, setConfirm] = useState<{ path: string; used?: string[] } | null>(null)
  const load = () => api.library().then(r => setRows(r.rows)).catch(() => {})
  useEffect(() => { load() }, [])
  const shown = useMemo(() => { const w = q.toLowerCase().split(/\s+/).filter(Boolean)
    return rows.filter(r => (kind === 'all' || r.kind === kind) && (safe === 'all' || (safe === 'yes') === (r.safe === 'True'))
      && w.every(x => (r.path + ' ' + r.tags).toLowerCase().includes(x))).slice(0, 60) }, [rows, q, kind, safe])
  const p = (r: CatalogRow) => r.path.replace(/\\/g, '/')
  const classify = (r: CatalogRow, ok: boolean) => post('/api/assets/manage', { action: 'classify', path: p(r), ok })
    .then(j => { toast(j.result); setRows(rs => rs.map(x => p(x) === p(r) ? { ...x, safe: String(ok === true ? 'True' : 'False'), license: ok ? 'client-safe (set by you)' : 'not client-safe (set by you)' } : x)) })
    .catch(e => toast(e.message))
  const remove = (path: string, force = false) => post('/api/assets/manage', { action: 'remove', path, force })
    .then(j => { toast(j.result); setConfirm(null); setRows(rs => rs.filter(x => p(x) !== path)) })
    .catch((e: Error & { body?: { used?: string[] }; status?: number }) => { if (e.status === 409) setConfirm({ path, used: e.body?.used }); else toast(e.message) })
  const upload = (files: FileList | null) => { if (!files) return
    Promise.all([...files].map(f => fetch(`/api/assets/import?kind=${add.kind}&category=${encodeURIComponent(add.category)}&license=${add.license}&name=${encodeURIComponent(f.name)}`, { method: 'POST', body: f }).then(r => r.json())))
      .then(js => { toast(js.map(j => j.result || j.error).join('; ')); setTimeout(load, 4000) }) }
  const kinds = [...new Set(rows.map(r => r.kind))].sort()
  return <Card title="Assets" end={<span className="pill">{rows.filter(r => r.safe === 'True').length} client-safe / {rows.length}</span>}>
    <div className="row wrap" style={{ marginBottom: 8 }}>
      <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="find: whoosh, kenyset, music…" aria-label="Find assets" style={{ flex: 1, minWidth: 180 }} />
      <select className="btn ghost sm" value={kind} onChange={e => setKind(e.target.value)} aria-label="Kind"><option value="all">all kinds</option>{kinds.map(k => <option key={k}>{k}</option>)}</select>
      <select className="btn ghost sm" value={safe} onChange={e => setSafe(e.target.value)} aria-label="Client-safe"><option value="all">any licence</option><option value="yes">client-safe</option><option value="no">not client-safe</option></select>
    </div>
    <ul className="list compact">{shown.map(r => <li key={r.path}>
      <label className="row" title="Client-safe: free, no attribution, no subscription" style={{ gap: 6 }}><input type="checkbox" checked={r.safe === 'True'} onChange={e => classify(r, e.target.checked)} />safe</label>
      <span className="txt"><b>{p(r).split('/').pop()}</b><small>{r.kind} · {r.category || '–'} · {r.license}</small></span>
      <span className="end">{confirm?.path === p(r)
        ? <>{confirm.used?.length ? <span className="small">used by {confirm.used.length} plan(s)</span> : null}<button className="btn sm" onClick={() => remove(p(r), true)}>{confirm.used?.length ? 'Remove anyway' : 'Confirm'}</button><button className="linkbtn" onClick={() => setConfirm(null)}>cancel</button></>
        : <button className="btn ghost sm" onClick={() => setConfirm({ path: p(r) })}>Remove</button>}</span></li>)}</ul>
    {shown.length === 60 && <p className="small muted">Showing the first 60: narrow the search.</p>}
    <div className="fields" style={{ marginTop: 10 }}>
      <label className="fld"><span>Add as</span><select value={add.kind} onChange={e => setAdd({ ...add, kind: e.target.value })}>{['sfx', 'music', 'vfx', 'luts'].map(k => <option key={k}>{k}</option>)}</select></label>
      <label className="fld"><span>Folder</span><input type="text" value={add.category} onChange={e => setAdd({ ...add, category: e.target.value })} /></label>
      <label className="fld"><span>Licence</span><select value={add.license} onChange={e => setAdd({ ...add, license: e.target.value })}>
        <option value="client">client-safe (free, no attribution)</option><option value="personal">personal use only</option><option value="unknown">not sure</option></select></label>
    </div>
    <input ref={inp} type="file" multiple hidden onChange={e => upload(e.target.files)} accept=".wav,.mp3,.aif,.aiff,.flac,.ogg,.m4a,.mp4,.mov,.webm,.png,.jpg,.jpeg,.cube" />
    <button className="btn sm" style={{ marginTop: 8 }} onClick={() => inp.current?.click()}>Add files</button>
    <p className="small muted" style={{ marginBottom: 0 }}>Removed files go to the Recycle Bin. A file a plan still uses asks first. Your licence choice beats the automatic rules and is kept in <span className="mono">Assets/licenses.json</span>.</p>
  </Card>
}

interface PathRow { label: string; path: string; exists: boolean; abs: string }
// where everything is saved (quick save writes the project's edit.json; Save as makes a new project folder)
function Paths() {
  const toast = useToast()
  const [p, setP] = useState<{ root: string; logs: string; paths: PathRow[] } | null>(null)
  const [to, setTo] = useState<string | null>(null)
  useEffect(() => { fetch('/api/paths').then(r => r.json()).then(setP).catch(() => {}) }, [])
  const move = () => fetch('/api/paths', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ work: to }) })
    .then(async r => { const j = await r.json(); toast(j.error || j.result); if (r.ok) setTo(null) }).catch(e => toast(e.message))
  const copy = (s: string) => navigator.clipboard.writeText(s).then(() => toast('Copied')).catch(() => toast(s))
  if (!p) return null
  return <Card title="Paths" end={<span className="mono small muted">{p.root}</span>}>
    <div className="row" style={{ gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
      <span className="small"><b>Work folder</b> (profiles, footage, renders, finals, assets): <span className="mono">{p.root}</span></span>
      {to === null ? <button className="btn ghost sm" onClick={() => setTo(p.root)}>Change folder</button> : <>
        <input className="mono" aria-label="New work folder" value={to} onChange={e => setTo(e.target.value)} style={{ flex: 1, minWidth: 220 }} />
        <button className="btn sm" onClick={move}>Use folder</button><button className="btn ghost sm" onClick={() => setTo(null)}>Cancel</button></>}
    </div>
    <p className="small muted" style={{ marginTop: 0 }}>Save (Ctrl+S) writes the open project's <span className="mono">&lt;profile&gt;/edits/&lt;video&gt;/edit.json</span>; Save as (Ctrl+Shift+S) makes a new project folder there. Renders and finals land in the folders below.</p>
    <ul className="list compact">{p.paths.map(x => <li key={x.path}><span className="txt"><b>{x.label}</b><small className="mono">{x.abs}</small></span>
      <span className="end">{x.exists ? <button className="btn ghost sm" onClick={() => api.open(x.path).catch(e => toast(e.message))}>Open</button> : <span className="pill">not made yet</span>}
        <button className="btn ghost sm" onClick={() => copy(x.abs)}>Copy</button></span></li>)}
      <li><span className="txt"><b>Crash logs (on C:, survive a D: drop)</b><small className="mono">{p.logs}</small></span><span className="end"><button className="btn ghost sm" onClick={() => copy(p.logs)}>Copy</button></span></li></ul>
  </Card>
}

export default function System() {
  const { ov, refresh } = useOverview()
  const toast = useToast()
  const [auto, setAuto] = useState<boolean | null>(null)
  const [ph, setPh] = useState<Awaited<ReturnType<typeof api.phone>> | null>(null)
  useEffect(() => { window.aexo?.getAutostart().then(setAuto); api.phone().then(setPh).catch(() => {}) }, [])
  const copy = (s: string) => navigator.clipboard.writeText(s).then(() => toast('Copied')).catch(() => toast(s))
  if (!ov) return null
  const c = ov.coordinator
  return <>
    <Head title="Settings," dim="and this PC right now." lede="Where everything is saved, the phone, the app, and what's running. Refreshed every 3 seconds." />
    <div className="grid g2">
      <Card title="AI coordinator">
        <label className="row"><input type="checkbox" checked={c.state !== 'off'} onChange={e => api.settings({ coordinator: e.target.checked }).then(refresh).catch(er => toast(er.message))} />
          Show whether Claude Code is working in this folder</label>
        {c.state !== 'off' && <div className="row" style={{ marginTop: 8 }}><Tally tone={c.state === 'active' ? 'ai' : c.state === 'idle' ? 'ok' : ''} /><b style={{ textTransform: 'capitalize' }}>{c.state}</b>
          <span className="muted small">{c.last ? `last activity ${ago(c.last)}` : 'no session found'}</span></div>}
        <p className="small muted" style={{ marginBottom: 0 }}>Optional. When on, the app reads this PC's Claude Code session files and process list (nothing leaves the PC).</p>
      </Card>
      <Card title="Local models" end={<span className={`pill ${ov.ollama.up ? 'ok' : ''}`}>Ollama {ov.ollama.up ? 'on' : 'off'}</span>}>
        {ov.ollama.models.length ? <ul className="list">{ov.ollama.models.map(m => <li key={m.name}><span className="txt"><b>{m.name}</b><small>{bytes(m.size)}{m.size_vram ? ` · ${bytes(m.size_vram)} on GPU` : ''}</small></span>
          <span className="end"><button className="btn ghost sm" onClick={() => api.unload(m.name).then(() => { toast(`Unloaded ${m.name}`); refresh() })}>Unload</button></span></li>)}</ul>
          : <Empty>No models loaded. They load for a job and unload right after it.</Empty>}
      </Card>
    </div>
    <Card title="Phone" end={<span className={`pill ${ph?.configured && ph.url ? 'ok' : 'warn'}`}>{ph?.configured ? (ph.url ? 'connected' : 'alerts only') : 'not set up'}</span>}>
      {ph?.configured ? <div className="stack">
        <div className="row wrap"><span className="muted small" style={{ width: 110 }}>Alerts topic</span><span className="mono small">{ph.topic}</span>
          <button className="btn ghost sm" onClick={() => copy(ph.topic!)}>Copy</button></div>
        <div className="row wrap"><span className="muted small" style={{ width: 110 }}>Private address</span><span className="mono small">{ph.url || 'needs Tailscale'}</span>
          {ph.url && <button className="btn ghost sm" onClick={() => copy(ph.url!)}>Copy</button>}</div>
        <div className="row wrap"><span className="muted small" style={{ width: 110 }}>Owner</span><span className="small">{ph.user || 'unknown: sign in to Tailscale, then Set up again'}</span></div>
        <div className="row"><button className="btn sm" onClick={() => api.phoneTest().then(r => toast(r.result))}>Send test alert</button>
          <span className="small muted">Alerts never include client names; the buttons open this app over your private address.</span></div>
      </div> : <div className="row wrap"><button className="btn sm" onClick={() => api.phoneSetup().then(r => { toast(r.result); api.phone().then(setPh) }).catch(e => toast(e.message))}>Set up</button>
        <span className="small muted">Sign in to Tailscale on this PC first, then subscribe to the alerts topic in the ntfy app on your phone.</span></div>}
    </Card>
    <div className="grid g2"><Clients /><Assets /></div>
    <Paths />
    {window.aexo && <Card title="App">
      <label className="row"><input type="checkbox" checked={!!auto} onChange={e => window.aexo!.setAutostart(e.target.checked).then(setAuto)} />Start AexoEdits with Windows (in the tray)</label>
    </Card>}
  </>
}
