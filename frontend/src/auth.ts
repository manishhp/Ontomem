import { createContext, useContext } from 'react'
import type { Answer, Trace } from './api'

export interface Account { id: string; username: string; display_name: string; is_demo: number; is_admin?: boolean }

export interface Msg { id: number; who: 'me' | 'bot'; text: string; ts: string; dated?: boolean; trace?: Trace; answer?: Answer }

/** The conversation on screen. It lives above the pages, so visiting another page does not lose it.
 *  `session` changes on sign-in, sign-out and erasure: a reply to an older session is dropped. */
export interface ChatLog { session: number; msgs: Msg[]; selectedId: number | null }

export interface AuthCtx {
  account: Account | null
  notice: string | null
  signIn: (token: string, a: Account) => void
  signOut: () => void
  chat: ChatLog
  updateChat: (session: number, change: (c: ChatLog) => Partial<ChatLog>) => void
  resetChat: () => void
}

export const Ctx = createContext<AuthCtx>({
  account: null, notice: null, signIn: () => {}, signOut: () => {},
  chat: { session: 0, msgs: [], selectedId: null }, updateChat: () => {}, resetChat: () => {},
})
export const useAuth = () => useContext(Ctx)
