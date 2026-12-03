import { useEffect, useState } from 'react'
import { api } from '../api'
import { Card, Empty, Head, OpenFolder } from '../ui'

// Reader for the knowledge base: style bibles, briefs, techniques, lessons (plain text for now; the graph comes in stage 4).
export default function Doc({ path }: { path: string }) {
  const [text, setText] = useState<string | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.doc(path).then(d => setText(d.text)).catch(e => setErr(e.message)) }, [path])
  const parts = path.split('/'), name = parts.pop() || path
  return <>
    <Head title={name} dim={parts.length ? `in ${parts.join(' / ')}` : ''}><OpenFolder path={path} label="Show file" /></Head>
    <Card>{err ? <Empty>{err}</Empty> : text == null ? <Empty>Loading…</Empty> : <pre className="doc">{text}</pre>}</Card>
  </>
}
