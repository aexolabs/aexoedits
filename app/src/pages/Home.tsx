import { useEffect, useState } from 'react'
import { ArrowRight, ArrowUpRight, Bell, ListOrdered, RotateCcw } from 'lucide-react'
import { api } from '../api'
import { ago, routeOf, useNav, useOverview, useToast } from '../lib'
import { DropZone } from '../drop'
import { Card, DropButton, Empty, OpenFolder, Tally, Tiles, type Tone } from '../ui'

// the first open (UI audit 47): what this PC has, then where to drop videos. Also reused in Settings.
export function SetupCheck() {
  const [h, setH] = useState<Awaited<ReturnType<typeof api.health>> | null>(null)
  useEffect(() => { api.health().then(setH).catch(() => {}) }, [])
  if (!h) return <Empty>Checking this PC…</Empty>
  return <ul className="list">{h.rows.map(r => <li key={r.key}><Tally tone={r.level === 'ok' ? 'ok' : r.level === 'warn' ? 'warn' : 'bad'} label={r.level} />
    <span className="txt"><b>{r.label}</b><small>{r.text}{r.fix ? ` · ${r.fix}` : ''}</small></span></li>)}</ul>
}

function FirstRun() {
  const { ov } = useOverview()
  const go = useNav()
  const profiles = ov?.clients.length ? ov.clients : []
  return <>
    <header className="hero"><h1>Welcome. <span>Three steps and you're editing.</span></h1>
      <p className="lede">Drop footage, and AexoEdits plans a short, cuts it and asks you to review it. Everything runs on this PC.</p></header>
    <div className="grid g3">
      <Card title="1 · Profile"><p className="small" style={{ marginTop: 0 }}>{profiles.length ? `Ready: ${profiles.map(c => c.label).join(', ')}. A profile keeps one style (captions, music, titles).` : 'Making your first profile…'}</p>
        <button className="btn ghost sm" onClick={() => go('settings')}>Add profile</button></Card>
      <Card title="2 · This PC"><SetupCheck /></Card>
      <Card title="3 · Videos"><p className="small" style={{ marginTop: 0 }}>Drop a folder of clips (one short), one long video (up to 7 shorts), or one short video (opens in the editor).</p>
        <DropZone /></Card>
    </div>
  </>
}

