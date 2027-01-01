import { useContext, useDeferredValue, useEffect, useState } from 'react'
import { ArrowLeft, Check, ChevronRight, CircleHelp, Clock, Eye, LayoutDashboard, RefreshCw, Search, ShieldCheck, TriangleAlert, Wallet, X } from 'lucide-react'
import { api } from './api.js'
import { Badge, Button, Dialog, Failed, Journey, Loading, Me, useLive } from './ui.jsx'
import { REASON, clock, day, first, mins, now, rupees, span, when } from './format.js'

// ---------- approvals

export function Approvals({ id, go, toast, peek }) {
  const list = useLive(() => api('/requests?status=waiting&limit=100'), 4000, [])
  const [q, setQ] = useState('')
  const [only, setOnly] = useState('all')
  const items = list.data?.items || []
  const tests = { all: () => true, high: r => r.amount > 3000, unclear: r => r.call !== 'approve' }
  const shown = items.filter(r => tests[only](r) && `${r.customer} KF-${r.id} OD-${r.order_id}`.toLowerCase().includes(q.trim().toLowerCase()))
  // On a wide screen something is always open. On a phone the list comes first.
  const [auto, setAuto] = useState(null)
  useEffect(() => { if (!id && !auto && items.length) setAuto(items[0].id) }, [items, id, auto])
  const open = id || auto
  const next = items.find(r => r.id !== open)

  return <div className={`approvals ${id ? 'opened' : ''}`}>
    <section className="queue" aria-label="Waiting requests">
      <header>
        <h1>{items.length === 1 ? '1 decision waiting' : `${items.length} decisions waiting`}</h1>
        <p>{items.length ? `${rupees(items.reduce((n, r) => n + r.amount, 0))} in total, most urgent first` : 'You are up to date'}</p>
        <label className="field"><Search size={18} /><input id="queue-search" value={q} onChange={e => setQ(e.target.value)} placeholder="Name, order or request" aria-label="Search waiting requests" /></label>
        <div className="chips">{[['all', `All ${items.length}`], ['high', 'Above ₹3,000'], ['unclear', 'Unclear']].map(([k, l]) => <button key={k} className="chip" aria-pressed={only === k} onClick={() => setOnly(k)}>{l}</button>)}</div>
      </header>
      {list.error && !list.data ? <Failed error={list.error} retry={list.again} /> : !list.data ? <Loading /> :
        shown.length ? shown.map(r => <QueueItem key={r.id} r={r} on={r.id === open} onClick={() => go(`approvals-${r.id}`)} />) :
          <div className="state">{items.length ? <><Search size={28} /><h3>Nothing matches</h3><p>Try another name or clear the filter.</p><Button kind="secondary" onClick={() => { setQ(''); setOnly('all') }}>Show all</Button></> :
            <><Check size={32} color="var(--emerald)" /><h3>All decisions are done</h3><p>New requests that need you will appear here.</p><Button kind="secondary" onClick={() => go('requests')}>See all requests</Button></>}</div>}
    </section>
    <section className="case-pane">{open && <Case key={open} id={open} toast={toast} changed={list.again} back={() => go('approvals')} next={next && (() => go(`approvals-${next.id}`))} peek={peek} />}</section>
  </div>
}

const CALL = { approve: ['emerald-text', 'Suggest approve'], check: ['amber-text', 'Check first'], reject: ['amber-text', 'Outside rules'] }
function QueueItem({ r, on, onClick }) {
  const left = r.due_at - now()
  return <button className="queue-item" aria-current={on} onClick={onClick}>
    <span><b>{r.customer}</b><b>{rupees(r.amount)}</b></span>
    <span>{REASON[r.reason]}</span>
    <small><em className={CALL[r.call]?.[0]}>{CALL[r.call]?.[1]}</em><em className={left < 900 ? 'amber-text' : ''}>{left > 0 ? `${mins(left)} left` : `Late by ${mins(-left)}`}</em></small>
    <i className="meter"><i style={{ width: `${Math.min(100, Math.max(3, 100 - left / 18))}%` }} /></i>
  </button>
}

