import { useEffect, useState, type ReactElement } from 'react'
import { ArrowLeft, Clapperboard, History as HistIc, Home as HomeIc, Inbox, Library as LibIc,
  ListOrdered, Maximize2, Moon, Scissors, Settings as SettingsIc, Pin, PinOff, Sun, SunMoon, Users, Volume2, VolumeX, X } from 'lucide-react'
import { NavCtx, ago, gb, jobName, routeOf, store, stored, titleOf, useOverview, useTabs } from './lib'
import { Glyph, STAGE, Tally, Wordmark, type Tone } from './ui'
import Home from './pages/Home'
import Work, { VideoPage } from './pages/Work'
import QueuePage from './pages/Queue'
import Library from './pages/Library'
import System from './pages/System'
import Doc from './pages/Doc'
import Editor from './pages/Editor'

type Theme = 'auto' | 'light' | 'dark'

// one page by its route (used by the open tab and by the side panes on wide screens)
function Page({ route }: { route: string }) {
  const [page, a, b] = route.split('/')
  return page === 'home' ? <Home /> : page === 'work' ? <Work client={a} /> : page === 'video' ? <VideoPage client={a} vid={b} key={route} />
    : page === 'queue' ? <QueuePage /> : page === 'edit' ? <Editor client={a} vid={b} key={route} /> : page === 'library' ? <Library />
    : page === 'system' || page === 'settings' ? <System /> : page === 'doc' ? <Doc path={decodeURIComponent(route.slice(4))} key={route} /> : <Home />
}

// matches a media query and follows it live
function useMedia(q: string) {
  const [m, setM] = useState(() => matchMedia(q).matches)
  useEffect(() => { const l = matchMedia(q); const f = () => setM(l.matches); l.addEventListener('change', f); return () => l.removeEventListener('change', f) }, [q])
  return m
}

