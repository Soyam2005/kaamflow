import { createContext, useContext, useState } from 'react'
import { Camera, ChevronRight, MessageCircle, Package, Phone, Wallet, X } from 'lucide-react'
import { api } from './api.js'
import { Art, Badge, Button, Failed, Loading, Node, steps, useLive } from './ui.jsx'
import { clock, day, expected, rupees, when } from './format.js'

export const Shop = createContext({})
function Head({ go }) {
  const { user, toManager, signOut } = useContext(Shop)
  return <header className="store"><a href="#help" onClick={e => { e.preventDefault(); go('help') }}>Rangrez</a><span>{user.demo && <button onClick={toManager}>Manager view</button>}<button onClick={signOut}>Sign out</button></span></header>
}

// Shrinks the photo in the browser, so phones do not upload 8 MB pictures.
async function shrink(file) {
  const img = await createImageBitmap(file)
  const k = Math.min(1, 1000 / Math.max(img.width, img.height))
  const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k)
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
  return c.toDataURL('image/jpeg', 0.75)
}

export function Help({ go }) {
  const orders = useLive(() => api('/my/orders'), 5000, [])
  const [f, setF] = useState({ order_id: null, reason: '', message: '', wants: 'refund', photo: null })
  const [error, setError] = useState({})
  const [busy, setBusy] = useState(false)
  const put = o => { setF(x => ({ ...x, ...o })); setError({}) }
  const o = orders.data?.find(x => x.id === f.order_id)
  const asked = (orders.data || []).filter(x => x.request).sort((a, b) => b.request.id - a.request.id)
  // A closed request can be asked again, with more detail or a photo.
  const open = (orders.data || []).filter(x => !x.request || x.request.status === 'rejected')
  const send = async e => {
    e.preventDefault()
    const bad = !f.order_id ? { order: 'Choose an order' } : !f.reason ? { reason: 'Choose what happened' } : f.message.trim().length < 3 ? { message: 'Tell us a little about the problem' } : null
    if (bad) { setError(bad); document.getElementById('q-' + Object.keys(bad)[0])?.scrollIntoView({ block: 'center' }); return }
    setBusy(true)
    try { go(`track-${(await api('/requests', f)).id}`) } catch (x) { setError({ form: x.message }); setBusy(false) }
  }
  const photo = async e => {
    const file = e.target.files[0]; e.target.value = ''
    if (!file) return
    try { put({ photo: await shrink(file) }) } catch { setError({ photo: 'We could not open that picture. Try a JPG or PNG.' }) }
  }
  return <div className="phone"><Head go={go} /><form className="help" onSubmit={send} noValidate>
    <div className="intro"><h1>What went wrong?</h1><p>We will fix it. Write in Hindi, English or both.</p></div>
    {asked.length > 0 && <section className="mine" aria-labelledby="mine"><h3 id="mine">Your requests</h3>{asked.map(x => <button type="button" key={x.request.id} onClick={() => go(`track-${x.request.id}`)}>
      <Art kind={x.art} /><span><b>{x.item}</b><small>{OUTCOME(x.request)}</small></span><Badge status={x.request.status} label={LABEL[x.request.status]} /><ChevronRight size={18} /></button>)}</section>}
    <div className="main"><fieldset id="q-order"><legend>Which order?</legend><div className="orders">
      {orders.error && !orders.data ? <Failed error={orders.error} retry={orders.again} /> : !orders.data ? <Loading /> : !open.length ? <p>{asked.length ? 'You have asked about all your orders.' : 'There are no recent orders on this account.'}</p> : open.map(x => <label key={x.id} className="option"><Art kind={x.art} /><span><b>{x.item}</b><small>{x.size !== 'Free' && `Size ${x.size}, `}{rupees(x.amount)}</small><small>Delivered {day(x.delivered_at)}</small></span><input type="radio" name="order" checked={f.order_id === x.id} onChange={() => put({ order_id: x.id })} /></label>)}</div>
      {error.order && <p className="error" role="alert">{error.order}</p>}</fieldset>
    <fieldset id="q-reason"><legend>What happened?</legend>
      <div className="chips big">{[['wrong_size', 'Wrong size'], ['damaged', 'Damaged'], ['not_as_shown', 'Not as shown'], ['not_arrived', 'Not arrived'], ['other', 'Something else']].map(([k, l]) => <button type="button" className="chip" key={k} aria-pressed={f.reason === k} onClick={() => put({ reason: k })}>{l}</button>)}</div>
      {error.reason && <p className="error" role="alert">{error.reason}</p>}
      <div id="q-message"><textarea id="message" rows="4" maxLength="1000" value={f.message} onChange={e => put({ message: e.target.value })} placeholder="Size M manga tha, L mila. Paisa wapas karo." aria-label="Tell us about the problem" aria-invalid={!!error.message} />
        {error.message && <p className="error" role="alert">{error.message}</p>}</div>
      {f.photo ? <div className="preview"><img src={f.photo} alt="Your photo" /><Button type="button" kind="secondary" onClick={() => put({ photo: null })}><X size={18} />Remove photo</Button></div> :
        <label className="link upload"><Camera size={20} />Add a photo (optional)<input id="photo" type="file" accept="image/*" onChange={photo} /></label>}
      {error.photo && <p className="error" role="alert">{error.photo}</p>}</fieldset></div>
    <div className="side"><fieldset><legend>What would you like?</legend>
      {[['refund', o ? `Refund of ${rupees(o.amount)}` : 'Refund', 'To your UPI account, usually within 3 days', Wallet], ['replacement', o && o.size !== 'Free' ? `Replacement in size ${o.size}` : 'Replacement', 'We send the right item', Package], ['person', 'Talk to a person', 'A manager reads your message and replies here', MessageCircle]].map(([k, a, b, I]) => <label key={k} className="option"><I size={24} /><span><b>{a}</b><small>{b}</small></span><input type="radio" name="wants" checked={f.wants === k} onChange={() => put({ wants: k })} /></label>)}</fieldset>
    <div>{error.form && <p className="error" role="alert">{error.form}</p>}<Button busy={busy}>{f.wants === 'refund' ? (o ? `Ask for ${rupees(o.amount)} refund` : 'Ask for a refund') : f.wants === 'replacement' ? 'Ask for a replacement' : 'Send message'}</Button></div></div>
  </form></div>
}

