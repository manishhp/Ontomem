import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { TOKEN_KEY, api, getToken, setToken, type ApiError } from './api'
import { Ctx, type Account, type AuthCtx, type ChatLog } from './auth'
import { Empty, ErrorBoundary, Icon, Loading } from './ui'
import Login from './pages/Login'
import Chat from './pages/Chat'
// Pages other than chat load on first visit: the graph (Cytoscape) and charts (Recharts) are most of the bundle.
const MemoryGraph = lazy(() => import('./pages/MemoryGraph'))
const Timeline = lazy(() => import('./pages/Timeline'))
const Compare = lazy(() => import('./pages/Compare'))
const Scenarios = lazy(() => import('./pages/Scenarios'))
const Ontology = lazy(() => import('./pages/Ontology'))
const Evaluation = lazy(() => import('./pages/Evaluation'))
const DataPage = lazy(() => import('./pages/DataPage'))

const NAV = [
  { group: 'Use it' },
  { to: '/chat', label: 'Chat', icon: 'chat' },
  { to: '/memory', label: 'Memory graph', icon: 'graph' },
  { to: '/timeline', label: 'Slot timeline', icon: 'timeline' },
  { group: 'Understand it' },
  { to: '/scenarios', label: 'Scenarios', icon: 'play' },
  { to: '/compare', label: 'Compare', icon: 'compare' },
  { to: '/ontology', label: 'Ontology', icon: 'tree' },
  { group: 'Measure it' },
  { to: '/evaluation', label: 'Evaluation lab', icon: 'lab' },
  { to: '/data', label: 'Data & privacy', icon: 'data' },
] as const

export default function App() {
  const [account, setAccount] = useState<Account | null>(null)
  const [status, setStatus] = useState<'checking' | 'offline' | 'ready'>(() => (getToken() ? 'checking' : 'ready'))
  const [notice, setNotice] = useState<string | null>(null)
  const [chat, setChat] = useState<ChatLog>({ session: 0, msgs: [], selectedId: null })

  const resetChat = useCallback(() => setChat(c => ({ session: c.session + 1, msgs: [], selectedId: null })), [])
  const updateChat = useCallback<AuthCtx['updateChat']>((session, change) =>
    setChat(c => (c.session === session ? { ...c, ...change(c) } : c)), [])

  const loadAccount = useCallback(() => {
    const tok = getToken()
    api<Account>('/api/auth/me').then(
      a => { if (getToken() === tok) { setAccount(a); setStatus('ready') } },
      // Only a rejected token ends the session (api() has cleared it). A server that is down must not sign anyone out.
      (e: ApiError) => setStatus(e.status === 401 ? 'ready' : 'offline'),
    )
  }, [])

  useEffect(() => {
    const onLogout = () => { setAccount(null); resetChat(); setNotice('Your session has ended. Please sign in again.') }
    // Another tab signed in or out: follow it, so this tab never writes to a different account than the one it shows.
    const onStorage = (e: StorageEvent) => {
      if (e.key !== TOKEN_KEY && e.key !== null) return
      resetChat()
      setAccount(null)
      if (getToken()) { setStatus('checking'); loadAccount() } else setStatus('ready')
    }
    window.addEventListener('ontomem:logout', onLogout)
    window.addEventListener('storage', onStorage)
    if (getToken()) loadAccount()
    return () => {
      window.removeEventListener('ontomem:logout', onLogout)
      window.removeEventListener('storage', onStorage)
    }
  }, [loadAccount, resetChat])

  const ctx: AuthCtx = {
    account, notice, chat, updateChat, resetChat,
    signIn: (t, a) => { setToken(t); resetChat(); setNotice(null); setAccount(a) },
    signOut: () => { setToken(null); resetChat(); setNotice(null); setAccount(null); setStatus('ready') },
  }

  if (status === 'checking') return <main className="center"><Loading what="Opening your memory" /></main>
  if (status === 'offline') {
    return (
      <main className="center">
        <Empty title="Can’t reach the server">
          <p>You are still signed in. Check that the OntoMem server is running, then try again.</p>
          <div className="row" style={{ justifyContent: 'center' }}>
            <button className="btn primary" onClick={() => { setStatus('checking'); loadAccount() }}>Try again</button>
            <button className="btn" onClick={ctx.signOut}>Sign out</button>
          </div>
        </Empty>
      </main>
    )
  }
  return <Ctx.Provider value={ctx}>{account ? <Shell account={account} signOut={ctx.signOut} /> : <Login />}</Ctx.Provider>
}

function Shell({ account, signOut }: { account: Account; signOut: () => void }) {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const side = useRef<HTMLElement>(null)
  const main = useRef<HTMLElement>(null)
  const menuBtn = useRef<HTMLButtonElement>(null)
  const shownPath = useRef(pathname)

  // A new page starts at its top, with focus on its content (so screen readers and Tab continue from there).
  useEffect(() => {
    if (shownPath.current === pathname) return
    shownPath.current = pathname
    window.scrollTo(0, 0)
    main.current?.focus({ preventScroll: true })
  }, [pathname])

  // The slide-in menu (narrow screens only)
  useEffect(() => {
    if (!open) return
    side.current?.querySelector<HTMLElement>('a')?.focus()
    const wide = window.matchMedia('(min-width: 901px)')
    const close = () => setOpen(false)
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); menuBtn.current?.focus() } }
    wide.addEventListener('change', close)
    window.addEventListener('keydown', onKey)
    return () => { wide.removeEventListener('change', close); window.removeEventListener('keydown', onKey) }
  }, [open])

  const closeMenu = () => setOpen(false)
  return (
    <div className="shell">
      <a className="skip" href="#main" onClick={e => { e.preventDefault(); main.current?.focus() }}>Skip to content</a>
      <aside id="side" ref={side} className={`side ${open ? 'open' : ''}`} aria-label="Main navigation">
        <NavLink to="/chat" className="brand" onClick={closeMenu}>
          <img src="/favicon.svg" width="30" height="30" alt="" />
          <span>OntoMem<small>preference memory</small></span>
        </NavLink>
        <nav className="nav" aria-label="Pages">
          {NAV.map((n, i) => 'group' in n
            ? <div key={i} className="group">{n.group}</div>
            : <NavLink key={n.to} to={n.to} onClick={closeMenu}><Icon name={n.icon} />{n.label}</NavLink>)}
        </nav>
        <div className="who">
          <strong>{account.display_name}</strong>
          @{account.username}{account.is_demo ? ' · demo' : ''}
          <div><button onClick={signOut}>Sign out</button></div>
        </div>
      </aside>
      {open && <div className="backdrop" onClick={closeMenu} aria-hidden="true" />}
      <main className="main" id="main" ref={main} tabIndex={-1} inert={open}>
        <button ref={menuBtn} className="btn menu-btn" onClick={() => setOpen(true)} aria-expanded={open} aria-controls="side"
          aria-label="Open navigation"><Icon name="menu" /> Menu</button>
        <ErrorBoundary key={pathname}>
          <Suspense fallback={<Loading />}>
            <Routes>
              <Route path="/chat" element={<Chat />} />
              <Route path="/memory" element={<MemoryGraph />} />
              <Route path="/timeline" element={<Timeline />} />
              <Route path="/scenarios" element={<Scenarios />} />
              <Route path="/compare" element={<Compare />} />
              <Route path="/ontology" element={<Ontology />} />
              <Route path="/evaluation" element={<Evaluation />} />
              <Route path="/data" element={<DataPage />} />
              <Route path="*" element={<Navigate to="/chat" replace />} />
            </Routes>
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  )
}
