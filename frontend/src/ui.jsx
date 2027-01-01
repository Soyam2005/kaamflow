import { createContext, useCallback, useEffect, useRef, useState } from 'react'
import { Check, Clock, LoaderCircle, MessageCircle, TriangleAlert, X } from 'lucide-react'
import { STATUS, clock } from './format.js'

export const Me = createContext({}) // who is signed in, for the manager screens

export function Logo({ size = 32 }) {
  return <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M7 27V14a9 9 0 0 1 18 0v4" stroke="#FAF6EC" strokeWidth="5" strokeLinecap="round" /><circle cx="25" cy="25" r="4" fill="#3CC492" /></svg>
}

export function Button({ kind = 'primary', busy, children, className = '', ...rest }) {
  return <button className={`btn ${kind} ${className}`} disabled={busy || rest.disabled} {...rest}>{busy && <LoaderCircle size={18} className="spin" />}{children}</button>
}

const ICON = { waiting: Clock, checking: LoaderCircle, sending: LoaderCircle, asked: MessageCircle, refunded: Check, replaced: Check, rejected: X }
export function Badge({ status, label }) {
  const [tone, text] = STATUS[status]
  const I = ICON[status]
  return <span className={`badge ${tone}`}><I size={16} />{label || text}</span>
}

export function Art({ kind }) {
  const s = {
    kurta: <><path d="M28 14 16 20 8 46l8 3 5-14v33h30V35l5 14 8-3-8-26-12-6c-2 5-14 5-16 0Z" fill="#2F5C9E" /><path d="M36 18v50h15V35l5 14 8-3-8-26-12-6c-1 3-4 4-8 4Z" fill="#264C86" /><path d="M28 14c2 5 14 5 16 0M36 18v18" stroke="#FAF6EC" strokeWidth="2" /></>,
    sandal: <><path d="M22 14c8 0 10 9 9 20-1 9 1 30-8 30s-9-19-9-30c0-11 1-20 8-20ZM50 14c7 0 8 9 8 20 0 11 0 30-9 30s-7-21-8-30c-1-11 1-20 9-20Z" fill="#9A5B2C" /><path d="M14 34c5-7 12-7 17 0M41 34c5-7 12-7 17 0" stroke="#5E3415" strokeWidth="5" /></>,
    saree: <><path d="M16 16h40v48H16z" fill="#8C1F33" /><path d="M36 16h20v48H36z" fill="#761629" /><path d="M16 56h40v5H16zM50 16h6v48h-6z" fill="#D9A441" /></>,
    scarf: <><path d="M18 14h20v46H18z" fill="#0A7A57" /><path d="M34 20h20v46H34z" fill="#075E43" /><path d="M22 22h12M22 30h12M22 38h12M38 30h12M38 38h12M38 46h12" stroke="#DCEFE5" strokeWidth="2" strokeDasharray="3 3" /></>,
  }
  return <svg className="art" viewBox="0 0 72 80" fill="none" aria-hidden="true"><rect width="72" height="80" rx="8" fill="#F1EADB" />{s[kind] || s.kurta}</svg>
}

// One set of steps drives the manager's line and the customer's line.
export function steps(r, customer) {
  const at = k => r.events.find(e => e.step === k)?.at
  const closed = !!r.closed_at, bad = r.status === 'rejected'
  const manager = r.needed_manager || ['waiting', 'asked'].includes(r.status)
  const list = [
    ['read', ['We read your message', 'Reading your message', 'Read your message'], 'Request read'],
    ['order', ['We checked your order', 'Checking your order', 'Check your order'], 'Order checked'],
    ['rules', ['We checked our refund rules', 'Checking our refund rules', 'Check our refund rules'], 'Rules matched'],
    manager && ['decided', ['A manager checked it', 'A manager is checking', 'A manager checks it'], r.decision ? 'You decided' : 'You decide'],
    ['paid', bad ? ['Closed, no refund'] : r.wants === 'replacement' ? ['Replacement arranged', 'Arranging your replacement', 'Arrange your replacement'] : ['Money sent to your UPI', 'Sending money to your UPI', 'Send money to your UPI'], bad ? 'Closed, no refund' : r.wants === 'replacement' ? 'Replacement sent' : 'Refund sent'],
    !customer && ['told', [], 'Customer told'],
  ].filter(Boolean)
  let current = false
  return list.map(([key, said, plain]) => {
    const done = closed || !!at(key)
    const state = done ? (bad && key === 'paid' ? 'stopped' : 'done') : current ? 'next' : 'current'
    if (!done) current = true
    const label = customer ? said[done ? 0 : state === 'current' ? 1 : 2] || said[0] : plain
    return { key, label, state, at: at(key) }
  })
}

const NODE = { done: Check, current: Clock, stopped: X }
export function Node({ state }) {
  const I = NODE[state]
  return <span className={`node ${state}`}>{I && <I size={18} />}</span>
}

export function Journey({ r }) {
  return <ol className="journey" aria-label="Refund progress">{steps(r).map(s => <li key={s.key} className={s.state} aria-current={s.state === 'current' ? 'step' : undefined}>
    <div className="track"><i /><Node state={s.state} /><i /></div><b>{s.label}</b><small>{s.at ? clock(s.at) : s.state === 'current' ? 'Now' : s.state === 'next' ? 'Next' : 'Done'}</small></li>)}</ol>
}

export function Dialog({ title, children, onClose }) {
  const ref = useRef()
  useEffect(() => { ref.current.showModal() }, [])
  return <dialog ref={ref} onClose={onClose} onClick={e => e.target === ref.current && ref.current.close()} aria-label={title}><div className="dialog"><h2>{title}</h2>{children}</div></dialog>
}

export function Failed({ error, retry }) {
  return <div className="state"><TriangleAlert size={32} color="var(--brick)" /><h3>This did not load</h3><p>{error.message}</p><Button kind="secondary" onClick={retry}>Try again</Button></div>
}
export const Loading = ({ rows = 5 }) => <div className="skeleton" role="status" aria-label="Loading">{Array.from({ length: rows }, (_, i) => <i key={i} style={{ width: `${90 - (i * 23) % 50}%` }} />)}</div>

// Loads now, then again every few seconds. Old data stays on screen while it does.
export function useLive(load, every, deps) {
  const [s, set] = useState({ data: null, error: null })
  const fn = useRef(load); fn.current = load
  const turn = useRef(0)
  const again = useCallback(async () => {
    const t = ++turn.current
    try { const data = await fn.current(); if (t === turn.current) set({ data, error: null }) }
    catch (error) { if (t === turn.current) set(o => ({ data: o.data, error })) }
  }, [])
  useEffect(() => {
    again()
    const id = every && setInterval(() => document.hidden || again(), every)
    return () => { clearInterval(id); turn.current++ }
  }, deps)
  return { ...s, again, set: data => { turn.current++; set({ data, error: null }) } }
}