const LABEL = { waiting: 'Being reviewed', asked: 'Needs your answer', rejected: 'Closed', checking: 'Checking' }
const OUTCOME = r => ({
  refunded: `${rupees(r.amount)} sent to your UPI, ${when(r.updated_at)}`, replaced: `Replacement arranged, ${when(r.updated_at)}`, rejected: 'Not refunded. Open to see why',
  asked: 'We have a question for you', sending: 'Almost done', waiting: 'A manager is checking it', checking: 'We are checking your order',
})[r.status]

const SAY = {
  checking: 'We are checking your order', waiting: 'A manager is checking your refund', asked: 'We have a question for you',
  sending: 'Your money is being sent', refunded: 'Your refund is done', replaced: 'Your replacement is on its way', rejected: 'We could not refund this order',
}
const NOTE = { current: { read: 'This takes a few seconds', order: 'Looking at the packing and delivery records', rules: 'Almost there', decided: 'Usually within 30 minutes', paid: 'Talking to the bank' }, next: { decided: 'If it needs a closer look', paid: 'After the check' } }

export function Track({ id, go, toast }) {
  const [fast, setFast] = useState(true)
  const req = useLive(async () => { const r = await api(`/requests/${id}`); setFast(!r.closed_at); return r }, fast ? 800 : 5000, [id, fast])
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const r = req.data
  if (!r) return <div className="phone"><Head go={go} /><div className="help">{req.error ? <Failed error={req.error} retry={req.again} /> : <Loading rows={8} />}</div></div>
  const question = r.status === 'asked' && r.events.findLast(e => e.step.startsWith('ask'))?.text.replace('Manager asked: ', '')
  const title = r.status === 'sending' && r.decision === 'reject' ? 'We are closing your request' : r.status === 'waiting' && r.wants !== 'refund' ? 'A manager is checking your request' : SAY[r.status]
  const reply = async e => {
    e.preventDefault()
    if (!text.trim()) return setError('Write your answer first')
    try { req.set(await api(`/requests/${id}/reply`, { text })); setText(''); toast('Answer sent') } catch (x) { setError(x.message) }
  }
  return <div className="phone"><div className="status"><Head go={go} /><div className="status-in"><div aria-live="polite"><Badge status={r.status} label={LABEL[r.status]} /><h1>{title}</h1></div>
    {r.status !== 'rejected' && <dl><div><dt>{r.wants === 'replacement' ? 'Item value' : r.status === 'refunded' ? 'You got back' : 'You get back'}</dt><dd>{rupees(r.amount)}</dd></div><div><dt>{r.closed_at ? 'Done' : 'Expected by'}</dt><dd>{r.closed_at ? when(r.closed_at) : expected(r.created_at)}</dd></div></dl>}</div></div>
    <div className="track-body"><div>
      {question && <form className="card question" onSubmit={reply}><h3>{question}</h3><textarea id="reply" rows="3" maxLength="1000" value={text} onChange={e => { setText(e.target.value); setError('') }} placeholder="Hindi or English, both are fine" aria-label="Your answer" />{error && <p className="error" role="alert">{error}</p>}<Button>Send answer</Button></form>}
      {r.status === 'rejected' && <section className="card"><h3>Why</h3><p>{r.note || 'It did not fit our refund rules.'}</p></section>}
      <ol className="card vertical">{steps(r, true).map(s => <li key={s.key} className={s.state} aria-current={s.state === 'current' ? 'step' : undefined}><div><Node state={s.state} /><i /></div><p><b>{s.label}</b><small>{s.at ? `${when(s.at)}${new Date(s.at * 1000).toDateString() === new Date().toDateString() ? '' : ', ' + clock(s.at)}` : NOTE[s.state]?.[s.key] || ''}</small></p></li>)}</ol></div>
      <div><section className="card"><h3>Details</h3><dl>{[['Item', r.order.item], ['Refund to', `UPI ending ${r.person.upi_last4}`], ['Order', `OD-${r.order_id}`], ['Request', `KF-${r.id}`]].filter(x => r.wants === 'refund' || x[0] !== 'Refund to').map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl></section>
      <section className="card"><h3>Need help?</h3><p className="muted">We speak Hindi and English, 9 am to 9 pm. This is a sample number.</p><a className="btn secondary" href="tel:18005550142"><Phone size={18} />Call 1800 555 0142</a></section>
      <button className="link" onClick={() => go('help')}>Ask about another order</button></div>
    </div></div>
}
