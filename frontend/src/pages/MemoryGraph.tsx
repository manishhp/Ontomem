import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape, { type Core } from 'cytoscape'
import { Link } from 'react-router-dom'
import { fmtDate, fmtDateTime, plural } from '../api'
import { revealWhenStacked, useApi, useDebounced } from '../hooks'
import { Code, Empty, ErrorBox, KeyView, Loading, PageHead, Pol, RuleTag } from '../ui'

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

/** Width of a concept box: its text, measured in the font it is drawn with. */
const ruler = document.createElement('canvas').getContext('2d')
const textWidth = (px: number) => (n: any) => {
  if (!ruler) return n.data('label').length * px * 0.55
  ruler.font = `${px}px 'Atkinson Hyperlegible', sans-serif`
  return Math.ceil(ruler.measureText(n.data('label')).width)
}

function style(): any[] {
  const pol = { likes: css('--likes'), dislikes: css('--dislikes'), avoids: css('--avoids'), neutral: css('--neutral') }
  return [
    { selector: 'node', style: { label: 'data(label)', 'font-family': 'Atkinson Hyperlegible, sans-serif', 'font-size': 15, color: css('--ink'), 'text-background-color': css('--panel'), 'text-background-opacity': 0.85, 'text-background-padding': '2px',
      'text-valign': 'bottom', 'text-margin-y': 4, 'text-wrap': 'wrap', 'text-max-width': 130, 'background-color': css('--panel'),
      'border-width': 2, 'border-color': css('--rule-strong'), width: 22, height: 22 } },
    { selector: 'node[kind="user"]', style: { 'background-color': css('--ink'), 'border-color': css('--ink'), width: 34, height: 34, color: css('--ink'), 'font-weight': 700 } },
    { selector: 'node[kind="role"]', style: { 'background-color': css('--accent'), 'border-color': css('--accent'), width: 24, height: 24, shape: 'round-rectangle' } },
    { selector: 'node[kind="concept"]', style: { shape: 'round-rectangle', width: textWidth(14), 'text-wrap': 'none', height: 18, padding: 6, 'text-valign': 'center', 'text-margin-y': 0,
      'background-color': css('--sunk'), 'border-width': 1, 'border-color': css('--rule-strong'), 'font-size': 14, 'text-background-opacity': 0 } },
    { selector: 'node[kind="concept"][?ancestor]', style: { color: css('--ink-3'), 'border-style': 'dashed' } },
    { selector: 'node[kind="unmapped"]', style: { shape: 'round-rectangle', width: textWidth(12), 'text-wrap': 'none', height: 18, padding: 6, 'text-valign': 'center', 'text-margin-y': 0,
      'background-color': css('--dislikes-soft'), 'border-color': css('--dislikes'), 'border-style': 'dashed', 'font-size': 12, 'text-background-opacity': 0 } },
    ...Object.entries(pol).map(([k, c]) => ({ selector: `node[kind="preference"][polarity="${k}"]`, style: { 'background-color': c, 'border-color': c } })),
    { selector: 'node[kind="preference"][polarity="avoids"]', style: { shape: 'diamond', width: 26, height: 26 } },
    { selector: 'node[kind="preference"][status="retired"]', style: { opacity: 0.35, 'border-style': 'dashed', 'background-opacity': 0.25 } },
    { selector: 'node[kind="preference"][?needs_confirmation]', style: { 'border-color': css('--flag'), 'border-width': 4 } },
    { selector: 'node:selected', style: { 'overlay-color': css('--accent'), 'overlay-opacity': 0.15, 'overlay-padding': 6 } },
    { selector: 'edge', style: { width: 1.4, 'line-color': css('--rule-strong'), 'curve-style': 'bezier', 'target-arrow-shape': 'none' } },
    { selector: 'edge[kind="broader"]', style: { 'line-style': 'dashed', 'target-arrow-shape': 'triangle', 'target-arrow-color': css('--rule-strong'), 'arrow-scale': 0.7 } },
    { selector: 'edge[kind="supersededBy"]', style: { 'line-color': css('--dislikes'), 'target-arrow-shape': 'triangle', 'target-arrow-color': css('--dislikes'), width: 2,
      label: 'superseded by', 'font-size': 9, color: css('--dislikes'), 'text-rotation': 'autorotate', 'text-background-color': css('--panel'), 'text-background-opacity': 1 } },
    { selector: 'edge[kind="exceptionTo"]', style: { 'line-color': css('--likes'), 'target-arrow-shape': 'triangle', 'target-arrow-color': css('--likes'), width: 2,
      label: 'exception to', 'font-size': 9, color: css('--likes'), 'text-rotation': 'autorotate', 'text-background-color': css('--panel'), 'text-background-opacity': 1 } },
    { selector: 'edge[kind="refines"]', style: { 'line-color': css('--accent'), 'line-style': 'dotted', 'target-arrow-shape': 'triangle', 'target-arrow-color': css('--accent') } },
  ]
}

