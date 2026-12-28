import { useMemo, useRef, useState, type FormEvent } from 'react'
import { api, fmtDateTime, plural } from '../api'
import { revealWhenStacked, useApi, useDebounced } from '../hooks'
import { Empty, ErrorBox, Loading, PageHead, ScrollX, TabPanel, Tabs } from '../ui'
import { useAuth } from '../auth'

interface TreeNode { id: string; label: string; alt_labels: string[]; children: TreeNode[] }
interface BranchProps { n: TreeNode; sel: string; open: Set<string>; onSel: (id: string) => void; onToggle: (id: string) => void }

const countBelow = (x: TreeNode): number => x.children.reduce((a, c) => a + 1 + countBelow(c), 0)

function Branch({ n, sel, open, onSel, onToggle }: BranchProps) {
  const isOpen = open.has(n.id)
  const parent = n.children.length > 0
  return (
    <li>
      <span className="twisty" aria-hidden="true">{parent ? (isOpen ? '▾' : '▸') : '·'}</span>
      <button className="node" aria-current={sel === n.id} aria-expanded={parent ? isOpen : undefined}
        onClick={() => { onSel(n.id); if (parent) onToggle(n.id) }}>{n.label}</button>
      {parent && <span className="count">{countBelow(n)}</span>}
      {isOpen && parent && <ul>{n.children.map(c => <Branch key={c.id} n={c} sel={sel} open={open} onSel={onSel} onToggle={onToggle} />)}</ul>}
    </li>
  )
}

const TABS = [['browse', 'Browse'], ['map', 'Try the mapper'], ['review', 'Review queue'], ['changes', 'Change log']] as const

export default function Ontology() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('browse')
  const summary = useApi<any>('/api/ontology')
  return (
    <>
      <PageHead title="Ontology">
        {summary.data ? <>Version {summary.data.version}: {summary.data.concepts} SKOS concepts in {summary.data.domains.length} domains, {summary.data.labels} labels, up to {summary.data.max_depth} levels deep.</> : 'The concept hierarchy that decides which preferences compete.'}
      </PageHead>
      <Tabs id="onto" label="Ontology views" tabs={TABS} value={tab} onChange={setTab} />
      <TabPanel id="onto" value={tab}>
        {tab === 'browse' && <Browse />}
        {tab === 'map' && <Mapper />}
        {tab === 'review' && <Review onChange={summary.reload} />}
        {tab === 'changes' && <Changes />}
      </TabPanel>
    </>
  )
}

/** Look-ups over the tree: the label of every concept, and all the concepts above it. */
function useTreeIndex(roots: TreeNode[] | null) {
  return useMemo(() => {
    const labels = new Map<string, string>()
    const above = new Map<string, Set<string>>()  // a concept can sit under several parents
    const walk = (n: TreeNode, path: string[]) => {
      labels.set(n.id, n.label)
      const set = above.get(n.id) ?? new Set<string>()
      path.forEach(p => set.add(p))
      above.set(n.id, set)
      n.children.forEach(c => walk(c, [...path, n.id]))
    }
    roots?.forEach(r => walk(r, []))
    return { labels, above }
  }, [roots])
}

