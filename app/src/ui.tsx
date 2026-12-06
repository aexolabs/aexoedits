import { useState, type ReactNode } from 'react'
import { ArrowUpRight, Ban, FolderOpen, Trash2 } from 'lucide-react'
import { api, type Stage } from './api'
import { useToast } from './lib'
import glyphUrl from './brand/aexoedits-icon.svg'

// The AexoEdits wordmark (brand kit v3): "AexoEdits" in Red Hat Display 680, outlined so no font is needed.
export function Wordmark({ className = '' }: { className?: string }) {
  return <svg className={className} viewBox="0 0 642 97" role="img" aria-label="AexoEdits" fill="currentColor">
    <path d="M-0.1 95.2 39.1 0H58.2L97.1 95.2H79.4L68.9 68.4H27.5L16.9 95.2ZM32.7 55.1H63.7L48.3 15.8Z M137.2 96.5Q126.8 96.5 118.4 91.7Q110 86.9 105.1 78.7Q100.2 70.5 100.2 60.3Q100.2 50.2 104.9 42Q109.6 33.8 117.7 29Q125.7 24.2 135.6 24.2Q145.4 24.2 153.1 29.1Q160.8 34 165.2 42.3Q169.7 50.7 169.7 61.2V65.4H115.9Q117 70.6 120 74.7Q123.1 78.7 127.7 81Q132.4 83.4 137.9 83.4Q142.8 83.4 147.2 81.8Q151.7 80.3 154.7 77.5L164.7 87Q158.5 91.9 151.9 94.2Q145.3 96.5 137.2 96.5ZM115.9 54H154.4Q153.5 49.1 150.7 45.3Q147.9 41.5 144 39.3Q140 37.2 135.3 37.2Q130.4 37.2 126.4 39.3Q122.3 41.4 119.6 45.2Q116.9 48.9 115.9 54Z M173 95.2 200 59.5 173.9 25.3H192.1L209 48.1L225.9 25.3H243.4L217.6 59.3L245.1 95.2H226.9L208.7 70.7L190.4 95.2Z M285.1 96.6Q274.9 96.6 266.5 91.8Q258.1 87 253.3 78.8Q248.4 70.5 248.4 60.4Q248.4 50.2 253.3 41.9Q258.1 33.7 266.5 28.9Q274.9 24.1 285.1 24.1Q295.5 24.1 303.8 28.9Q312.1 33.7 317 41.9Q321.9 50.2 321.9 60.4Q321.9 70.5 317 78.8Q312.1 87 303.8 91.8Q295.5 96.6 285.1 96.6ZM285.1 83.1Q291.2 83.1 296.1 80Q300.9 77 303.8 71.8Q306.7 66.7 306.7 60.4Q306.7 53.9 303.8 48.8Q301 43.7 296.1 40.6Q291.2 37.6 285.1 37.6Q279.1 37.6 274.2 40.6Q269.3 43.7 266.4 48.8Q263.6 53.9 263.6 60.4Q263.6 66.7 266.4 71.8Q269.3 77 274.2 80Q279.1 83.1 285.1 83.1Z M334.3 95.2V0H405.6V14.2H350.7V40.2H386.8V54.1H350.7V81H406.2V95.2Z M450 96.3Q440.2 96.3 432.1 91.5Q424.1 86.6 419.4 78.5Q414.6 70.3 414.6 60.2Q414.6 50.1 419.4 42Q424.1 33.9 432.3 29.1Q440.4 24.3 450.4 24.3Q456 24.3 461.1 26Q466.3 27.6 470.7 30.7V0L486.1 -2.8V95.2H470.9V88.9Q462.1 96.3 450 96.3ZM452.3 82.9Q457.9 82.9 462.6 80.9Q467.4 78.9 470.7 75.1V45.3Q467.4 41.7 462.6 39.6Q457.8 37.6 452.3 37.6Q446 37.6 440.9 40.5Q435.8 43.5 432.8 48.6Q429.9 53.7 429.9 60.2Q429.9 66.6 432.8 71.7Q435.8 76.9 440.9 79.9Q446 82.9 452.3 82.9Z M500.3 95.2V25.3H515.8V95.2ZM508 15.2Q504.3 15.2 501.5 12.5Q498.8 9.7 498.8 6Q498.8 2.1 501.5 -0.6Q504.3 -3.2 508 -3.2Q511.9 -3.2 514.6 -0.6Q517.2 2.1 517.2 6Q517.2 9.7 514.6 12.5Q511.9 15.2 508 15.2Z M561.1 96.4Q550.4 96.4 544.8 91.5Q539.2 86.6 539.2 77.1V38.4H524.6V25.3H539.2V7.5L554.6 3.9V25.3H575V38.4H554.6V73.7Q554.6 78.8 556.9 81Q559.2 83.2 564.6 83.2Q567.4 83.2 569.7 82.8Q571.9 82.4 574.6 81.6V94.5Q571.8 95.4 568 95.9Q564.1 96.4 561.1 96.4Z M608.2 96.6Q599 96.6 591 94Q583 91.4 577.1 86.5L585.2 76.3Q590.9 80.5 596.5 82.6Q602.2 84.8 607.9 84.8Q614.9 84.8 619.1 82.2Q623.4 79.6 623.4 75.5Q623.4 72.1 620.9 70.1Q618.5 68.2 613.2 67.4L600.2 65.5Q589.8 64 584.5 58.9Q579.2 53.9 579.2 45.6Q579.2 39.1 582.7 34.3Q586.2 29.5 592.5 26.8Q598.8 24.1 607.3 24.1Q614.9 24.1 622 26.3Q629.1 28.5 635.5 33L627.9 43.1Q622.1 39.4 616.8 37.7Q611.4 36 606 36Q600.2 36 596.6 38.3Q593.1 40.7 593.1 44.5Q593.1 48 595.6 49.9Q598.1 51.8 603.8 52.6L616.8 54.5Q627.2 55.9 632.6 60.9Q638 66 638 74.2Q638 80.6 634.1 85.7Q630.1 90.7 623.5 93.7Q616.8 96.6 608.2 96.6Z" />
  </svg>
}