export function Case({ id, toast, changed, back, next, peek, wide }) {
  const [moving, setMoving] = useState(false)
  const req = useLive(() => api(`/requests/${id}`), moving ? 800 : 4000, [id, moving])
  const [ask, setAsk] = useState(null)
  const r = req.data
  useEffect(() => { if (r) setMoving(['checking', 'sending'].includes(r.status)) }, [r?.status])
  if (!r) return <div className="case">{req.error ? <Failed error={req.error} retry={req.again} /> : <Loading rows={8} />}</div>
  const name = first(r.person.name)
  const act = async (action, note) => {
    const was = r.status
    const out = await api(`/requests/${id}/decision`, { action, note })
    req.set(out); setAsk(null); changed?.()
    toast(action === 'ask' ? `Question sent to ${name}` : action === 'reject' ? `${name} will see your reason` : r.wants === 'replacement' ? `Replacement approved for ${name}` : `Sending ${rupees(r.amount)} to ${name}`)
    return was
  }
  return <article className="case">
    <button className={`back ${wide ? 'always' : ''}`} onClick={back}><ArrowLeft size={18} />{wide ? 'All requests' : 'Waiting requests'}</button>
    <Decision r={r} name={name} open={setAsk} next={next} peek={peek} />
    <div className="card journey-card"><Journey r={r} /></div>
    <div className="columns">
      <div>
        <section className="card"><h4>{name} wrote</h4><p className="quote">{r.message}</p><Reading r={r} name={name} save={out => { req.set(out); changed?.(); toast('Changed. KaamFlow will learn from this') }} />
          {r.photo && <img className="photo" src={r.photo} alt={`Photo from ${name}`} />}</section>
        {r.evidence?.pair?.length > 0 && <section className="card"><h3>{r.evidence.title}</h3><div className="pair">{r.evidence.pair.map(([a, b, c], i) => <div key={a} className={i && r.evidence.proof === 'yes' ? 'wrong' : ''}><strong className={b.length > 4 ? 'long' : ''}>{b}</strong><span><b>{a}</b><small>{c}</small></span></div>)}</div></section>}
        <section className="card"><h3>What happened</h3>{r.events.length ? <ul className="log">{r.events.map(e => <li key={e.step}><time>{clock(e.at, true)}</time><span>{e.text}</span></li>)}</ul> : <p className="muted">This is an older sample request, so it has no step log.</p>}</section>
      </div>
      <div>
        {r.checks && <section className="card"><h3>Refund rules</h3><ul className="checks">{r.checks.map(c => <li key={c.label}>{c.ok ? <Check size={18} color="var(--emerald)" /> : <TriangleAlert size={18} color="var(--amber)" />}<span>{c.label}</span><b className={c.ok ? 'emerald-text' : 'amber-text'}>{c.value}</b></li>)}</ul></section>}
        <section className="card"><h3>Order and customer</h3><dl>{[['Item', r.order.item], ['Delivered', day(r.order.delivered_at)], ['Refund to', `UPI ending ${r.person.upi_last4}`], ['Customer since', new Date(r.person.since * 1000).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })], ['Past orders', r.person.past_orders], ['Past refunds', r.person.past_refunds]].map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl>
          {peek && r.sample && <button className="link" onClick={() => peek(r.id)}>See what {name} sees<ChevronRight size={18} /></button>}</section>
      </div>
    </div>
    {ask && <Ask kind={ask} r={r} name={name} act={act} close={() => setAsk(null)} />}
  </article>
}

const ViewOnly = () => <p className="viewonly"><Eye size={18} />You are looking around. Only the shop's manager can decide.</p>