function Browse() {
  const tree = useApi<TreeNode[]>('/api/ontology/tree')
  const { labels, above } = useTreeIndex(tree.data)
  const [sel, setSel] = useState('Sushi')
  const [open, setOpen] = useState<Set<string>>(() => new Set(['Food']))
  const [q, setQ] = useState('')
  const detail = useRef<HTMLElement>(null)
  const query = useDebounced(q.trim(), 150)
  const search = useApi<any[]>(query.length >= 2 ? '/api/ontology/search' : null, { q: query })
  const concept = useApi<any>(`/api/ontology/concept/${encodeURIComponent(sel)}`)
  const c = concept.data

  function select(id: string) { setSel(id); revealWhenStacked(detail.current) }
  /** Jump to a concept from the search or a link: also unfold the tree down to it. */
  function goTo(id: string) { setOpen(o => new Set([...o, ...(above.get(id) ?? [])])); setQ(''); select(id) }
  const toggle = (id: string) => setOpen(o => { const s = new Set(o); if (!s.delete(id)) s.add(id); return s })
  const links = (ids: string[]) => ids.length
    ? ids.map(b => <button key={b} className="btn quiet small link" onClick={() => goTo(b)}>{labels.get(b) ?? b}</button>) : '–'

  return (
    <>
      <ErrorBox error={tree.error} onRetry={tree.reload} />
      {tree.loading && !tree.data && <Loading />}
      {tree.data && <div className="grid-chat tree-detail">
        <section className="panel tree" aria-label="Concept tree">
          <input type="search" className="input" placeholder="Search concepts and synonyms" value={q} onChange={e => setQ(e.target.value)} aria-label="Search concepts" />
          {q.trim().length >= 2 && (
            <div aria-live="polite">
              <ErrorBox error={search.error} onRetry={search.reload} />
              {search.data && search.data.length > 0 && (
                <ul className="hits">
                  {search.data.slice(0, 8).map(h => <li key={h.id}><button className="node" onClick={() => goTo(h.id)}>{h.label}</button> <span className="tiny muted">{h.path.join(' › ')}</span></li>)}
                </ul>
              )}
              {search.data && !search.data.length && !search.loading && query === q.trim() && <p className="small muted" style={{ margin: '8px 0' }}>No concept matches “{query}”.</p>}
            </div>
          )}
          <ul style={{ marginTop: 10 }}>{tree.data.map(r => <Branch key={r.id} n={r} sel={sel} open={open} onSel={select} onToggle={toggle} />)}</ul>
        </section>
        <section className="panel stack" ref={detail} aria-label="Concept details">
          <ErrorBox error={concept.error} onRetry={concept.reload} />
          {concept.loading && !c && <Loading />}
          {c && (
            <>
              <h2>{c.label}</h2>
              <div className="small muted">{c.path.join(' › ')} · <code>{c.iri}</code></div>
              <dl className="kv">
                <dt>Synonyms</dt><dd>{c.alt_labels.join(', ') || '–'}</dd>
                <dt>Broader</dt><dd>{links(c.broader)}</dd>
                <dt>Narrower</dt><dd>{links(c.narrower)}</dd>
                <dt>Related</dt><dd>{links(c.related)}</dd>
                <dt>Below it</dt><dd>{plural(c.descendants, 'concept')}</dd>
              </dl>
              <div className="sunk small">
                A preference about <b>{c.label}</b> is an exception to any opposite preference about
                {' '}{c.path.slice(0, -1).join(', ') || 'nothing (it is a domain root)'}, and is overridden for everything below it
                by more specific statements.
              </div>
            </>
          )}
        </section>
      </div>}
    </>
  )
}

function Mapper() {
  const [q, setQ] = useState('chilli-heavy dishes')
  const [phrase, setPhrase] = useState(q)
  const { data: res, error, loading, reload } = useApi<any>('/api/ontology/map', { q: phrase })
  function map(e: FormEvent) {
    e.preventDefault()
    const next = q.trim()
    if (!next) return
    if (next === phrase) reload()
    else setPhrase(next)
  }
  return (
    <section className="panel stack" style={{ maxWidth: 760 }}>
      <p className="muted">Type how someone might phrase a thing they like. The mapper tries an exact label, then the head word, then typo repair.</p>
      <form className="row" onSubmit={map}>
        <input className="input" style={{ flex: '1 1 200px', width: 'auto' }} value={q} onChange={e => setQ(e.target.value)} aria-label="Phrase" />
        <button className="btn primary" disabled={!q.trim()}>Map it</button>
      </form>
      <div className="row small">{['spicy thrillers', 'prawn curries', 'suhsi', 'learning thai', 'bubble tea', 'red-eye flights'].map(x =>
        <button key={x} className="btn quiet small" onClick={() => { setQ(x); setPhrase(x) }}>{x}</button>)}</div>
      <ErrorBox error={error} onRetry={reload} />
      {res && (
        <dl className="kv" aria-live="polite" aria-busy={loading}>
          <dt>Phrase</dt><dd>“{res.phrase}”</dd>
          <dt>Concept</dt><dd><b>{res.path.length ? res.path.join(' › ') : res.concept}</b></dd>
          <dt>Method</dt><dd>{res.method}{res.matched && ` (matched “${res.matched}”)`}, score {res.score}</dd>
          <dt>Review</dt><dd>{res.needs_review ? `would be queued: ${res.why}` : 'no review needed'}</dd>
        </dl>
      )}
    </section>
  )
}