// The AexoEdits app icon: the folded-band A with a brass camera (brand kit v3; app/scripts/icons.cjs renders the same file).
export function Glyph({ className = '' }: { className?: string }) {
  return <img className={className} src={glyphUrl} alt="AexoEdits" draggable={false} />
}

export type Tone = 'live' | 'warn' | 'ok' | 'ai' | 'bad' | ''
export const Tally = ({ tone, label }: { tone: Tone; label?: string }) =>
  <span className={`tally ${tone}`} role="img" aria-label={label || tone || 'idle'} />

// one colour per stage, always with its word (grey = waiting on the app, blue = the app is working, amber = your turn,
// red = changes asked, green = done)
export const STAGE: Record<Stage, { label: string; tone: Tone }> = {
  new: { label: 'New footage', tone: '' }, prepped: { label: 'Prepped', tone: 'ai' }, planned: { label: 'Planned', tone: '' },
  replanned: { label: 'Replanned', tone: '' }, review: { label: 'Ready to review', tone: 'warn' },
  notes: { label: 'Needs changes', tone: 'bad' }, finishing: { label: 'Cut approved', tone: 'ai' }, approved: { label: 'Final', tone: 'ok' }, dropped: { label: 'Dropped', tone: '' },
}

export function Card({ title, end, children, className = '', pad = true }: { title?: ReactNode; end?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return <section className={`card ${className}`}>
    {title !== undefined && <div className="hd"><span className="slate" aria-hidden="true" /><h2>{title}</h2>{end && <div className="end">{end}</div>}</div>}
    <div className={pad ? 'bd' : ''}>{children}</div>
  </section>
}

export function OpenFolder({ path, label = 'Open folder' }: { path: string; label?: string }) {
  const toast = useToast()
  return <button className="btn ghost sm" onClick={e => { e.stopPropagation(); api.open(path).then(() => toast('Opened in Explorer')).catch(er => toast(er.message)) }}>
    <FolderOpen aria-hidden="true" />{label}</button>
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>

// Page header (design v3): sentence-style title, the second half dimmer, actions on the right.
export function Head({ title, dim, lede, children }: { title: ReactNode; dim?: ReactNode; lede?: ReactNode; children?: ReactNode }) {
  return <header className="phead">
    <div className="phead-t"><h1>{title}{dim && <> <span>{dim}</span></>}</h1>{lede && <p className="lede">{lede}</p>}</div>
    {children && <div className="phead-a">{children}</div>}
  </header>
}

// Stat tiles (from the card references): big number, smaller unit, optional hatched meter, chip and round arrow.
// kind: 'volt' = the one signature card on a screen, 'deep' = dark slate.
export interface TileT { label: string; value: ReactNode; unit?: ReactNode; chip?: ReactNode; tone?: Tone; kind?: 'volt' | 'deep' | ''; meter?: number; go?: () => void }
export function Tiles({ items }: { items: TileT[] }) {
  return <div className={`grid tiles g${Math.min(4, items.length)}`}>{items.map(t => <div key={t.label} className={`card statc ${t.kind || ''}`}>
    <span className="lbl">{t.label}</span>
    {t.go && <button className="go" aria-label={`Open ${t.label}`} onClick={t.go}><ArrowUpRight /></button>}
    <span className="num">{t.value}{t.unit !== undefined && <small>{t.unit}</small>}</span>
    {t.meter != null && <div className="meter" aria-hidden="true"><i style={{ width: `${Math.max(0, Math.min(100, t.meter))}%` }} /></div>}
    {t.chip && <span className="chip">{t.tone !== undefined && <Tally tone={t.tone} />}{t.chip}</span>}
  </div>)}</div>
}

// Drop an edit (user rule: dropped = not used or worked on any more). Two-step so a stray tap can't drop anything.
// It saves a note starting with "dropped"; a later note reopens the edit.
export function DropButton({ onDrop }: { onDrop: () => void }) {
  const [ask, setAsk] = useState(false)
  return ask ? <span className="row"><button className="btn sm" onClick={e => { e.stopPropagation(); setAsk(false); onDrop() }}>Yes, drop it</button>
    <button className="btn ghost sm" onClick={e => { e.stopPropagation(); setAsk(false) }}>Cancel</button></span>
    : <button className="btn ghost sm" onClick={e => { e.stopPropagation(); setAsk(true) }} title="Drop this edit: no more work on it"><Ban aria-hidden="true" />Drop</button>
}

// Shown on a dropped edit: its renders can be cleared (Recycle Bin; plans and notes stay).
export function DroppedBanner({ onClear }: { onClear: () => void }) {
  const [ask, setAsk] = useState(false)
  return <div className="lock dropped" style={{ flexWrap: 'wrap' }}><Ban size={16} aria-hidden="true" />
    <span className="small" style={{ flex: 1, minWidth: 220 }}><b>Dropped.</b> Not used or worked on any more. Leave a note to reopen it.</span>
    {ask ? <span className="row"><button className="btn sm" onClick={() => { setAsk(false); onClear() }}>Yes, move renders to the Recycle Bin</button>
      <button className="btn ghost sm" onClick={() => setAsk(false)}>Cancel</button></span>
      : <button className="btn sm" onClick={() => setAsk(true)}><Trash2 aria-hidden="true" />Clear renders</button>}
  </div>
}
