import { useState, type ReactElement } from 'react'
import { ArrowDown, ArrowUp, Moon, Pause, Play, RotateCcw, Square, Trash2, Zap } from 'lucide-react'
import { api, type QueueItem } from '../api'
import { ago, dur, gb, hhmm, jobName, useOverview, useToast } from '../lib'
import { Card, Empty, Head, Tally, Tiles } from '../ui'

const inAnHour = () => { const d = new Date(Date.now() + 3600e3); return `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}` }

export default function QueuePage() {
  const { ov, refresh } = useOverview()
  const toast = useToast()
  const [all, setAll] = useState(false)
  if (!ov) return null
  const q = ov.queue
  const run = q.items.find(i => i.status === 'running')
  const wait = q.items.filter(i => i.status === 'queued')
  const finished = q.items.filter(i => i.status === 'done' || i.status === 'failed').sort((a, b) => (b.ended || 0) - (a.ended || 0))
  const done = all ? finished.slice(0, 40) : finished.slice(0, 6)
  const act = (a: string, id = '', v: string | boolean = '') => api.queue(a, id, v).then(r => { toast(r.result); refresh() }).catch(e => toast(e.message))
  const eta = (i: QueueItem) => i.eta == null ? '' : i.status === 'running' ? `about ${dur(i.eta_left || 0)} left` : `~${dur(i.eta)}`
  const job = ov.jobs[0]
  const day = finished.filter(i => (i.ended || 0) > Date.now() / 1000 - 86400)
  const vram = ov.gpu?.mem_total ? 100 * (ov.gpu.mem_used || 0) / ov.gpu.mem_total : 0
  const ib = (title: string, on: () => void, icon: ReactElement) => <button className="btn ghost sm icon" title={title} aria-label={title} onClick={on}>{icon}</button>

  return <>
    <Head title="Queue," dim={run || job ? 'one job running.' : wait.length ? `${wait.length} waiting.` : 'all quiet.'}
      lede="One GPU job at a time. GPU jobs wait while Premiere or After Effects is open.">
      <div className="row wrap">
        {q.paused ? <button className="btn ember" onClick={() => act('resume')}><Play />Resume</button> : <button className="btn ghost" onClick={() => act('pause')}><Pause />Pause</button>}
        <button className="btn ghost" aria-pressed={q.ignore_adobe} onClick={() => act('adobe', '', !q.ignore_adobe)} title="GPU jobs normally wait while Premiere or After Effects is open">{q.ignore_adobe ? 'Wait for Adobe' : 'Run anyway'}</button>
      </div>
    </Head>
    <Tiles items={[
      { label: 'Waiting', value: wait.length, kind: 'volt', chip: q.clears_in ? `clears in ~${dur(q.clears_in)}` : q.paused ? 'paused' : 'nothing to clear', tone: q.paused ? 'warn' : '' },
      { label: 'Failed today', value: day.filter(i => i.status === 'failed').length, chip: day.some(i => i.status === 'failed') ? 'retry from the list' : 'none', tone: day.some(i => i.status === 'failed') ? 'live' : '' },
      { label: 'GPU', value: ov.gpu?.util ?? '–', unit: '%', meter: vram, chip: ov.gpu ? `VRAM ${gb(ov.gpu.mem_used)} / ${gb(ov.gpu.mem_total)} GB${ov.gpu.temp ? ` · ${ov.gpu.temp} °C` : ''}` : 'no NVIDIA GPU (x264 on the CPU)', tone: vram > 80 ? 'warn' : '' },
      { label: 'CPU', value: Math.round(ov.cpu), unit: '%', kind: 'deep', meter: ov.cpu, chip: `RAM ${(ov.ram_used / 1e9).toFixed(1)} / ${(ov.ram_total / 1e9).toFixed(0)} GB` },
    ]} />
    {(q.waiting || ov.gpu_others.length > 0 || ov.adobe) && <div className="chips">
      {q.waiting && <span className="pill warn">{q.waiting}</span>}
      {ov.adobe && <span className="pill warn">{ov.adobe} is open</span>}
      {ov.gpu_others.map(x => <span key={x} className="pill warn">GPU clash risk: {x}</span>)}
    </div>}

    <div className="grid g2">
      <Card className="deep" title="Now & next" end={<span className="pill">{wait.length} waiting</span>}>
        <div className="stack">
          {job || run ? <div className="stack" style={{ gap: 6 }}>
            <div className="row"><Tally tone={job?.paused ? 'warn' : 'live'} label="running" />
              <b style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{run ? jobName(run) : `${job!.kind} · ${job!.vid}`}</b>
              <span className="tc muted">{run ? eta(run) : ''}</span>
              {job && (job.paused ? ib('Resume', () => api.job(job.pid, 'resume').then(refresh), <Play />) : ib('Pause', () => api.job(job.pid, 'pause').then(refresh), <Pause />))}
              {job && ib('Stop safely after this step', () => api.job(job.pid, 'stop').then(r => toast(r.result)), <Square />)}
            </div>
            {job && <><div className="meter"><i style={{ width: `${Math.round(100 * job.done / Math.max(1, job.total))}%` }} /></div><span className="small muted">{job.step}</span></>}
          </div> : <div className="row"><Tally tone="" /><span className="muted">Nothing running.</span></div>}
          {wait.length > 0 && <ul className="list compact">{wait.map((i, k) => <li key={i.id}>
            <span className="tc muted">#{k + 1}</span>
            <span className="txt"><b>{jobName(i)}</b><small>{i.not_before ? `starts ${hhmm(i.not_before)}` : `added ${ago(i.added)}`}{eta(i) ? ` · ${eta(i)}` : ''}</small></span>
            <span className="end">
              {ib('Move up', () => act('up', i.id), <ArrowUp />)}{ib('Move down', () => act('down', i.id), <ArrowDown />)}
              {i.not_before ? ib('Start as soon as possible', () => act('at', i.id, ''), <Zap />)
                : <>{ib('Overnight (2:00)', () => act('at', i.id, '02:00'), <Moon />)}<button className="btn ghost sm" title="Start in an hour" onClick={() => act('at', i.id, inAnHour())}>+1h</button></>}
              {ib('Remove from the queue', () => act('remove', i.id), <Trash2 />)}
            </span></li>)}</ul>}
        </div>
      </Card>
      <Card title="Recently finished" end={finished.length > 6 && <button className="linkbtn" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all (${finished.length})`}</button>}>
        {done.length ? <ul className="list compact">{done.map(i => <li key={i.id} title={i.result}>
          <Tally tone={i.status === 'done' ? 'ok' : 'live'} label={i.status} />
          <span className="txt"><b>{jobName(i)}</b><small>{ago(i.ended)} · {i.result}</small></span>
          <span className="end">{ib('Run again', () => act('retry', i.id), <RotateCcw />)}</span></li>)}</ul>
          : <Empty>Nothing finished yet.</Empty>}
      </Card>
    </div>
  </>
}