export default function App() {
  const { ov, error } = useOverview()
  const t = useTabs()
  const [theme, setTheme] = useState<Theme>(() => stored('aexo.theme', 'auto'))
  const [sound, setSound] = useState<boolean>(() => stored('aexo.chime', true))
  const [side, setSide] = useState<string[]>(() => stored<string[]>('aexo.side', []).filter(r => !/^(chat|knowledge|refs|refchart|motion)/.test(r)))
  const wide = useMedia('(min-width: 2400px)')
  useEffect(() => store('aexo.side', side), [side])
  const pin = (r: string) => setSide(s => s.includes(r) ? s.filter(x => x !== r) : [r, ...s].slice(0, 2))  // two panes at most
  useEffect(() => {
    if (theme === 'auto') delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = theme
    store('aexo.theme', theme)
  }, [theme])
  useEffect(() => store('aexo.chime', sound), [sound])

  const route = t.cur?.route || 'home'
  const [page] = route.split('/')
  const go = (r: string, newTab = false) => t.go(r, newTab)
  const nextTheme: Record<Theme, Theme> = { auto: 'light', light: 'dark', dark: 'auto' }

  const railBtn = (r: string, icon: ReactElement, label: string, dot = false) =>
    <button aria-current={page === r ? 'page' : undefined} aria-label={label} title={label}
      onClick={e => go(r, e.ctrlKey || e.metaKey)} onAuxClick={e => e.button === 1 && go(r, true)}>{icon}{dot && <span className="dot" />}</button>
  const item = (r: string, icon: ReactElement, label: string, n?: number | string, newTab = false) =>
    <button className="item" aria-current={route === r ? 'page' : undefined} onClick={e => go(r, newTab || e.ctrlKey)} title={label}>
      {icon}<span className="t">{label}</span>{n !== undefined && n !== '' && <span className="n">{n}</span>}</button>

  const waiting = ov?.queue.items.filter(i => i.status === 'queued').length || 0
  const review = ov?.videos.filter(v => v.stage === 'review').length || 0
  const recent = [...(ov?.videos || [])].sort((x, y) => y.updated - x.updated).slice(0, 4)
  const coord = ov?.coordinator.state || 'offline'
  const coordTone: Tone = coord === 'active' ? 'ai' : coord === 'idle' ? 'ok' : ''

  return <NavCtx.Provider value={go}>
    <div className="shell">
      <div className="railbox">
        <nav className="rail" aria-label="Main">
          <Glyph className="glyph" />
          {railBtn('home', <HomeIc />, 'Home', !!ov?.attention.length)}
          {railBtn('work', <Clapperboard />, 'Work')}
          {railBtn('queue', <ListOrdered />, 'Queue', !!ov?.queue.items.some(i => i.status === 'running'))}
          {railBtn('edit', <Scissors />, 'Editor')}
          {railBtn('library', <LibIc />, 'Library')}
          <span className="sep" />
          {railBtn('settings', <SettingsIc />, 'Settings')}
          <div className="bottom">
            <button aria-label={`Theme: ${theme}`} title={`Theme: ${theme} (click to change)`} onClick={() => setTheme(nextTheme[theme])}>
              {theme === 'auto' ? <SunMoon /> : theme === 'light' ? <Sun /> : <Moon />}</button>
            <button aria-pressed={sound} aria-label={sound ? 'Chime on' : 'Chime off'} title={sound ? 'Chime on' : 'Chime off'} onClick={() => setSound(!sound)}>
              {sound ? <Volume2 /> : <VolumeX />}</button>
          </div>
        </nav>
        <span className="rail-tag">aexolabs · 2026</span>
      </div>

      <aside className="panel" aria-label="Context">
        <div className="panel-in">
          <div className="panel-hd"><Wordmark className="wordmark" /><small>edits</small></div>
          <div className="panel-body">
            <div className="sec">Profiles</div>
            {ov?.clients.map(c => <button key={c.client} className="item" aria-current={route === `work/${c.client}` ? 'page' : undefined} onClick={e => go(`work/${c.client}`, e.ctrlKey)}>
              <Users /><span className="t">{c.label}</span><span className="n">{c.approved}/{c.videos}</span></button>)}

            <div className="sec">Status</div>
            {item('home', <Inbox />, 'Needs you', ov?.attention.length ?? '')}
            {item('work', <Clapperboard />, 'To review', review)}
            {item('queue', <ListOrdered />, 'In queue', waiting)}

            <div className="sec">History</div>
            {recent.map(v => <button key={v.client + v.vid} className="item" aria-current={route === routeOf(v) ? 'page' : undefined}
              onClick={() => go(routeOf(v), true)} title={v.next}>
              <HistIc /><span className="t">{v.title}</span><Tally tone={STAGE[v.stage].tone} label={STAGE[v.stage].label} /></button>)}

          </div>
          {coord !== 'off' && <div className="panel-ft" title={ov ? `Last activity ${ago(ov.coordinator.last)}` : ''}>
            <Tally tone={coordTone} label={`Claude ${coord}`} /><span>Claude <b>{coord}</b></span>
            <span className="muted" style={{ marginLeft: 'auto' }}>{ov && coord !== 'offline' ? ago(ov.coordinator.last) : ''}</span>
          </div>}
        </div>
      </aside>

      <div className="main">
        <div className="tabs" role="tablist" aria-label="Open pages">
          {t.tabs.map(tab => <div key={tab.id} role="tab" tabIndex={0} aria-selected={tab.id === t.active} className="tab" draggable
            onClick={() => t.setActive(tab.id)} onAuxClick={e => e.button === 1 && t.close(tab.id)}
            onKeyDown={e => e.key === 'Enter' && t.setActive(tab.id)}
            onDragStart={e => e.dataTransfer.setData('text/tab', tab.id)}
            onDragOver={e => e.preventDefault()}
            onDrop={e => { e.preventDefault(); t.move(e.dataTransfer.getData('text/tab'), tab.id) }}
            onDragEnd={e => {  // dropped outside the window: open it in its own window
              const out = e.screenX < window.screenX || e.screenX > window.screenX + window.outerWidth || e.screenY < window.screenY || e.screenY > window.screenY + window.outerHeight
              if (out) { window.aexo ? window.aexo.popOut(tab.route) : window.open(`/#${tab.route}`, '_blank'); if (t.tabs.length > 1) t.close(tab.id) }
            }}>
            <span className="t">{tab.title}</span>
            {wide && <button className="pin" aria-label={side.includes(tab.route) ? `Unpin ${tab.title}` : `Pin ${tab.title} to the side`} title={side.includes(tab.route) ? 'Unpin from the side' : 'Pin to the side'}
              onClick={e => { e.stopPropagation(); pin(tab.route) }}>{side.includes(tab.route) ? <PinOff /> : <Pin />}</button>}
            <button className="x" aria-label={`Close ${tab.title}`} onClick={e => { e.stopPropagation(); t.close(tab.id) }}><X /></button>
          </div>)}
        </div>
        <div className="work">
          <main className="view" tabIndex={-1}>
            <div className="view-in">
              {!['home', 'work', 'queue', 'edit', 'library', 'settings'].includes(route) && <button className="btn ghost sm phone-back" onClick={() => history.length > 1 ? history.back() : go(page)}>
                <ArrowLeft aria-hidden="true" />Back</button>}
              {error && !ov && <div className="card"><div className="bd"><h2>The engine stopped</h2><p className="muted">The part of AexoEdits that does the work isn't answering. Your files are safe.</p>
                {window.aexo?.restartEngine ? <button className="btn sm" onClick={() => window.aexo!.restartEngine!()}>Restart engine</button>
                  : <p className="small muted">Open the AexoEdits app on your PC; it starts the engine by itself.</p>}</div></div>}
              {ov && <Page route={route} />}
            </div>
          </main>
          {wide && ov && side.some(r => r !== route) && <aside className="side" aria-label="Pinned pages">
            {side.filter(r => r !== route).map(r => <section key={r} className="pane" aria-label={titleOf(r)}>
              <div className="pane-hd"><b>{titleOf(r)}</b><span>pinned</span>
                <button className="x" aria-label={`Open ${titleOf(r)} as the main tab`} title="Open as the main tab" onClick={() => go(r)}><Maximize2 /></button>
                <button className="x" aria-label={`Unpin ${titleOf(r)}`} title="Unpin" onClick={() => pin(r)}><X /></button></div>
              <div className="pane-body"><div className="view-in"><Page route={r} /></div></div>
            </section>)}
          </aside>}
        </div>
        <Dock go={go} />
        <nav className="mnav" aria-label="Main" hidden={page === 'video' || undefined}>
          {([['home', <HomeIc />, 'Home', !!ov?.attention.length], ['work', <Clapperboard />, 'Work', review > 0], ['edit', <Scissors />, 'Edit', false], ['queue', <ListOrdered />, 'Queue', !!ov?.queue.items.some(i => i.status === 'running')],
            ['library', <LibIc />, 'Library', false], ['settings', <SettingsIc />, 'Settings', false]] as [string, ReactElement, string, boolean][]).map(([r, icon, label, dot]) =>
            <button key={r} aria-current={page === r ? 'page' : undefined} onClick={() => go(r)}>{icon}<span>{label}</span>{dot && <span className="dot" />}</button>)}
        </nav>
      </div>
    </div>
  </NavCtx.Provider>
}

