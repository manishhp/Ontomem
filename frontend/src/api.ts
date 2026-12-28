// Thin client for the OntoMem API. The token lives in localStorage (wrapped: storage can be unavailable).

export type Polarity = 'likes' | 'dislikes' | 'avoids' | 'neutral'

export interface SlotKey { who: string; what: string; aspect: string; intent: string; context: string }

export interface PrefNode {
  id: string
  key: SlotKey
  key_str: string
  label: string
  path: string[]
  polarity: Polarity
  strength: number
  confidence: number
  reason: string
  surface: string
  source_text: string
  stated_at: string
  valid_from: string
  valid_to: string | null
  status: 'active' | 'retired'
  superseded_by: string | null
  supersedes: string | null
  evidence: string[]
  created_by_rule: string
  rule_name: string
  needs_confirmation: boolean
  mapped: boolean
  relations?: { exception_to: string[]; refines: string[] }
}

export interface Firing { rule: string; message: string; nodes: string[] }

export interface Candidate {
  raw: Record<string, any>
  mapping: { surface: string; concept: string; label: string; path: string[]; method: string; score: number; matched: string }
  validation: { conforms: boolean; validator: string; violations: { field: string; message: string; value: any }[] }
  repairs: { attempt: number; candidate: any; validation: any }[]
  accepted: boolean
  key: string | null
  outcome: { decision: string; node_id: string; key: string; retired: string | null; firings: Firing[]; flagged: string[] } | null
  node: any
}

export interface Trace {
  user_id: string; text: string; ts: string; turn_id: string; extractor: string
  candidates: Candidate[]
  clarifications: Clarification[]
  timings_ms: Record<string, number>
}

export interface Clarification { node_id: string; broader_id: string; question: string; keep_label: string; drop_label: string }

export interface Recommendation {
  item: { id: string; name: string; domain: string; concepts: string[]; description: string; price: string }
  score: number
  vetoed: boolean
  reasons: string[]
  proof: any
  counterfactual: any
}

export interface Answer {
  query: any
  memory_block: { block: string; items: any[]; used_tokens: number; budget_tokens: number; candidates: number; dropped: string[] }
  recommendations: Recommendation[]
  excluded: { item: any; reasons: string[] }[]
  excluded_count: number
  clarifications: Clarification[]
  reply: string
  latency_ms: number
}

export const TOKEN_KEY = 'ontomem.token'

export function getToken(): string | null {
  try { return localStorage.getItem(TOKEN_KEY) } catch { return null }
}
export function setToken(t: string | null) {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t)
    else localStorage.removeItem(TOKEN_KEY)
  } catch { /* storage unavailable */ }
}

/** `status` is 0 when the server could not be reached at all. */
export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

/** Turn an error body into a sentence. FastAPI sends a string, or a list of field errors for a 422. */
function errorMessage(status: number, body: any): string {
  const d = body?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d) && d.length) {
    return d.map((x: any) => {
      const field = (x.loc ?? []).filter((l: any) => typeof l === 'string' && l !== 'body' && l !== 'query').pop()
      return field ? `${String(field).replace(/_/g, ' ')}: ${x.msg}` : x.msg
    }).join('. ')
  }
  return status >= 500 ? `The server had a problem (error ${status}). Please try again.` : `The request failed (error ${status}).`
}

interface ApiOptions { method?: string; body?: any; params?: Record<string, any>; signal?: AbortSignal }

export async function api<T = any>(path: string, opts: ApiOptions = {}): Promise<T> {
  const url = new URL(path, window.location.origin)
  for (const [k, v] of Object.entries(opts.params ?? {})) if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v))
  const headers: Record<string, string> = {}
  const tok = getToken()
  if (tok) headers.Authorization = `Bearer ${tok}`
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  let res: Response
  try {
    res = await fetch(url, { method: opts.method ?? 'GET', headers, signal: opts.signal, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined })
  } catch (e) {
    if (opts.signal?.aborted) throw e
    throw new ApiError(0, 'Can’t reach the server. Check that it is running, then try again.')
  }
  // The session ended, unless this is a wrong password or an answer to a token that has since been replaced.
  if (res.status === 401 && path !== '/api/auth/login' && getToken() === tok) {
    setToken(null)
    window.dispatchEvent(new Event('ontomem:logout'))
  }
  if (!res.ok) throw new ApiError(res.status, errorMessage(res.status, await res.json().catch(() => null)))
  const ct = res.headers.get('content-type') ?? ''
  return (ct.includes('json') ? res.json() : res.text()) as Promise<T>
}

export const fmtDate = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : ''
export const fmtDateTime = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : ''
export const pct = (x: number | null | undefined, d = 1) => (x === null || x === undefined ? '–' : `${(100 * x).toFixed(d)}%`)
/** plural(1, 'option') → "1 option"; plural(3, 'option') → "3 options" */
export const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? '' : 's'}`
