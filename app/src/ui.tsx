import { useState, type ReactNode } from 'react'
import { ArrowUpRight, Ban, FolderOpen, Trash2 } from 'lucide-react'
import { api, type Stage } from './api'
import { useToast } from './lib'

// The aexo wordmark (after the user's "fuse" and "astro" refs): lowercase geometric letters drawn as one weight of
// rounded stroke; the x's falling leg flows straight into the o, so the word reads as one fused line.
// The Aexo Labs wordmark (brand kit v1): AEXO in Cormorant Garamond 600, outlined so no font is needed.
export function Wordmark({ className = '' }: { className?: string }) {
  return <svg className={className} viewBox="-2 0 284 70" role="img" aria-label="Aexo" fill="currentColor">
    <path d="M17.900000000000002 41.5 19.200000000000003 39.0H47.2L47.900000000000006 41.5ZM71.10000000000001 64.8Q71.5 64.8 71.5 65.4Q71.5 66.0 71.10000000000001 66.0Q68.10000000000001 66.0 64.95 65.8Q61.800000000000004 65.6 58.900000000000006 65.6Q55.6 65.6 53.150000000000006 65.8Q50.7 66.0 47.7 66.0Q47.300000000000004 66.0 47.300000000000004 65.4Q47.300000000000004 64.8 47.7 64.8Q52.2 64.8 53.1 63.2Q54.0 61.6 51.6 56.9L30.700000000000003 14.399999999999999L34.800000000000004 7.699999999999996L15.0 52.3Q12.4 58.4 14.850000000000001 61.599999999999994Q17.3 64.8 23.200000000000003 64.8Q23.700000000000003 64.8 23.700000000000003 65.4Q23.700000000000003 66.0 23.200000000000003 66.0Q20.200000000000003 66.0 17.700000000000003 65.8Q15.200000000000001 65.6 11.4 65.6Q7.6000000000000005 65.6 5.3500000000000005 65.8Q3.1 66.0 -0.2 66.0Q-0.6000000000000001 66.0 -0.6000000000000001 65.4Q-0.6000000000000001 64.8 -0.2 64.8Q2.5 64.8 4.45 63.7Q6.4 62.6 8.3 59.650000000000006Q10.200000000000001 56.7 12.5 51.4L34.0 2.8999999999999986Q34.2 2.5999999999999943 34.900000000000006 2.5999999999999943Q35.6 2.5999999999999943 35.7 2.8999999999999986L60.2 52.3Q62.5 57.1 64.30000000000001 59.85Q66.10000000000001 62.6 67.7 63.7Q69.3 64.8 71.10000000000001 64.8ZM122.70000000000002 66.0H79.30000000000001Q79.00000000000001 66.0 79.00000000000001 65.4Q79.00000000000001 64.8 79.30000000000001 64.8Q82.60000000000001 64.8 84.20000000000002 64.3Q85.80000000000001 63.8 86.35000000000001 62.3Q86.9 60.8 86.9 57.9V11.599999999999994Q86.9 8.699999999999996 86.35000000000001 7.2499999999999964Q85.80000000000001 5.799999999999997 84.20000000000002 5.2499999999999964Q82.60000000000001 4.699999999999996 79.30000000000001 4.699999999999996Q79.00000000000001 4.699999999999996 79.00000000000001 4.099999999999998Q79.00000000000001 3.5 79.30000000000001 3.5H120.9Q121.9 3.5 121.9 4.399999999999999L122.10000000000001 17.4Q122.10000000000001 17.599999999999994 121.60000000000001 17.649999999999995Q121.10000000000001 17.699999999999996 120.9 17.4Q119.80000000000001 11.699999999999996 116.30000000000001 8.899999999999995Q112.80000000000001 6.099999999999994 107.10000000000001 6.099999999999994H103.00000000000001Q100.50000000000001 6.099999999999994 99.05000000000001 6.649999999999995Q97.60000000000001 7.199999999999996 97.0 8.449999999999996Q96.4 9.699999999999996 96.4 11.799999999999997V57.5Q96.4 59.6 96.95000000000002 60.95Q97.50000000000001 62.3 98.70000000000002 62.849999999999994Q99.9 63.4 102.10000000000001 63.4H107.00000000000001Q113.80000000000001 63.4 118.00000000000001 60.15Q122.20000000000002 56.9 124.00000000000001 50.5Q124.10000000000001 50.2 124.65 50.3Q125.20000000000002 50.4 125.20000000000002 50.6Q124.80000000000001 53.4 124.50000000000001 57.3Q124.20000000000002 61.2 124.20000000000002 64.5Q124.20000000000002 66.0 122.70000000000002 66.0ZM117.10000000000001 43.4Q117.10000000000001 39.2 114.30000000000001 37.0Q111.5 34.8 105.9 34.8H91.9V32.199999999999996H106.00000000000001Q111.60000000000001 32.199999999999996 114.30000000000001 30.299999999999997Q117.00000000000001 28.4 117.00000000000001 24.799999999999997Q117.00000000000001 24.5 117.55000000000001 24.5Q118.10000000000001 24.5 118.10000000000001 24.799999999999997Q118.10000000000001 28.0 118.05000000000001 29.8Q118.00000000000001 31.6 118.00000000000001 33.5Q118.00000000000001 35.9 118.15 38.25Q118.30000000000001 40.599999999999994 118.30000000000001 43.4Q118.30000000000001 43.599999999999994 117.70000000000002 43.599999999999994Q117.10000000000001 43.599999999999994 117.10000000000001 43.4ZM174.5 66.0Q174.20000000000002 66.0 174.20000000000002 65.4Q174.20000000000002 64.8 174.5 64.8Q177.0 64.8 178.05 64.0Q179.10000000000002 63.2 177.5 60.9L146.10000000000002 12.5Q143.3 8.199999999999996 140.8 6.449999999999996Q138.3 4.699999999999996 135.3 4.699999999999996Q135.0 4.699999999999996 135.0 4.099999999999998Q135.0 3.5 135.3 3.5Q137.20000000000002 3.5 139.40000000000003 3.6499999999999986Q141.60000000000002 3.799999999999997 143.5 3.799999999999997Q147.70000000000002 3.799999999999997 151.3 3.6499999999999986Q154.9 3.5 157.60000000000002 3.5Q157.8 3.5 157.8 4.099999999999998Q157.8 4.699999999999996 157.60000000000002 4.699999999999996Q155.10000000000002 4.699999999999996 154.0 5.449999999999996Q152.9 6.199999999999996 154.5 8.699999999999996L186.4 57.7Q188.9 61.5 191.55 63.15Q194.20000000000002 64.8 197.90000000000003 64.8Q198.20000000000002 64.8 198.20000000000002 65.4Q198.20000000000002 66.0 197.90000000000003 66.0Q195.8 66.0 193.20000000000002 65.9Q190.60000000000002 65.8 187.70000000000002 65.8Q183.5 65.8 180.35000000000002 65.9Q177.20000000000002 66.0 174.5 66.0ZM134.70000000000002 66.0Q134.4 66.0 134.4 65.4Q134.4 64.8 134.70000000000002 64.8Q137.8 64.8 141.9 62.0Q146.0 59.2 150.5 52.9L163.8 34.9L165.4 36.2L153.3 53.3Q149.5 58.7 150.0 61.75Q150.5 64.8 155.4 64.8Q155.60000000000002 64.8 155.60000000000002 65.4Q155.60000000000002 66.0 155.4 66.0Q152.5 66.0 150.0 65.9Q147.5 65.8 143.3 65.8Q140.60000000000002 65.8 138.90000000000003 65.9Q137.20000000000002 66.0 134.70000000000002 66.0ZM167.20000000000002 34.7 165.60000000000002 33.4 177.5 16.5Q181.4 10.899999999999999 180.95 7.799999999999997Q180.5 4.699999999999996 175.60000000000002 4.699999999999996Q175.4 4.699999999999996 175.4 4.099999999999998Q175.4 3.5 175.60000000000002 3.5Q178.4 3.5 180.95 3.6499999999999986Q183.5 3.799999999999997 187.70000000000002 3.799999999999997Q190.5 3.799999999999997 192.2 3.6499999999999986Q193.9 3.5 196.3 3.5Q196.60000000000002 3.5 196.60000000000002 4.099999999999998Q196.60000000000002 4.699999999999996 196.3 4.699999999999996Q193.20000000000002 4.699999999999996 189.05 7.649999999999995Q184.9 10.599999999999994 180.20000000000002 17.0ZM239.3 67.2Q232.10000000000002 67.2 226.25 64.65Q220.4 62.1 216.25 57.6Q212.10000000000002 53.1 209.85000000000002 47.25Q207.60000000000002 41.4 207.60000000000002 34.8Q207.60000000000002 26.699999999999996 210.75 20.599999999999998Q213.9 14.5 219.10000000000002 10.45Q224.3 6.399999999999999 230.5 4.399999999999999Q236.70000000000002 2.3999999999999986 242.8 2.3999999999999986Q250.20000000000002 2.3999999999999986 256.05 5.049999999999997Q261.90000000000003 7.699999999999996 266.0 12.199999999999996Q270.1 16.699999999999996 272.25 22.4Q274.40000000000003 28.1 274.40000000000003 34.099999999999994Q274.40000000000003 41.099999999999994 271.6 47.099999999999994Q268.8 53.1 263.95000000000005 57.6Q259.1 62.1 252.75000000000003 64.65Q246.40000000000003 67.2 239.3 67.2ZM242.70000000000002 64.8Q248.70000000000002 64.8 253.45000000000005 61.599999999999994Q258.20000000000005 58.4 260.95000000000005 52.15Q263.70000000000005 45.9 263.70000000000005 37.0Q263.70000000000005 27.699999999999996 260.70000000000005 20.499999999999996Q257.70000000000005 13.299999999999997 252.10000000000002 9.149999999999999Q246.50000000000003 5.0 238.70000000000002 5.0Q229.00000000000003 5.0 223.65000000000003 11.95Q218.3 18.9 218.3 31.199999999999996Q218.3 38.4 220.10000000000002 44.55Q221.90000000000003 50.7 225.15000000000003 55.3Q228.40000000000003 59.9 232.85000000000002 62.349999999999994Q237.3 64.8 242.70000000000002 64.8Z" />
  </svg>
}

// The AexoEdits app icon: the cream A-flask on forest with a brass play mark (app/scripts/icons.cjs renders the same).
export function Glyph({ className = '' }: { className?: string }) {
  return <svg className={className} viewBox="0 0 1024 1024" role="img" aria-label="AexoEdits">
    <rect width="1024" height="1024" rx="230" fill="#1F3D2B" />
    <g transform="translate(262 196) scale(3.125) translate(-20 0)" fill="#F3EBDD">
      <path d="M80 74V106L35 194Q29 208 44 208H58Q66 208 70 200Q100 150 130 200Q134 208 142 208H156Q171 208 165 194L120 106V74"
        fill="none" stroke="#F3EBDD" strokeWidth="16" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="106" cy="46" r="8.5" /><circle cx="91" cy="26" r="5.5" /><circle cx="108" cy="9" r="3.5" />
      <path fill="#B8955A" d="M90 120L116 136L90 152Z" />
    </g>
  </svg>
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