// The floating status dock (node-editor style): what runs now, queue, GPU, VRAM, Claude. Mono readouts.
function Dock({ go }: { go: (r: string) => void }) {
  const { ov } = useOverview()
  if (!ov) return null
  const run = ov.queue.items.find(i => i.status === 'running')
  const job = ov.jobs[0]
  const waiting = ov.queue.items.filter(i => i.status === 'queued').length
  const g = ov.gpu
  const vram = g?.mem_total ? (100 * (g.mem_used || 0)) / g.mem_total : 0
  const pct = job ? Math.round(100 * job.done / Math.max(1, job.total)) : 0
  const c = ov.coordinator.state
  if (!run && !job && !waiting && !ov.queue.waiting) return null  // idle: nothing to show, nothing covering the page (UI audit 53)
  return <div className="dock" role="status" aria-label="Status">
    <button className="seg-i now" onClick={() => go('queue')}>
      <Tally tone={run || job ? 'live' : ov.queue.waiting ? 'warn' : ''} />
      <b>{run ? jobName(run) : job ? `${job.kind} · ${job.vid}` : ov.queue.waiting || 'Idle'}</b>
      {job && <span className="mini"><i style={{ width: `${pct}%` }} /></span>}
    </button>
    <span className="bar" />
    <button className="seg-i hide-sm" onClick={() => go('queue')}>Q {String(waiting).padStart(2, '0')}</button>
    <button className="seg-i hide-sm" onClick={() => go('settings')}>GPU {String(g?.util ?? 0).padStart(2, '0')}%</button>
    <button className="seg-i" onClick={() => go('settings')}>VRAM {gb(g?.mem_used)}/{gb(g?.mem_total)}<span className="mini"><i style={{ width: `${vram}%` }} /></span></button>
    {c !== 'off' && <><span className="bar" />
    <span className="seg-i" title={`Claude ${c}`}><Tally tone={c === 'active' ? 'ai' : c === 'idle' ? 'ok' : ''} />{c}</span></>}
  </div>
}
