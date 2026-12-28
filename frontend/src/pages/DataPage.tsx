import { useState } from 'react'
import { api, plural } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, PageHead, ScrollX } from '../ui'

const QUERIES: Record<string, string> = {
  'Current preferences': `PREFIX pref: <https://w3id.org/ontomem/pref#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?who ?concept ?polarity ?since WHERE {
  ?p pref:status "active" ; pref:subjectRole ?who ; pref:polarity ?polarity ; pref:statedAt ?since ;
     pref:concept ?c . ?c skos:prefLabel ?concept .
} ORDER BY ?since`,
  'Everything that was superseded': `PREFIX pref: <https://w3id.org/ontomem/pref#>
SELECT ?old ?oldPolarity ?new ?newPolarity ?when WHERE {
  ?o pref:supersededBy ?n ; pref:polarity ?oldPolarity ; pref:sourceText ?old ; pref:validTo ?when .
  ?n pref:polarity ?newPolarity ; pref:sourceText ?new .
}`,
  'Exceptions (rule R2)': `PREFIX pref: <https://w3id.org/ontomem/pref#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?specific ?general WHERE {
  ?a pref:exceptionTo ?b ; pref:concept ?ca . ?b pref:concept ?cb .
  ?ca skos:prefLabel ?specific . ?cb skos:prefLabel ?general .
}`,
  'Everything about seafood, at any depth': `PREFIX pref: <https://w3id.org/ontomem/pref#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX c: <https://w3id.org/ontomem/concept/>
SELECT ?label ?polarity ?status WHERE {
  ?p pref:concept ?x ; pref:polarity ?polarity ; pref:status ?status .
  ?x skos:broader* c:Seafood ; skos:prefLabel ?label .
}`,
}

type Section = 'query' | 'validate' | 'download' | 'erase'