/** Two nodes can share polarity and concept ("likes sushi", "dislikes sushi" for its price): say what sets them apart. */
const qualifier = (n: any) =>
  [n.intent !== 'standing' && n.intent, n.context !== 'any' && n.context, n.aspect !== 'general' && n.aspect].filter(Boolean).join(', ')

export default function MemoryGraph() {
  const mem = useApi<any>('/api/memory')
  const [t, setT] = useState(1000)
  const [history, setHistory] = useState(true)
  const [ancestors, setAncestors] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const side = useRef<HTMLElement>(null)
  const cy = useRef<Core | null>(null)

  const range = useMemo(() => {
    const first = mem.data?.first_event ? new Date(mem.data.first_event).getTime() : null
    const last = mem.data?.last_event ? new Date(mem.data.last_event).getTime() : null
    return first && last && last > first ? { first, last } : null
  }, [mem.data])
  const at = (v: number) => (range && v < 1000 ? new Date(range.first + (range.last - range.first) * v / 1000) : null)
  const asOf = at(t)
  const fetchedAt = at(useDebounced(t, 120))
  const { data: graph, error, loading, reload } = useApi<any>('/api/memory/graph', { as_of: fetchedAt ? toLocalIso(fetchedAt) : undefined, history, ancestors })
  const detail = useApi<any>(selected ? `/api/memory/node/${encodeURIComponent(selected)}` : null)
  const prefs: any[] = useMemo(() => (graph?.nodes ?? []).filter((n: any) => n.kind === 'preference'), [graph])

  // The canvas has no CSS: create it once, and restyle it when the fonts arrive or the colour scheme changes.
  useEffect(() => {
    if (!box.current) return
    const c = cytoscape({ container: box.current, style: style(), minZoom: 0.2, maxZoom: 3 })
    cy.current = c
    c.on('tap', e => {
      if (e.target === c) setSelected(null)
      else if (e.target.isNode() && e.target.data('kind') === 'preference') { setSelected(e.target.data('node_id')); revealWhenStacked(side.current) }
    })
    const restyle = () => { if (!c.destroyed()) c.style(style()) }
    const dark = window.matchMedia('(prefers-color-scheme: dark)')
    dark.addEventListener('change', restyle)
    document.fonts.ready.then(restyle)
    return () => { dark.removeEventListener('change', restyle); c.destroy(); cy.current = null }
  }, [])

  useEffect(() => {
    const c = cy.current
    if (!c || !graph) return
    c.elements().remove()
    c.add([
      ...graph.nodes.map((n: any) => ({ data: n.kind === 'preference' && qualifier(n) ? { ...n, label: `${n.label} (${qualifier(n)})` } : n })),
      ...graph.edges.map((e: any) => ({ data: e })),
    ])
    const ring: Record<string, number> = { user: 4, role: 3, preference: 2, concept: 1, unmapped: 1 }
    const layout = graph.nodes.some((n: any) => n.ancestor)
      ? { name: 'cose', animate: false, nodeRepulsion: () => 14000, idealEdgeLength: () => 85, padding: 24, nodeDimensionsIncludeLabels: true, randomize: false }
      // you at the centre, preference nodes on the inner ring, the concepts they are about on the outer ring
      : { name: 'concentric', animate: false, padding: 30, minNodeSpacing: graph.nodes.length < 14 ? 60 : 22, spacingFactor: 0.9, levelWidth: () => 1, startAngle: -Math.PI / 2,
          concentric: (n: any) => ring[n.data('kind')] ?? 1, nodeDimensionsIncludeLabels: false }
    c.layout(layout as any).run()
    if (c.zoom() > 1.3) { c.zoom(1.3); c.center() }  // a graph of one or two nodes is not blown up to fill the space
  }, [graph])

  useEffect(() => {  // the highlight in the graph follows the side panel
    const c = cy.current
    if (!c) return
    c.nodes().unselect()
    if (selected) c.nodes().filter(n => n.data('node_id') === selected).select()
  }, [selected, graph])

  const zoom = (by: number) => {
    const c = cy.current
    c?.zoom({ level: c.zoom() * by, renderedPosition: { x: c.width() / 2, y: c.height() / 2 } })
  }
  const label = asOf ? `As of ${fmtDateTime(asOf.toISOString())}` : 'Now'

  return (
    <>
      <PageHead title="Memory graph">
        Each dot is a reified preference node, linked to you (or the person it is about) and to its SKOS concept. Drag the
        slider to see what the memory believed at any earlier moment.
      </PageHead>
      <ErrorBox error={error ?? mem.error} onRetry={() => { reload(); mem.reload() }} />
      <div className="grid-chat main-aside">
        <section className="panel flush" aria-label="Graph">
          <div style={{ padding: '14px 18px', borderBottom: '1px solid var(--rule)' }} className="stack">
            <div className="time-ctl">
              <label htmlFor="asof" className="small"><b>{label}</b></label>
              <input id="asof" type="range" min={0} max={1000} value={t} aria-valuetext={label} onChange={e => setT(+e.target.value)} disabled={!range} />
              <label className="row small"><input type="checkbox" checked={history} onChange={e => setHistory(e.target.checked)} /> show retired values</label>
              <label className="row small"><input type="checkbox" checked={ancestors} onChange={e => setAncestors(e.target.checked)} /> full SKOS hierarchy</label>
            </div>
            <div className="legend">
              <span><i style={{ background: 'var(--likes)' }} />likes</span>
              <span><i style={{ background: 'var(--dislikes)' }} />dislikes</span>
              <span><i style={{ background: 'var(--avoids)', borderRadius: 1, transform: 'rotate(45deg) scale(.85)' }} />avoids</span>
              <span><i style={{ background: 'transparent', border: '2px dashed var(--ink-3)' }} />retired</span>
              <span><i style={{ background: 'transparent', border: '3px solid var(--flag)' }} />needs confirmation</span>
              <span><i style={{ background: 'var(--sunk)', borderRadius: 3, border: '1px solid var(--rule-strong)' }} />SKOS concept</span>
            </div>
          </div>
          <div className="graph-wrap">
            <div ref={box} className="cy" role="img" aria-label="Memory graph. The list beside it holds the same preferences as text." />
            {loading && !graph && <Loading what="Loading memory" />}
            <div className="graph-tools" role="group" aria-label="Graph view">
              <button className="btn small" onClick={() => zoom(1.25)} aria-label="Zoom in">+</button>
              <button className="btn small" onClick={() => zoom(0.8)} aria-label="Zoom out">−</button>
              <button className="btn small" onClick={() => cy.current?.fit(undefined, 30)}>Fit</button>
            </div>
          </div>
        </section>
        <aside className="panel stack" aria-label="Selected preference" ref={side}>
          {!selected && (
            <>
              <Empty title={mem.data && !mem.data.first_event ? 'Nothing remembered yet' : 'Pick a preference'}>
                {mem.data && !mem.data.first_event
                  ? <p>Tell the assistant what you like or avoid in <Link to="/chat">Chat</Link>, and it appears here.</p>
                  : <p>Choose a coloured node, or an entry below, to see its slot key, provenance, history and RDF.</p>}
                {mem.data && <div className="stat-line" style={{ justifyContent: 'center' }}>
                  <div><b>{mem.data.stats.active}</b><span>active</span></div>
                  <div><b>{mem.data.stats.retired}</b><span>retired</span></div>
                  <div><b>{mem.data.stats.needs_confirmation}</b><span>to confirm</span></div>
                </div>}
              </Empty>
              {prefs.length > 0 && (
                <ul className="pref-list" aria-label="Preferences in the graph">
                  {prefs.map(n => (
                    <li key={n.id}><button onClick={() => setSelected(n.node_id)}>
                      <span className={n.status === 'retired' ? 'retired' : ''}>{n.who !== 'self' && <b>{n.who}: </b>}{n.label}</span>
                      {(qualifier(n) || n.status === 'retired') && <span className="tiny muted">{[qualifier(n), n.status === 'retired' && 'retired'].filter(Boolean).join(' · ')}</span>}
                    </button></li>
                  ))}
                </ul>
              )}
            </>
          )}
          {selected && (
            <>
              <div><button className="btn small" onClick={() => setSelected(null)}>‹ All preferences</button></div>
              <ErrorBox error={detail.error} onRetry={detail.reload} />
              {detail.loading && !detail.data && <Loading />}
              {detail.data && <NodeDetail d={detail.data} onPick={setSelected} />}
            </>
          )}
        </aside>
      </div>
    </>
  )
}

