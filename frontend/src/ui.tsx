import { Component, useEffect, type KeyboardEvent, type ReactNode } from 'react'

export function Pol({ p }: { p: string }) {
  return <span className={`pol ${p}`}>{p}</span>
}

export function RuleTag({ r, title }: { r: string; title?: string }) {
  return <span className={`rule-tag ${r}`} title={title}>{r}</span>
}

export function KeyView({ k }: { k: { who: string; what: string; aspect: string; intent: string; context: string } | string }) {
  const parts = typeof k === 'string' ? k.split('·') : [k.who, k.what, k.aspect, k.intent, k.context]
  const [who, what, aspect, intent, context] = parts
  const dim = (v: string, d: string) => (v === d ? 'dim' : '')
  return (
    <span className="key" title="slot key: who · what · aspect · intent · context">
      <span className={`k-who ${dim(who, 'self')}`}>{who}</span>
      <span className="k-what">{what}</span>
      <span className={dim(aspect, 'general')}>{aspect}</span>
      <span className={dim(intent, 'standing')}>{intent}</span>
      <span className={dim(context, 'any')}>{context}</span>
    </span>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><h2>{title}</h2>{children && <div className="small">{children}</div>}</div>
}

export function Loading({ what = 'Loading' }: { what?: string }) {
  return <div className="loading" role="status">{what}…</div>
}

export function ErrorBox({ error, onRetry }: { error: string | null; onRetry?: () => void }) {
  if (!error) return null
  return (
    <div className="err spread" role="alert">
      <span>{error}</span>
      {onRetry && <button type="button" className="btn small" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function PageHead({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  useEffect(() => { document.title = `${title} · OntoMem` }, [title])
  return (
    <div className="page-head">
      <div><h1>{title}</h1>{children && <p>{children}</p>}</div>
      {actions && <div className="row">{actions}</div>}
    </div>
  )
}

/** Preformatted text; focusable for the same reason as ScrollX. */
export function Code({ label, children }: { label: string; children: ReactNode }) {
  // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
  return <pre className="code" role="region" aria-label={label} tabIndex={0}>{children}</pre>
}

/** Wide content (tables) scrolls inside its own box; the box takes focus so the keyboard can scroll it. */
export function ScrollX({ label, children }: { label: string; children: ReactNode }) {
  // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
  return <div className="scroll-x" role="region" aria-label={label} tabIndex={0}>{children}</div>
}

export function Tabs<K extends string>({ id, label, tabs, value, onChange }: {
  id: string; label: string; tabs: readonly (readonly [K, string])[]; value: K; onChange: (k: K) => void
}) {
  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const i = tabs.findIndex(([k]) => k === value)
    const to = { ArrowRight: (i + 1) % tabs.length, ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    onChange(tabs[to][0])
    document.getElementById(`${id}-tab-${tabs[to][0]}`)?.focus()
  }
  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKey}>
      {tabs.map(([k, l]) => (
        <button key={k} type="button" role="tab" id={`${id}-tab-${k}`} aria-selected={value === k} aria-controls={`${id}-panel`}
          tabIndex={value === k ? 0 : -1} onClick={() => onChange(k)}>{l}</button>
      ))}
    </div>
  )
}

export function TabPanel({ id, value, children }: { id: string; value: string; children: ReactNode }) {
  return <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-tab-${value}`}>{children}</div>
}

/** Keeps one broken page (or a page file that failed to download) from blanking the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="panel" role="alert">
        <Empty title="This page could not be shown">
          <p>The connection may have dropped, or the app was updated while it was open.</p>
          <button type="button" className="btn primary" onClick={() => window.location.reload()}>Reload the page</button>
        </Empty>
      </div>
    )
  }
}

const ICON: Record<string, string> = {
  chat: 'M4 5h16v10H9l-5 4z',
  graph: 'M6 6a2 2 0 1 0 0 .01M18 6a2 2 0 1 0 0 .01M12 18a2 2 0 1 0 0 .01M7.5 7.5l3.5 9M16.5 7.5l-3.5 9M8 6h8',
  timeline: 'M4 7h9M4 12h14M4 17h6M17 5v4M20 10v4M12 15v4',
  compare: 'M4 5h7v14H4zM13 5h7v14h-7z',
  play: 'M7 5l11 7-11 7z',
  tree: 'M12 4v4M12 8H6v4M12 8h6v4M6 12v4M18 12v4M4 16h4M16 16h4M10 4h4',
  lab: 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3',
  data: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  menu: 'M4 6h16M4 12h16M4 18h16',
}

export function Icon({ name, size = 18 }: { name: keyof typeof ICON | string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON[name]} /></svg>
  )
}
