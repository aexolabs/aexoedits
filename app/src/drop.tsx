import { FolderUp, Upload } from 'lucide-react'
import { useRef, useState, type DragEvent } from 'react'
import { useOverview, useToast } from './lib'

// One drop zone for everything: a folder (or several files) = trip footage -> one short; one long video -> up to 7
// moment shorts; one short video -> the editor (captions on, cut queued). The local tools do the rest in the queue.
const LONG_SEC = 180
const VIDEO = /\.(mp4|mov|m4v|mkv)$/i, MEDIA = /\.(mp4|mov|m4v|mkv|jpe?g|png|heic)$/i
const plain = (n: string) => n.replace(/[^\w .()-]+/g, '-').replace(/^[. ]+|[. ]+$/g, '') || 'Footage'

const seconds = (f: File) => new Promise<number>(ok => {
  const v = document.createElement('video'), url = URL.createObjectURL(f)
  v.preload = 'metadata'
  v.onloadedmetadata = () => { URL.revokeObjectURL(url); ok(v.duration || 0) }
  v.onerror = () => { URL.revokeObjectURL(url); ok(0) }  // unknown: treated as a short clip (the editor checks it)
  v.src = url
})

const send = (url: string, f: File, onPct: (p: number) => void) => new Promise<{ result?: string; error?: string }>(ok => {
  const x = new XMLHttpRequest()
  x.open('POST', url)
  x.upload.onprogress = e => e.lengthComputable && onPct(e.loaded / e.total)
  x.onload = () => { try { ok(JSON.parse(x.responseText)) } catch { ok({ error: 'upload failed' }) } }
  x.onerror = () => ok({ error: 'upload failed' })
  x.send(f)
})

async function filesOf(e: DragEvent): Promise<{ files: File[]; folder: string }> {
  // a dropped folder arrives as a directory entry: read its files (one level, like a camera card folder)
  const items = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()).filter(Boolean) as FileSystemEntry[]
  const dir = items.find(i => i.isDirectory) as FileSystemDirectoryEntry | undefined
  if (!dir) return { files: [...e.dataTransfer.files], folder: '' }
  const entries = await new Promise<FileSystemEntry[]>(ok => {
    const r = dir.createReader(), all: FileSystemEntry[] = []
    const more = () => r.readEntries(es => { if (es.length) { all.push(...es); more() } else ok(all) })
    more()
  })
  const files = await Promise.all(entries.filter(x => x.isFile).map(x => new Promise<File>(ok => (x as FileSystemFileEntry).file(ok))))
  return { files, folder: dir.name }
}

export function DropZone() {
  const { ov, refresh } = useOverview()
  const toast = useToast()
  const pick = useRef<HTMLInputElement>(null), pickDir = useRef<HTMLInputElement>(null)
  const [client, setClient] = useState(''), [over, setOver] = useState(false), [busy, setBusy] = useState('')
  const profiles = ov?.clients || []
  const cur = client || profiles[0]?.client || ''
  const q = (s: string) => encodeURIComponent(s)

  const go = async (all: File[], folder = '') => {
    const files = all.filter(f => MEDIA.test(f.name))
    if (busy) return
    if (!cur) return toast('Add a profile in Settings first')
    if (!files.some(f => VIDEO.test(f.name))) return toast('Drop a video, several clips or a folder of footage')
    try {
      if (files.length === 1) {
        const f = files[0], sec = await seconds(f)
        const long = sec >= LONG_SEC
        setBusy(long ? 'Long video: uploading' : 'Video: uploading')
        const j = await send(`/api/${long ? 'clip' : 'edit'}/upload?client=${q(cur)}&name=${q(plain(f.name))}`, f,
          p => setBusy(`${long ? 'Long video' : 'Video'}: uploading ${Math.round(100 * p)}%`))
        toast(j.result ? (long ? `${j.result}. Up to 7 moments become shorts.` : `${j.result}. Captions are on; the cut is queued.`) : j.error || 'failed')
      } else {
        const name = plain(folder || files[0].webkitRelativePath.split('/')[0] || `Footage ${new Date().toISOString().slice(0, 10)}`)
        for (const [i, f] of files.entries()) {
          setBusy(`Footage: ${i + 1} of ${files.length}`)
          const j = await send(`/api/footage/upload?client=${q(cur)}&folder=${q(name)}&name=${q(plain(f.name))}`, f,
            p => setBusy(`Footage: ${i + 1} of ${files.length} (${Math.round(100 * p)}%)`))
          if (j.error) throw new Error(`${f.name}: ${j.error}`)
        }
        const r = await fetch('/api/footage/prep', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ client: cur, folder: name }) }).then(r => r.json())
        toast(r.result || r.error)
      }
      refresh()
    } catch (e) { toast((e as Error).message) } finally { setBusy('') }
  }

  return <div className={`dropzone${over ? ' over' : ''}`} onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
    onDrop={async e => { e.preventDefault(); setOver(false); const { files, folder } = await filesOf(e); go(files, folder) }}>
    <div className="txt"><b>{busy || 'Drop a video or footage here'}</b>
      <small>One long video: up to 7 moments become shorts. One short video: opens in the editor with captions. A folder of clips and photos: one short, planned for you.</small></div>
    <div className="row wrap">
      {profiles.length > 1 && <select className="btn ghost sm" value={cur} onChange={e => setClient(e.target.value)} aria-label="Profile">{profiles.map(c => <option key={c.client} value={c.client}>{c.label}</option>)}</select>}
      <input ref={pick} type="file" hidden multiple accept=".mp4,.mov,.m4v,.mkv,.jpg,.jpeg,.png,.heic,video/*,image/*" onChange={e => { go([...e.target.files || []]); e.target.value = '' }} />
      <input ref={pickDir} type="file" hidden multiple {...{ webkitdirectory: '' }} onChange={e => { go([...e.target.files || []]); e.target.value = '' }} />
      <button className="btn sm" disabled={!!busy || !cur} onClick={() => pick.current?.click()}><Upload />Pick videos</button>
      <button className="btn ghost sm" disabled={!!busy || !cur} onClick={() => pickDir.current?.click()}><FolderUp />Pick folder</button>
      {!cur && <span className="small muted">Add a profile in Settings first: it holds the style your videos get.</span>}
    </div>
  </div>
}