function NodeDetail({ d, onPick }: { d: any; onPick: (id: string) => void }) {
  const n = d.node
  return (
    <>
      <div className="spread"><h2 className={n.status === 'retired' ? 'retired' : ''}>{n.label}</h2><Pol p={n.polarity} /></div>
      {n.needs_confirmation && <span className="flagged">Needs confirmation (rule R3)</span>}
      <KeyView k={n.key} />
      <dl className="kv">
        <dt>You said</dt><dd>“{n.source_text}”</dd>
        <dt>When</dt><dd>{fmtDate(n.stated_at)}{n.valid_to && ` - retired ${fmtDate(n.valid_to)}`}</dd>
        <dt>Concept</dt><dd>{n.path.join(' › ') || n.key.what}</dd>
        <dt>Strength</dt><dd>{n.strength} (confidence now {n.confidence})</dd>
        <dt>Evidence</dt><dd>{plural(n.evidence.length, 'statement')}</dd>
        <dt>Created by</dt><dd><RuleTag r={n.created_by_rule} /> {n.rule_name}</dd>
        <dt>Reason</dt><dd>{n.reason}</dd>
      </dl>
      {d.chain.length > 1 && (
        <div>
          <h3>This slot over time</h3>
          <ol className="small" style={{ paddingLeft: 18 }}>
            {d.chain.map((c: any) => (
              <li key={c.id}><button className="btn quiet small link" aria-current={c.id === n.id} onClick={() => onPick(c.id)}>
                <span className={c.status === 'retired' ? 'retired' : ''}>{c.polarity}</span></button> {fmtDate(c.valid_from)} - “{c.source_text}”</li>
            ))}
          </ol>
        </div>
      )}
      {(d.broader.length > 0 || d.narrower.length > 0) && (
        <div className="small">
          {d.broader.map((b: any) => <div key={b.id}>Narrower than <b>{b.polarity} {b.label}</b> - {b.polarity !== n.polarity ? 'exception (R2)' : 'refinement'}</div>)}
          {d.narrower.map((b: any) => <div key={b.id}>Broader than <b>{b.polarity} {b.label}</b></div>)}
        </div>
      )}
      <details>
        <summary className="small">RDF (Turtle) for this node</summary>
        <Code label="RDF in Turtle">{d.turtle}</Code>
      </details>
    </>
  )
}

function toLocalIso(d: Date) {
  const p = (x: number) => String(x).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