export default function Home() {
  const { ov, refresh } = useOverview()
  const go = useNav()
  const toast = useToast()
  if (!ov) return null
  if (!ov.videos.length && !ov.queue.items.length) return <FirstRun />
  const vids = ov.videos.filter(v => v.stage !== 'dropped')  // dropped edits are done with: out of the counts
  const final = vids.filter(v => v.stage === 'approved').length
  const review = vids.filter(v => v.stage === 'review').length
  const running = ov.queue.items.find(i => i.status === 'running') || ov.jobs[0]
  const waiting = ov.queue.items.filter(i => i.status === 'queued').length
  const hour = new Date().getHours()
  const hello = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const summary = [
    `${final} of ${vids.length} videos are final`,
    review ? `${review} ready for your review` : '',
    running ? 'a job is running' : waiting ? `${waiting} waiting in the queue` : 'the queue is idle',
  ].filter(Boolean).join(', ') + '.'
  const toneOf: Record<string, Tone> = { failed: 'live', waiting: 'warn', gpu: 'warn', review: 'warn' }

  return <>
    <header className="hero">
      <div className="notch">
        <button className="rb" aria-label={`Needs you: ${ov.attention.length}`} title="Needs you" onClick={() => document.getElementById('needs')?.scrollIntoView({ behavior: 'smooth' })}>
          <Bell />{ov.attention.length > 0 && <span className="n">{ov.attention.length}</span>}</button>
        <button className="rb" aria-label="Open the queue" title="Queue" onClick={() => go('queue')}><ListOrdered /></button>
      </div>
      <h1>{hello}, <span>here's what's going on in your edits.</span></h1>
      <div aria-label="Versions per video" role="img" title="One bar per video: height = versions it took">
        <div className="strip">{[...vids].sort((x, y) => x.vid.localeCompare(y.vid)).map(v =>
          <i key={v.client + v.vid} className={v.stage === 'approved' ? '' : v.stage === 'review' ? 'rev' : 'wip'}
            style={{ height: `${Math.min(100, 20 + 16 * v.renders)}%` }} title={`${v.title}: ${v.renders} version${v.renders === 1 ? '' : 's'}`} />)}</div>
        <div className="strip-l"><span>versions per video</span><span>{final} final</span></div>
      </div>
      <p className="lede">{summary} {ov.attention.length ? `${ov.attention.length} thing${ov.attention.length > 1 ? 's' : ''} need${ov.attention.length > 1 ? '' : 's'} you.` : 'Nothing needs you right now.'}</p>
    </header>

    <DropZone />
    <Tiles items={[
      { label: 'Final videos', value: final, unit: `/${vids.length}`, kind: final ? 'volt' : '', meter: 100 * final / Math.max(1, vids.length),
        chip: !vids.length ? 'no videos yet' : final === vids.length ? 'all final' : `${vids.length - final} to go`, tone: vids.length && final === vids.length ? 'ok' : vids.length ? 'warn' : '', go: () => go('work') },
      { label: 'To review', value: review, chip: review ? 'waiting for you' : 'nothing waiting', tone: review ? 'warn' : '', go: () => go('work') },
      { label: 'In queue', value: waiting, kind: 'deep', chip: running ? 'a job is running' : 'queue idle', tone: running ? 'live' : '', go: () => go('queue') },
      { label: 'Profiles', value: ov.clients.length, chip: 'one style each', go: () => go('settings') },
    ]} />

    <div className="grid g2">
      <Card title={<span id="needs">Needs you</span>} end={<span className={`pill ${ov.attention.length ? 'warn' : 'ok'}`}>{ov.attention.length || 'all clear'}</span>}>
        {ov.attention.length ? <ul className="list">{ov.attention.map((x, k) => <li key={k}>
          <Tally tone={toneOf[x.kind]} label={x.kind} />
          <span className="txt"><b>{x.text}</b>{x.detail && <small>{x.detail}</small>}</span>
          <span className="end">
            {x.kind === 'failed' && x.id && <button className="btn ghost sm" onClick={() => api.queue('retry', x.id).then(r => { toast(r.result); refresh() }).catch(e => toast(e.message))}><RotateCcw />Retry</button>}
            {x.kind === 'review' && x.vid && <DropButton onDrop={() => api.note(x.client!, x.vid!, 0, 'dropped').then(() => { toast('Dropped'); refresh() }).catch(e => toast(e.message))} />}
            {(x.vid || x.route) && <button className="btn sm" onClick={() => go(x.route || `video/${x.client}/${x.vid}`, true)}>Review<ArrowRight /></button>}
          </span></li>)}</ul> : <Empty>No failed jobs, nothing waiting on a decision, no GPU clashes.</Empty>}
      </Card>
      <Card title="What's next">
        {ov.next.length ? <ul className="list">{ov.next.map((x, k) => <li key={k} className={x.vid ? 'click' : ''} onClick={() => x.vid && go(routeOf(x), true)}>
          <Tally tone={x.kind === 'claude' ? 'ai' : x.kind === 'you' ? 'warn' : ''} label={x.kind} />
          <span className="txt"><b>{x.title || 'Automatic'}</b><small>{x.text}</small></span>
          <span className="pill">{x.kind === 'claude' ? 'Notes' : x.kind === 'you' ? 'You' : 'Automatic'}</span>{x.vid && <span className="arrow" aria-hidden="true"><ArrowUpRight /></span>}</li>)}</ul>
          : <Empty>Nothing planned. Drop a video or footage to start.</Empty>}
      </Card>
    </div>

    <div className="grid g2">
      <Card title="Profiles">
        <ul className="list">{ov.clients.map(c => <li key={c.client} className="click" onClick={() => go(`work/${c.client}`)}>
          <Tally tone={c.review ? 'warn' : c.working ? 'ai' : 'ok'} />
          <span className="txt"><b>{c.label}</b><small>{c.approved} final · {c.review} to review · {c.working} in progress</small></span>
          <span className="tc muted">{c.approved}/{c.videos}</span><span className="arrow" aria-hidden="true"><ArrowUpRight /></span></li>)}</ul>
      </Card>
      <Card title="Recently done">
        {ov.done.length ? <ul className="list">{ov.done.slice(0, 6).map(d => <li key={d.vid}>
          <Tally tone="ok" /><span className="txt"><b>{d.what}</b><small>{d.file?.split('/').pop()} · {ago(d.t)}</small></span>
          <span className="end">{d.file && <OpenFolder path={d.file} label="Show" />}</span></li>)}</ul> : <Empty>Nothing finished yet.</Empty>}
      </Card>
    </div>
  </>
}
