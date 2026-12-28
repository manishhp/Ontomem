import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'

interface Loaded<T> { key: string | null; tick: number; data: T | null; error: string | null }

/** GET `path`. Only the newest request may set the result, so a slow old answer never replaces a newer one. */
export function useApi<T>(path: string | null, params?: Record<string, any>) {
  const key = path ? `${path} ${JSON.stringify(params ?? {})}` : null
  const [tick, setTick] = useState(0)
  const [state, setState] = useState<Loaded<T>>({ key: null, tick: 0, data: null, error: null })
  const newest = useRef(0)

  useEffect(() => {
    if (!path) return
    const ctl = new AbortController()
    const id = ++newest.current
    let live = true
    const current = () => live && id === newest.current
    api<T>(path, { params, signal: ctl.signal }).then(
      data => { if (current()) setState({ key, tick, data, error: null }) },
      e => { if (current()) setState({ key, tick, data: null, error: e.message }) },
    )
    return () => { live = false; ctl.abort() }
    // `key` stands for path + params
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick])

  const settled = state.key === key && state.tick === tick
  const reload = useCallback(() => setTick(t => t + 1), [])
  const setData = (data: T) => { newest.current++; setState({ key, tick, data, error: null }) }
  return { data: path ? state.data : null, error: settled ? state.error : null, loading: !!path && !settled, reload, setData }
}

export function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return v
}

export const scrollMode = (): ScrollBehavior =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'

/** On narrow screens the columns stack, so a result can appear off-screen: bring it into view. */
export function revealWhenStacked(el: HTMLElement | null) {
  if (el && window.matchMedia('(max-width: 1100px)').matches) {
    requestAnimationFrame(() => el.scrollIntoView({ behavior: scrollMode(), block: 'start' }))
  }
}
