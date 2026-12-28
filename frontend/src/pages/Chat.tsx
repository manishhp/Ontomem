import { Fragment, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { api, fmtDateTime, type Answer, type Clarification, type Trace } from '../api'
import { useAuth, type Msg } from '../auth'
import { revealWhenStacked, scrollMode, useApi } from '../hooks'
import PipelineRail from '../components/PipelineRail'
import AnswerView from '../components/AnswerView'
import { Empty, ErrorBox, PageHead } from '../ui'

const DEMO_STEPS = [
  { label: '1 · Remember', text: 'I love spicy food.', result: 'A new preference is added to memory.' },
  { label: '2 · Revise', text: "Spicy food doesn't agree with me any more.", result: 'The new value replaces the old one; the old value stays in history.' },
  { label: '3 · Ask', text: 'Any dinner ideas?', result: 'Suggestions use your current memory, with reasons and avoided options.' },
]

let lastId = 0
const nextId = () => ++lastId

export default function Chat() {
  const { chat, updateChat } = useAuth()
  const { session, msgs, selectedId } = chat
  const selected = msgs.find(m => m.id === selectedId) ?? null
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [when, setWhen] = useState('')
  const [answering, setAnswering] = useState(false)
  const [exampleLoaded, setExampleLoaded] = useState(false)
  const questions = useApi<Clarification[]>('/api/clarifications')
  const pending = questions.data ?? []
  const logRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const resultRef = useRef<HTMLElement>(null)

  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: scrollMode() }) }, [msgs.length, pending.length])
  useLayoutEffect(() => {  // the box grows with its text, up to its CSS max-height
    const el = inputRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight + 2}px`
  }, [text])

  async function send(raw: string) {
    const t = raw.trim()
    if (!t || busy) return
    setBusy(true)
    setError(null)
    setExampleLoaded(false)
    // The API works in local wall-clock time without a zone, which is exactly what datetime-local gives.
    const ts = when ? (when.length === 16 ? `${when}:00` : when) : undefined
    const mine: Msg = { id: nextId(), who: 'me', text: t, ts: ts ?? new Date().toISOString(), dated: !!ts }
    updateChat(session, c => ({ msgs: [...c.msgs, mine] }))
    setText('')
    try {
      const r = await api<{ trace: Trace; answer: Answer | null; reply: string }>('/api/chat', { method: 'POST', body: { text: t, ts } })
      const bot: Msg = { id: nextId(), who: 'bot', text: r.reply, ts: mine.ts, trace: r.trace, answer: r.answer ?? undefined }
      updateChat(session, c => ({ msgs: [...c.msgs, bot], selectedId: bot.id }))
      questions.setData(r.trace.clarifications)
    } catch (e: any) {
      // Nothing was answered: take the message back out of the log and return it to the box for another try.
      updateChat(session, c => ({ msgs: c.msgs.filter(m => m.id !== mine.id) }))
      setText(now => now || t)
      setError(`Your message was not sent. ${e.message}`)
    } finally {
      setBusy(false)
    }
  }

  async function answer(c: Clarification, keep: boolean) {
    if (answering) return
    setAnswering(true)
    setError(null)
    try {
      const r = await api<{ clarifications: Clarification[] }>(`/api/clarifications/${encodeURIComponent(c.node_id)}`, { method: 'POST', body: { keep_exception: keep } })
      questions.setData(r.clarifications)
      updateChat(session, l => ({ msgs: [...l.msgs, { id: nextId(), who: 'bot', ts: new Date().toISOString(),
        text: keep ? 'Thanks - I’ll keep that exception.' : 'Got it - I’ve updated that preference.' }] }))
    } catch (e: any) {
      setError(`Your answer was not saved. ${e.message}`)
    } finally {
      setAnswering(false)
    }
  }

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // isComposing: Enter is confirming a character in an input method (Japanese, Hindi, …), not sending
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text) }
  }

  return (
    <>
      <PageHead title="Chat">Try the three steps below: add a preference, change it, then ask for a recommendation. OntoMem shows what it stored and how that memory shaped its answer.</PageHead>
      <div className="grid-chat">
        <section className="panel flush chat" aria-label="Conversation">
          {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
          <div className="log" ref={logRef} role="log" aria-label="Messages" tabIndex={0}>
            {msgs.length === 0 && (
              <Empty title="Your input drives the demo">
                Type any preference or question below, or choose a guided example to load it into the message box. Press Send to see the result.
              </Empty>
            )}
            {msgs.map(m => (
              <div key={m.id} className={`bubble ${m.who}`}>
                {m.who === 'bot' && <strong className="message-label">Assistant result</strong>}
                <Bold text={m.text} />
                {(m.trace || m.answer) && (
                  <div><button className="trace-link" aria-pressed={selectedId === m.id}
                    onClick={() => { updateChat(session, () => ({ selectedId: m.id })); revealWhenStacked(resultRef.current) }}>
                    {selectedId === m.id ? 'Showing details' : 'Show details'}</button></div>
                )}
                {m.dated && <span className="ts">{fmtDateTime(m.ts)}</span>}
              </div>
            ))}
            {busy && <div className="bubble bot muted">Thinking…</div>}
            {pending.map(c => (
              <div key={c.node_id} className="clarify" role="group" aria-label="The assistant needs to check something">
                <p>{c.question}</p>
                <div className="row">
                  <button className="btn" disabled={answering} onClick={() => answer(c, false)}>{c.drop_label}</button>
                  <button className="btn" disabled={answering} onClick={() => answer(c, true)}>{c.keep_label}</button>
                </div>
              </div>
            ))}
          </div>
          <div className={`demo-guide ${msgs.length ? 'compact' : ''}`} role="group" aria-label="Guided demo steps">
            <div className="demo-guide-head"><strong>Guided demo</strong><span className="tiny muted">Choose a step to load its input</span></div>
            {DEMO_STEPS.map(step => (
              <button key={step.label} className="demo-step" type="button" disabled={busy} title={msgs.length ? `“${step.text}”` : undefined}
                onClick={() => { setText(step.text); setExampleLoaded(true); inputRef.current?.focus() }}>
                <span className="demo-step-title">{step.label}</span>
                {!msgs.length && <><span className="demo-step-text">“{step.text}”</span><span className="demo-step-result">Expected: {step.result}</span></>}
              </button>
            ))}
          </div>
          {error && <div className="chat-error"><ErrorBox error={error} /></div>}
          <form className="composer" onSubmit={(e: FormEvent) => { e.preventDefault(); send(text) }}>
            <div className="composer-row">
              <textarea ref={inputRef} className="input" rows={1} maxLength={2000} value={text} onKeyDown={onKey}
                onChange={e => { setText(e.target.value); setExampleLoaded(false) }}
                placeholder="A preference or a question" aria-label="Message" aria-describedby="composer-hint" />
              <button className="btn primary" disabled={busy || !text.trim()}>{busy ? 'Sending…' : 'Send'}</button>
            </div>
            <span id="composer-hint" className="tiny muted" role="status">{exampleLoaded ? 'Example loaded. Press Send to run it.' : 'Type a preference to remember, or a question to answer.'}</span>
            <div className="row tiny muted">
              <label htmlFor="msg-date">Message date</label>
              <input id="msg-date" type="datetime-local" className="input date" value={when} onChange={e => setWhen(e.target.value)} />
              {when && <button type="button" className="btn quiet tiny" onClick={() => setWhen('')}>Use now</button>}
            </div>
          </form>
        </section>
        <section className="stack" aria-label="What happened" ref={resultRef}>
          <div className="panel">
            <div className="spread" style={{ marginBottom: 10 }}>
              <h2>{selected?.answer ? 'Recommendation result' : 'Memory update result'}</h2>
              {selected?.trace && <span className="small muted">“{selected.trace.text}”</span>}
            </div>
            <p className="small muted result-hint">{selected?.answer ? 'The assistant used the relevant stored preferences to rank suggestions and explain exclusions.' : 'This shows the preference OntoMem extracted, the rule it applied, and what happened to the stored memory.'}</p>
            <PipelineRail key={selectedId} trace={selected?.trace ?? null} />
          </div>
          {selected?.answer && (
            <div className="panel">
              <h2 style={{ marginBottom: 10 }}>What the answer used</h2>
              <AnswerView key={selectedId} a={selected.answer} />
            </div>
          )}
        </section>
      </div>
    </>
  )
}

/** Shows **bold** parts of a reply as bold; everything else stays plain text. */
function Bold({ text }: { text: string }) {
  return <>{text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>))}</>
}