function Review({ onChange }: { onChange: () => void }) {
  const { account } = useAuth()
  const reviewer = !!account?.is_admin
  const queue = useApi<any[]>('/api/ontology/proposals', { status: 'pending' })
  const tree = useApi<TreeNode[]>(reviewer ? '/api/ontology/tree' : null)
  const { labels } = useTreeIndex(tree.data)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [manual, setManual] = useState<Record<string, string>>({})
  async function decide(id: string, body: any) {
    setBusy(true)
    setMsg(null)
    setError(null)
    try {
      const r = await api<any>(`/api/ontology/proposals/${encodeURIComponent(id)}`, { method: 'POST', body })
      setMsg(r.status === 'approved' ? `Approved. Ontology is now v${r.version}; re-keyed ${plural(r.rekeyed, 'earlier statement')}.` : 'Rejected.')
      queue.reload()
      onChange()
    } catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="stack">
      <p className="muted" style={{ margin: 0 }}>Phrases from real conversations that the ontology does not cover, or only covers by their head word. Nothing is added without approval.</p>
      {!reviewer && <div className="sunk small" role="note">You can see the items that came from your own conversations. Only reviewers can approve changes, because the ontology is shared by every user.</div>}
      {msg && <div className="sunk small" role="status">{msg}</div>}
      <ErrorBox error={error} />
      <ErrorBox error={queue.error} onRetry={queue.reload} />
      {queue.loading && !queue.data && <Loading />}
      {queue.data && !queue.data.length && <div className="panel"><Empty title="Nothing to review">New phrases appear here when people mention things the ontology doesn’t know yet.</Empty></div>}
      <datalist id="concept-ids">{[...labels].map(([id, label]) => <option key={id} value={id}>{label}</option>)}</datalist>
      {queue.data?.map(p => {
        const parent = (manual[p.id] ?? '').trim()
        return (
          <div key={p.id} className="panel stack">
            <div className="spread"><h2 className="h3">“{p.surface}”</h2><span className="small muted">heard {p.occurrences}× · {p.kind}</span></div>
            {!p.payload.length && <p className="small muted" style={{ margin: 0 }}>No automatic suggestion for this phrase. A reviewer can place it by hand.</p>}
            {p.payload.length > 0 && <ScrollX label={`Proposals for ${p.surface}`}>
              <table className="t">
                <thead><tr><th>Proposal</th><th>Why</th><th className="num">Score</th><th><span className="sr-only">Action</span></th></tr></thead>
                <tbody>
                  {p.payload.map((o: any, i: number) => (
                    <tr key={i}>
                      <td>{o.source === 'alias' ? <>synonym of <b>{o.parent}</b></> : <>new concept under <b>{o.parent}</b></>}</td>
                      <td className="small">{o.reasons.join('; ')}{o.checks && !o.checks.ok && <span style={{ color: 'var(--avoids)' }}> - fails checks</span>}</td>
                      <td className="num">{Number(o.score).toFixed(2)}</td>
                      <td><button className="btn small" disabled={!reviewer || busy || (o.checks && !o.checks.ok)} onClick={() => decide(p.id, { approve: true, choice: i })}
                        aria-label={`Approve ${p.surface} as ${o.source === 'alias' ? 'a synonym of' : 'a new concept under'} ${o.parent}`}>Approve</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollX>}
            <div className="row">
              <input className="input" style={{ maxWidth: 280 }} list="concept-ids" placeholder="or place under a concept id" value={manual[p.id] ?? ''} disabled={!reviewer}
                onChange={e => setManual({ ...manual, [p.id]: e.target.value })} aria-label={`Concept to place ${p.surface} under`} />
              <button className="btn" disabled={!reviewer || !parent || busy} onClick={() => decide(p.id, { approve: true, parent })}>Place manually</button>
              <button className="btn quiet" disabled={!reviewer || busy} onClick={() => decide(p.id, { approve: false })}>Reject</button>
            </div>
          </div>
        )
      })}
    </div>
  )
}

function Changes() {
  const log = useApi<any[]>('/api/ontology/changelog')
  if (log.loading && !log.data) return <Loading />
  if (!log.data) return <ErrorBox error={log.error} onRetry={log.reload} />
  return (
    <section className="panel">
      {!log.data.length ? <Empty title="No changes yet">Approved proposals are recorded here with their version.</Empty> : (
        <ScrollX label="Ontology change log"><table className="t"><thead><tr><th>Version</th><th>Change</th><th>By</th><th>When</th></tr></thead>
          <tbody>{[...log.data].reverse().map((c, i) => (
            <tr key={i}><td className="mono">{c.version}</td>
              <td>{c.added ? <>added <b>{c.label}</b> under {c.parent}</> : <>“{c.alias}” is now a synonym of <b>{c.of}</b></>}</td>
              <td>{c.reviewer}</td><td className="small">{fmtDateTime(c.at)}</td></tr>))}
          </tbody></table></ScrollX>
      )}
    </section>
  )
}