function Reading({ r, name, save }) {
  const { view } = useContext(Me)
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  const g = r.reading
  if (!g) return null
  const pick = async reason => {
    try { save(await api(`/requests/${r.id}/reason`, { reason }, 'PUT')); setOpen(false) } catch (x) { setError(x.message) }
  }
  const text = g.corrected ? `You marked this as: ${REASON[g.corrected]}` : g.sure == null ? r.english : `KaamFlow read this as: ${REASON[g.reason]}, ${Math.round(g.sure * 100)}% sure`
  return <div className="reading"><p>{text}</p>{['waiting', 'asked'].includes(r.status) && !r.decision && !view && <button className="link" onClick={() => setOpen(true)}>Change</button>}
    {open && <Dialog title="What is this really about?" onClose={() => setOpen(false)}><p>KaamFlow will check {name}'s order again, and learn from your answer.</p>
      <div className="reasons">{Object.entries(REASON).map(([k, l]) => <Button key={k} kind="secondary" aria-pressed={r.reason === k} onClick={() => pick(k)}>{l}{r.reason === k && <Check size={18} />}</Button>)}</div>{error && <p className="error" role="alert">{error}</p>}</Dialog>}</div>
}

function Decision({ r, name, open, next, peek }) {
  const { view } = useContext(Me)
  const waiting = r.status === 'waiting', call = r.advice?.call
  const buy = r.wants === 'replacement' ? 'Approve replacement' : `Approve ${rupees(r.amount)} refund`
  const main = { approve: ['approve', buy], check: ['ask', `Ask ${name} a question`], reject: ['reject', 'Reject request'] }[call] || ['approve', buy]
  const rest = [['approve', buy], ['ask', `Ask ${name}`], ['reject', 'Reject']].filter(x => x[0] !== main[0])
  const done = {
    checking: ['Checking now', 'KaamFlow is reading the message and checking the order.'],
    sending: r.decision === 'reject' ? ['Closing the request', `${name} will see your reason.`] : ['Sending the money', 'This takes a moment. It will only ever be sent once.'],
    asked: [`Waiting for ${name}`, r.events.findLast(e => e.step.startsWith('ask'))?.text],
    refunded: [`${rupees(r.amount)} sent`, `It went to ${name}'s UPI account ending ${r.person.upi_last4}.`],
    replaced: ['Replacement arranged', `${name} has been told.`],
    rejected: ['Closed without a refund', r.note || `${name} has been told.`],
  }[r.status]
  return <section className="decision">
    <div><small>KF-{r.id}, order OD-{r.order_id}</small><strong className="amount">{rupees(r.amount)}</strong><h2>{r.wants === 'replacement' ? 'replacement for' : 'back to'} {r.person.name}</h2>{waiting && <p>{r.advice?.need}</p>}</div>
    {waiting ? <div><div className={`advice ${call}`}><span>{call === 'approve' ? <ShieldCheck size={22} /> : call === 'check' ? <CircleHelp size={22} /> : <X size={22} />}</span><div><h3>{r.advice?.title}</h3><p>{r.advice?.text}</p></div></div>
      <Button kind={main[0] === 'reject' ? 'danger' : 'primary'} disabled={view} onClick={() => open(main[0])}>{main[1]}</Button><div className="two">{rest.map(([k, l]) => <Button key={k} kind="onnavy" disabled={view} onClick={() => open(k)}>{l}</Button>)}</div>{view && <ViewOnly />}</div> :
      <div aria-live="polite"><Badge status={r.status} /><h3>{done[0]}</h3><p>{done[1]}</p>{r.closed_at && next && <Button onClick={next}>Next request</Button>}{r.status === 'asked' && peek && r.sample && <Button kind="onnavy" onClick={() => peek(r.id)}>Open {name}'s screen to reply</Button>}</div>}
  </section>
}

function Ask({ kind, r, name, act, close }) {
  const late = r.checks?.[0] && !r.checks[0].ok
  const [note, setNote] = useState(kind === 'ask' ? { not_arrived: 'Did a neighbour or guard take the parcel for you?', not_as_shown: 'Could you send a photo of what came?', damaged: 'Could you send a photo of the damage?', wrong_size: 'Could you send a photo of the size label?' }[r.reason] || '' : kind === 'reject' && late ? `We accept returns ${r.checks[0].label.toLowerCase()} of delivery. Yours came on day ${r.checks[0].value.replace('Day ', '')}, so we cannot refund it.` : '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const text = {
    approve: r.wants === 'replacement' ? [`Send a replacement to ${name}?`, 'We will arrange it and tell them straight away.', 'Approve replacement'] : [`Send ${rupees(r.amount)} to ${name}?`, `It goes to the UPI account ending ${r.person.upi_last4}. A refund cannot be taken back once it is sent.`, 'Send refund'],
    ask: [`What do you want to ask ${name}?`, 'The request waits until they reply.', 'Send question'],
    reject: ['Why are you rejecting this?', `${name} will see this reason, so keep it clear and kind.`, 'Reject request'],
  }[kind]
  const send = async e => {
    e.preventDefault()
    if (kind !== 'approve' && !note.trim()) return setError(kind === 'ask' ? 'Write a question first' : 'Add a reason before you reject')
    setBusy(true); setError('')
    try { await act(kind, note) } catch (x) { setError(x.message); setBusy(false) }
  }
  return <Dialog title={text[0]} onClose={close}><p>{text[1]}</p><form onSubmit={send}>
    {kind !== 'approve' && <textarea id="decision-note" rows="4" value={note} onChange={e => { setNote(e.target.value); setError('') }} aria-invalid={!!error} aria-label={text[0]} maxLength="1000" autoFocus />}
    {error && <p className="error" role="alert">{error}</p>}
    <div className="two"><Button type="button" kind="secondary" onClick={close}>Go back</Button><Button kind={kind === 'reject' ? 'danger' : 'primary'} busy={busy}>{text[2]}</Button></div></form></Dialog>
}

// ---------- dashboard

const PERIOD = [[1, '24 hours'], [7, '7 days'], [28, '28 days']]
const FILTERS = [['all', 'All'], ['waiting', 'Waiting'], ['checking', 'In progress'], ['refunded', 'Refunded'], ['replaced', 'Replaced'], ['rejected', 'Rejected']]

export function Requests({ go }) {
  const [days, setDays] = useState(1)
  const [status, setStatus] = useState('all')
  const [q, setQ] = useState('')
  const [limit, setLimit] = useState(9)
  const search = useDeferredValue(q)
  const stats = useLive(() => api(`/stats?days=${days}&tz=${-new Date().getTimezoneOffset()}`), 5000, [days])
  const list = useLive(() => api(`/requests?days=${days}&status=${status}&limit=${limit}&q=${encodeURIComponent(search)}`), 5000, [days, status, limit, search])
  const d = stats.data, L = list.data
  const wait = d?.waiting.count
  return <div className="page">
    <header className="page-head"><div><h1>Refund requests</h1><p>Updated {clock(now())}. Sample data.</p></div>
      <div className="segmented" role="group" aria-label="Period">{PERIOD.map(([n, l]) => <button key={n} aria-pressed={days === n} onClick={() => { setDays(n); setLimit(9) }}>{l}</button>)}</div>
      {wait > 0 && <Button onClick={() => go('approvals')}>Review {wait} waiting</Button>}</header>
    {stats.error && !d ? <Failed error={stats.error} retry={stats.again} /> : !d ? <Loading rows={6} /> : <Numbers d={d} days={days} />}
    <section className="card table-card">
      <div className="tools"><label className="field"><Search size={18} /><input id="table-search" value={q} onChange={e => { setQ(e.target.value); setLimit(9) }} placeholder="Name, order or request" aria-label="Search requests" /></label>
        <div className="chips">{FILTERS.map(([k, l]) => <button key={k} className="chip" aria-pressed={status === k} onClick={() => { setStatus(k); setLimit(9) }}>{l} {L?.counts[k] ?? ''}</button>)}</div></div>
      {list.error && !L ? <Failed error={list.error} retry={list.again} /> : !L ? <Loading /> : L.items.length === 0 ?
        <div className="state"><Search size={28} /><h3>No requests match</h3><p>Try another name, number or filter.</p><Button kind="secondary" onClick={() => { setQ(''); setStatus('all') }}>Clear search</Button></div> : <>
          <table><thead><tr><th>Request</th><th>Customer</th><th>Problem</th><th className="num">Amount</th><th>Progress</th><th>Status</th><th>Updated</th><th><span className="sr">Open</span></th></tr></thead>
            <tbody>{L.items.map(r => <tr key={r.id} onClick={() => go(r.status === 'waiting' ? `approvals-${r.id}` : `request-${r.id}`)}>
              <td className="t-id">KF-{r.id}</td><td className="t-name"><b>{r.customer}</b></td><td className="t-why">{REASON[r.reason]}</td><td className="num t-sum"><b>{rupees(r.amount)}</b></td><td className="t-bar"><Bar r={r} /></td><td className="t-status"><Badge status={r.status} /></td><td className="t-time">{when(r.updated_at)}</td>
              <td className="t-go"><button aria-label={`Open KF-${r.id}`}><ChevronRight size={18} /></button></td></tr>)}</tbody></table>
          <footer><span>Showing {L.items.length} of {L.counts[status]}</span>{L.items.length < Math.min(100, L.counts[status]) && <Button kind="secondary" onClick={() => setLimit(n => Math.min(100, n + 20))}>Show more</Button>}</footer></>}
    </section>
  </div>
}

function Bar({ r }) {
  const at = { checking: 1, waiting: 3, asked: 3, sending: 4, rejected: 4 }[r.status] ?? 6
  return <span className="bar6" aria-hidden="true">{[0, 1, 2, 3, 4, 5].map(i => <i key={i} className={i < at ? (r.status === 'rejected' ? 'bad' : 'on') : i === at && r.status !== 'rejected' ? 'now' : ''} />)}</span>
}

function Numbers({ d, days }) {
  const { now: a, before: b } = d
  const than = `than the ${days === 1 ? '24 hours' : days + ' days'} before`
  const diff = a.refunded - b.refunded, faster = b.median - a.median
  const share = a.total ? Math.round(a.alone / a.total * 100) : 0
  const cards = [
    ['Refunded', rupees(a.refunded), diff ? `${a.refunds} refunds, ${rupees(Math.abs(diff))} ${diff > 0 ? 'more' : 'less'} ${than}` : `${a.refunds} refunds`, Wallet],
    ['Waiting for you', d.waiting.count, d.waiting.count ? `${rupees(d.waiting.amount)} held, oldest ${mins(now() - d.waiting.oldest)}` : 'Nothing is held up', Clock],
    ['Usual time to refund', a.median ? span(a.median) : 'None yet', a.median && b.median && Math.abs(faster) >= 1 ? `${span(Math.abs(faster))} ${faster > 0 ? 'faster' : 'slower'} ${than}` : 'When no manager is needed', RefreshCw],
    ['Closed without a manager', `${share}%`, `${a.alone} of ${a.total} requests`, ShieldCheck],
  ]
  const top = Math.max(1, ...d.week.map(x => x.alone + x.manager))
  const busy = d.week.find(x => x.alone + x.manager === top) || d.week[0]
  const long = t => new Date(t * 1000).toLocaleDateString('en-IN', { weekday: 'long' })
  const steps = [['Read the message', a.steps.read], ['Check the order', a.steps.order], ['Match the rules', a.steps.rules], ['Bank transfer', a.steps.bank]]
  const slow = [...steps].sort((x, y) => y[1] - x[1])[0]
  const why = Object.entries(a.reasons).sort((x, y) => y[1] - x[1])
  return <>
    <div className="kpis">{cards.map(([l, v, s, I], i) => <section key={l} className={`card ${i ? '' : 'navy'}`}><h4>{l}<I size={20} /></h4><strong>{v}</strong><p>{s}</p></section>)}</div>
    <div className="charts">
      <section className="card"><h3>{long(busy.start)} was the busiest day</h3><p className="muted">Requests per day, last 7 days</p>
        <div className="key"><span><i className="emerald" />KaamFlow alone</span><span><i className="amber" />Needed a manager</span></div>
        <div className="days">{d.week.map(x => <div key={x.start} className={x === busy ? 'busy' : ''} tabIndex="0" aria-label={`${long(x.start)}: ${x.alone} by KaamFlow alone, ${x.manager} needed a manager`}>
          <span className="tip">{x.alone} alone, {x.manager} with you</span><b>{x.alone + x.manager}</b><i className="amber" style={{ height: `${x.manager / top * 120}px` }} /><i className="emerald" style={{ height: `${x.alone / top * 120}px` }} /><small>{long(x.start).slice(0, 3)}</small></div>)}</div></section>
      <section className="card"><h3>{slow[0]} takes the longest</h3><p className="muted">Usual time per step</p><Ranked rows={steps.map(([l, v]) => [l, v, span(v)])} best={slow[0]} /></section>
      <section className="card"><h3>{why.length ? `${REASON[why[0][0]]} is the top reason` : 'No requests yet'}</h3><p className="muted">Why customers asked, {a.total} requests</p><Ranked rows={why.map(([k, n]) => [REASON[k], n, n])} best={why[0] && REASON[why[0][0]]} /></section>
    </div></>
}
const Ranked = ({ rows, best }) => { const top = Math.max(1, ...rows.map(r => r[1])); return <ul className="ranked">{rows.map(([l, v, t]) => <li key={l}><span>{l}<b>{t}</b></span><i><i className={l === best ? 'best' : ''} style={{ width: `${Math.max(2, v / top * 100)}%` }} /></i></li>)}</ul> }

// ---------- rules

export function RulesPage({ toast }) {
  const { view } = useContext(Me)
  const load = useLive(() => api('/rules'), 0, [])
  const [f, setF] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const v = f || load.data
  const save = async e => {
    e.preventDefault()
    const body = { auto_limit: Number(v.auto_limit), return_days: Number(v.return_days) }
    if (v.auto_limit === '' || !(body.auto_limit >= 0 && body.auto_limit <= 100000) || !Number.isInteger(body.auto_limit)) return setError('The limit must be a whole number from 0 to 1,00,000')
    if (!(body.return_days >= 1 && body.return_days <= 60) || !Number.isInteger(body.return_days)) return setError('Days must be a whole number from 1 to 60')
    setBusy(true)
    try { await api('/rules', body, 'PUT'); setError(''); toast('Rules saved. New requests will use them.') } catch (x) { setError(x.message) }
    setBusy(false)
  }
  return <div className="page narrow"><header className="page-head"><div><h1>Refund rules</h1><p>KaamFlow pays on its own only when every rule passes.</p></div></header>
    {!v ? load.error ? <Failed error={load.error} retry={load.again} /> : <Loading /> : <form className="card rules" onSubmit={save} noValidate>
      <label>Pay without a manager up to<span className="field"><b>₹</b><input id="auto-limit" disabled={view} inputMode="numeric" value={v.auto_limit} onChange={e => setF({ ...v, auto_limit: e.target.value })} /></span><small>Refunds above this come to you, even when everything else passes.</small></label>
      <label>Accept returns for<span className="field"><input id="return-days" disabled={view} inputMode="numeric" value={v.return_days} onChange={e => setF({ ...v, return_days: e.target.value })} /><b>days</b></span><small>Counted from delivery. Missing parcels and double charges are not limited.</small></label>
      <div><h3>Always checked</h3><ul className="checks">{['Our records agree with the customer', 'The message matches the chosen reason', 'The order was not refunded before'].map(x => <li key={x}><Check size={18} color="var(--emerald)" /><span>{x}</span></li>)}</ul></div>
      {error && <p className="error" role="alert">{error}</p>}{view ? <ViewOnly /> : <Button busy={busy}>Save rules</Button>}</form>}
  </div>
}