/** IRIs are shortened to their last part. Everything else is the user's own text and stays as it is. */
const shorten = (v: string | null) => (v && /^https?:\/\/\S+$/.test(v) ? v.replace(/^.*[#/](?=.)/, '') : v ?? '')

export default function DataPage() {
  const { account, signOut, resetChat } = useAuth()
  const [q, setQ] = useState(QUERIES['Current preferences'])
  const [res, setRes] = useState<any>(null)
  const [val, setVal] = useState<any>(null)
  // one action at a time; an error is shown in the section it belongs to
  const [busy, setBusy] = useState<Section | null>(null)
  const [error, setError] = useState<{ in: Section; text: string } | null>(null)
  const [confirm, setConfirm] = useState('')
  const [msg, setMsg] = useState<string | null>(null)

  async function act(section: Section, work: () => Promise<void>) {
    setBusy(section)
    setError(null)
    try { await work() } catch (e: any) { setError({ in: section, text: e.message }) } finally { setBusy(null) }
  }
  const errorIn = (section: Section) => (error?.in === section ? error.text : null)

  const run = () => act('query', async () => {
    setRes(null)
    setRes(await api('/api/sparql', { method: 'POST', body: { query: q } }))
  })
  const validate = () => act('validate', async () => {
    setVal(null)
    setVal(await api('/api/validate/graph'))
  })
  const download = (fmt: string) => act('download', async () => {
    const text = await api<any>('/api/me/export', { params: { fmt } })
    const blob = new Blob([typeof text === 'string' ? text : JSON.stringify(text, null, 1)], { type: fmt === 'turtle' ? 'text/turtle' : 'application/ld+json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `ontomem-${account?.username}.${fmt === 'turtle' ? 'ttl' : 'jsonld'}`
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  })
  /** The memory was replaced: results and the chat on screen describe data that is gone. */
  const memoryReplaced = (text: string) => { setRes(null); setVal(null); setConfirm(''); resetChat(); setMsg(text) }
  const erase = () => act('erase', async () => {
    setMsg(null)
    const r = await api<any>('/api/me/data', { method: 'DELETE' })
    memoryReplaced(`Deleted ${plural(r.erased_events, 'event')}. Only a content-free record of the deletion remains.`)
  })
  const restore = () => act('erase', async () => {
    setMsg(null)
    await api('/api/me/reset-demo', { method: 'POST' })
    memoryReplaced('Demo history restored.')
  })

  return (
    <>
      <PageHead title="Data & privacy">Your memory is an RDF graph you can query, check and take with you - or delete.</PageHead>
      <div className="grid-2 top">
        <section className="panel stack">
          <h2>Query your memory with SPARQL</h2>
          <div className="row">{Object.keys(QUERIES).map(k => <button key={k} className="btn small" aria-pressed={q === QUERIES[k]} onClick={() => { setQ(QUERIES[k]); setRes(null); setError(null) }}>{k}</button>)}</div>
          <textarea className="input mono" rows={9} value={q} onChange={e => setQ(e.target.value)} aria-label="SPARQL query" spellCheck={false} />
          <div><button className="btn primary" onClick={run} disabled={!!busy || !q.trim()}>{busy === 'query' ? 'Running…' : 'Run query'}</button> <span className="small muted">read-only</span></div>
          <ErrorBox error={errorIn('query')} />
          {res?.type === 'select' && (
            <ScrollX label="Query results">
              <p className="small muted">{plural(res.rows.length, 'row')} from a graph of {plural(res.triples_in_graph, 'triple')}</p>
              <table className="t small"><thead><tr>{res.vars.map((v: string) => <th key={v}>{v}</th>)}</tr></thead>
                <tbody>{res.rows.map((r: any, i: number) => <tr key={i}>{res.vars.map((v: string) => <td key={v} title={r[v] ?? undefined}>{shorten(r[v])}</td>)}</tr>)}</tbody></table>
            </ScrollX>
          )}
          {res?.type === 'graph' && (
            <ScrollX label="Query results">
              <p className="small muted">{plural(res.triples.length, 'triple')} built from a graph of {res.triples_in_graph}</p>
              <table className="t small"><thead><tr><th>subject</th><th>predicate</th><th>object</th></tr></thead>
                <tbody>{res.triples.map((t: string[], i: number) => <tr key={i}>{t.map((v, k) => <td key={k} title={v}>{shorten(v)}</td>)}</tr>)}</tbody></table>
            </ScrollX>
          )}
          {res?.type === 'ask' && <p>Answer: <b>{String(res.boolean)}</b></p>}
        </section>
        <div className="stack">
          <section className="panel stack">
            <h2>Check integrity</h2>
            <p className="small">Runs every SHACL shape over your whole memory, including the two graph-level invariants:
              no two active preferences share a slot, and every retired value names its successor.</p>
            <div><button className="btn" onClick={validate} disabled={!!busy}>{busy === 'validate' ? 'Checking…' : 'Validate my memory'}</button></div>
            <ErrorBox error={errorIn('validate')} />
            {val && (val.conforms
              ? <p role="status" style={{ color: 'var(--likes)' }}><b>Conforms.</b> {val.triples} triples checked.</p>
              : <ul className="small">{val.violations.map((v: any, i: number) => <li key={i}>{v.message} - {v.value}</li>)}</ul>)}
          </section>
          <section className="panel stack">
            <h2>Download your data</h2>
            <p className="small">Everything, including retired values and provenance, as linked data.</p>
            <div className="row"><button className="btn" disabled={!!busy} onClick={() => download('json-ld')}>Download JSON-LD</button><button className="btn" disabled={!!busy} onClick={() => download('turtle')}>Download Turtle</button></div>
            <ErrorBox error={errorIn('download')} />
          </section>
          <section className="panel stack" style={{ borderColor: 'var(--avoids)' }}>
            <h2>Delete my memory</h2>
            <p className="small">Removes every event and preference. This cannot be undone. Type <b>{account?.username}</b> to confirm.</p>
            <div className="row">
              <input className="input" style={{ maxWidth: 220 }} value={confirm} onChange={e => setConfirm(e.target.value)} aria-label="Type your username to confirm" autoComplete="off" autoCapitalize="none" spellCheck={false} />
              <button className="btn danger" disabled={!!busy || confirm !== account?.username} onClick={erase}>{busy === 'erase' ? 'Working…' : 'Delete my memory'}</button>
            </div>
            <ErrorBox error={errorIn('erase')} />
            {msg && <p className="small" role="status">{msg}</p>}
            {account?.is_demo ? <div><button className="btn small" disabled={!!busy} onClick={restore}>Restore the demo history</button></div> : null}
            <div><button className="btn quiet small" onClick={signOut}>Sign out</button></div>
          </section>
        </div>
      </div>
    </>
  )
}
