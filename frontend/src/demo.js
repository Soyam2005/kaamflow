// The demo's stand-in for the server. It follows the same rules as backend/app/rules.py and
// workflow.py, but reads messages by keywords instead of the trained model. It keeps everything in memory, and starts from sample data exported from the real server.
import { rupees } from './format.js'

const DAY = 86400
const t = () => Date.now() / 1000
const wait = ms => new Promise(r => setTimeout(r, ms))
const short = x => new Date(x * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
const fail = text => { throw new Error(text) }

const ready = (async () => {
  const d = await (await fetch(new URL('./sample.json', document.baseURI))).json()
  const move = t() - d.now // shift every time so the sample always ends now
  const shift = o => { for (const k in o) if (k === 'at' || k === 'since' || k.endsWith('_at')) { if (o[k]) o[k] += move } else if (o[k] && typeof o[k] === 'object' && k !== 'timings') shift(o[k]); return o }
  const old = d.history.map(([id, who, item, reason, amount, status, created, took, manager, timings]) => {
    const at = d.now - created, name = d.people[who]
    return { id, order_id: 58000 + id, customer: name.name, item: d.items[item][0], reason, amount, status, wants: status === 'replaced' ? 'replacement' : 'refund', created_at: at, updated_at: at + took, closed_at: at + took, due_at: null, needed_manager: !!manager, timings: { read: timings[0], order: timings[1], rules: timings[2], ...(timings[3] && { bank: timings[3] }) }, message: d.said[reason], english: null, photo: null, evidence: null, checks: null, advice: null, decision: null, note: '', events: [], sample: false, person: { ...name }, order: { id: 58000 + id, item: d.items[item][0], art: d.items[item][1], size: 'M', amount, delivered_at: at - 2 * DAY } }
  })
  const all = [...old, ...d.live].map(shift)
  return { all, orders: d.orders.map(shift), me: shift(d.me), rules: { auto_limit: 2000, return_days: 7 }, paid: new Set() }
})()

const WORDS = {
  charged_twice: /charged twice|double charge|two times|do baar|2 baar|dobara (paisa|payment)|twice|दो बार/,
  not_arrived: /not (yet )?(arrived|received|come|delivered)|never (arrived|came|received)|nahi+n? (mila|aaya|aya|pahu(n)?cha)|abhi tak nahi|where is my|late|नहीं (मिला|आया|पहुंचा|पहुँचा)/,
  damaged: /damag|torn|broken|defect|stain|hole|phat|fata|toot|tuta|kharab|daag|फटा|टूटा|खराब|ख़राब/,
  not_as_shown: /not (like|as) (the )?(photo|picture|shown|described)|different (colour|color|product|item)|wrong (item|product|colour|color)|poor quality|bad quality|photo jaisa nahi|quality (bahut )?(kharab|bekar)|फोटो से अलग|क्वालिटी/,
  wrong_size: /size|too (big|small|tight|loose)|\btight\b|\bloose\b|chhot[ai]|chot[ai]|bada (hai|aaya)|fit nahi|does ?n.t fit|साइज|छोटा|बड़ा/,
  changed_mind: /changed? my mind|don.?t (want|need|like)|do not (want|need|like)|pasand nahi|nahi chahiye|no longer|पसंद नहीं|नहीं चाहिए/,
}
const SAYS = { not_as_shown: 'it is not what was shown, or the quality is poor', wrong_size: 'the wrong size came', damaged: 'the item came damaged', not_arrived: 'the parcel has not arrived', charged_twice: 'they were charged twice', changed_mind: 'they no longer want it', other: 'there is a problem with the order' }
const WANT = { person: [/talk to|speak to|call me|baat kar|phone kar|बात कर/, 'to talk to a person'], replacement: [/exchange|replace|badal|dusra (bhej|de)|doosra|right size|sahi size|बदल/, 'a replacement'], refund: [/refund|paisa|paise|money|wapas|vapas|return my|पैसे|पैसा|रिफंड|वापस/, 'a refund'] }

function evidence(reason, o, photo) {
  if (reason === 'wrong_size') {
    const wrong = o.size !== o.packed_size
    return { title: 'What was ordered and what was packed', pair: [['Ordered', o.size, `Order page, ${short(o.ordered_at)}`], ['Packed', o.packed_size, `Warehouse scan, ${short(o.packed_at)}`]], proof: wrong ? 'yes' : 'no', text: wrong ? `The warehouse scan shows size ${o.packed_size} was packed for an order of size ${o.size}.` : `The warehouse scan shows size ${o.packed_size} was packed, the same size that was ordered.` }
  }
  if (reason === 'damaged') return { title: 'Before and after delivery', pair: [['Packing check', 'No damage', short(o.packed_at)], ['Customer', 'Damaged', photo ? 'Photo sent' : 'No photo yet']], proof: photo ? 'yes' : 'unclear', text: photo ? 'The customer sent a photo of the damage. Look at it before you approve.' : 'The customer has not sent a photo, so the damage is not proven yet.' }
  if (reason === 'not_as_shown') return { title: 'What was sold and what came', pair: [['Shop page', o.item, 'What was ordered'], ['Customer', 'Not as shown', photo ? 'Photo sent' : 'No photo yet']], proof: 'unclear', text: photo ? "Compare the customer's photo with the shop page before you decide." : 'Our records cannot show quality or colour. Ask for a photo of what came.' }
  if (reason === 'not_arrived') return { title: 'What the courier says', pair: [['Courier', 'Delivered', short(o.delivered_at)], ['Distance', `${o.delivery_gap_m} m`, "From the customer's address"]], proof: 'unclear', text: `The courier marked it delivered ${o.delivery_gap_m} m from the address, but the customer says it did not come.` }
  if (reason === 'charged_twice') return { title: 'Payments for this order', pair: [['Expected', '1', 'Payment'], ['Received', String(o.payments), 'Payments in our records']], proof: o.payments > 1 ? 'yes' : 'no', text: o.payments > 1 ? 'Our records show two payments for this order.' : 'Our records show only one payment for this order.' }
  return { title: '', pair: [], proof: 'unclear', text: 'There is nothing in our records to confirm this. Read the message and decide.' }
}

function check(r, o, rules, paid) {
  const ev = r.evidence, days = Math.max(0, Math.floor((t() - o.delivered_at) / DAY))
  const late = !['not_arrived', 'charged_twice'].includes(r.reason) && days > rules.return_days
  const clash = !r.reading?.corrected && !['other', r.reason].includes(r.picked) && r.reason !== 'other'
  const over = r.amount - rules.auto_limit, money = r.wants === 'refund'
  const checks = [
    { label: `Within ${rules.return_days} days`, value: `Day ${days}`, ok: !late },
    { label: 'Our records agree', value: { yes: 'Yes', no: 'No', unclear: 'Not sure' }[ev.proof], ok: ev.proof === 'yes' },
    { label: 'Message matches choice', value: clash ? 'No' : 'Yes', ok: !clash },
    { label: 'Not refunded before', value: paid ? 'Already paid' : 'Correct', ok: !paid },
    ...(money ? [{ label: `Up to ${rupees(rules.auto_limit)}`, value: over > 0 ? `${rupees(over)} over` : 'Yes', ok: over <= 0 }] : []),
  ]
  const why = [paid && 'this order was already refunded', late && `it is day ${days} and the limit is ${rules.return_days}`, ev.proof !== 'yes' && 'our records do not prove it', clash && 'the message and the chosen reason differ', money && over > 0 && `it is ${rupees(over)} above the ${rupees(rules.auto_limit)} automatic limit`, r.wants === 'person' && 'the customer asked for a person'].filter(Boolean)
  const [call, title] = paid || late || ev.proof === 'no' ? ['reject', 'We suggest rejecting'] : ev.proof === 'unclear' || clash || r.wants === 'person' ? ['check', 'Check this before you pay'] : ['approve', 'We suggest approving']
  const need = why.length > 1 ? `${why.slice(0, -1).join(', ')}, and ${why.at(-1)}` : why[0]
  return [checks, { call, title, text: ev.text, need: need ? `Needs you because ${need}.` : '' }, !why.length]
}

const log = (r, step, text) => { r.events.push({ step, text, at: t() }); r.updated_at = t() }
const name = r => r.customer.split(' ')[0]

async function run(db, r, o) {
  const step = async (k, ms, f) => { const a = t(); await wait(ms); f(); r.timings[k] = t() - a }
  await step('read', 1100, () => {
    const s = r.message.toLowerCase()
    const reason = Object.keys(WORDS).find(k => WORDS[k].test(s)), want = Object.values(WANT).find(w => w[0].test(s))
    r.reason = reason || r.picked
    r.reading = { reason: r.reason, sure: null, corrected: null }
    r.english = `They say ${SAYS[reason || 'other']}${want ? ` and they want ${want[1]}` : ''}.`
    log(r, 'read', 'Read the message')
  })
  await step('order', 1300, () => { r.evidence = evidence(r.reason, o, r.photo); log(r, 'order', `Checked order OD-${o.id}`) })
  let alone
  await step('rules', 1100, () => {
    [r.checks, r.advice, alone] = check(r, o, db.rules, db.paid.has(o.id))
    log(r, 'rules', 'Matched the refund rules' + (alone ? '' : ' and paused for a manager'))
  })
  if (alone) return finish(db, r)
  r.needed_manager = true; r.due_at = t() + 1800; r.status = 'waiting'
}

async function finish(db, r) {
  r.status = 'sending'
  if (r.decision === 'reject') { await wait(700); log(r, 'paid', 'Closed without a refund'); r.status = 'rejected' }
  else if (r.wants === 'replacement') { await wait(900); log(r, 'paid', 'Arranged a replacement'); r.status = 'replaced' }
  else { const a = t(); await wait(2400); db.paid.add(r.order_id); r.timings.bank = t() - a; log(r, 'paid', `Sent ${rupees(r.amount)} to UPI ending ${r.person.upi_last4}`); r.status = 'refunded' }
  log(r, 'told', `Told ${name(r)}`); r.closed_at = t()
}

const GROUPS = { waiting: ['waiting'], checking: ['checking', 'sending', 'asked'], refunded: ['refunded'], replaced: ['replaced'], rejected: ['rejected'] }
const mid = a => { a = a.filter(x => x != null).sort((x, y) => x - y); const n = a.length; return n ? (n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2) : 0 }

function windowOf(rows) {
  const back = rows.filter(r => r.status === 'refunded'), reasons = {}
  rows.forEach(r => { reasons[r.reason] = (reasons[r.reason] || 0) + 1 })
  return { total: rows.length, refunded: back.reduce((n, r) => n + r.amount, 0), refunds: back.length, alone: rows.filter(r => r.closed_at && !r.needed_manager).length, median: mid(back.filter(r => !r.needed_manager).map(r => r.closed_at - r.created_at)) || null, reasons, steps: Object.fromEntries(['read', 'order', 'rules', 'bank'].map(k => [k, mid(rows.map(r => r.timings[k]))])) }
}

const MANAGER = { name: 'Arjun Mehta', role: 'manager', demo: true }
let user = MANAGER // the demo opens signed in, so there is something to see

export async function handle(method, path, body) {
  const db = await ready
  const url = new URL(path, 'http://x'), q = url.searchParams, [, a, id, verb] = url.pathname.split('/')
  const out = x => structuredClone(x)
  const brief = r => ({ ...r, call: r.advice?.call, photo: undefined })
  if (a === 'start') return { demo: true, signup: false }
  if (a === 'login') {
    if (id !== 'demo') fail('This demo has no passwords. Use a sample account.')
    const asked = body.request_id && db.all.find(r => r.id === body.request_id)
    user = body.role === 'manager' ? MANAGER : { name: asked ? asked.customer : db.me.name, role: 'customer', demo: true }
    return { ...user }
  }
  if (a === 'logout') { user = null; return { ok: true } }
  if (!user) fail('Please sign in.')
  if (a === 'me') return { ...user }
  if (a === 'rules') { if (method === 'PUT') db.rules = { ...body }; return { ...db.rules } }
  if (a === 'my') return (user.name === db.me.name ? db.orders : []).map(o => { const r = db.all.findLast(x => x.order_id === o.id); return { ...o, request: r ? { id: r.id, status: r.status, wants: r.wants, amount: r.amount, updated_at: r.updated_at } : null } }).sort((x, y) => y.delivered_at - x.delivered_at)
  if (a === 'stats') {
    const now = t(), span = q.get('days') * DAY, held = db.all.filter(r => r.status === 'waiting')
    const start = new Date(); start.setHours(0, 0, 0, 0)
    const week = Array.from({ length: 7 }, (_, i) => { const d = new Date(start); d.setDate(d.getDate() - 6 + i); const s = d / 1000; d.setDate(d.getDate() + 1); const e = d / 1000; const rows = db.all.filter(r => r.created_at >= s && r.created_at < e), m = rows.filter(r => r.needed_manager).length; return { start: s, alone: rows.length - m, manager: m } })
    return { now: windowOf(db.all.filter(r => r.created_at >= now - span)), before: windowOf(db.all.filter(r => r.created_at >= now - 2 * span && r.created_at < now - span)), waiting: { count: held.length, amount: held.reduce((n, r) => n + r.amount, 0), oldest: held.length ? Math.min(...held.map(r => r.created_at)) : null }, week }
  }
  if (a === 'requests' && !id) {
    if (method === 'POST') {
      const o = db.orders.find(x => x.id === body.order_id)
      if (db.all.some(r => r.order_id === o.id && r.status !== 'rejected')) fail('You already have a request for this order.')
      const r = { id: db.all.at(-1).id + 1, order_id: o.id, customer: db.me.name, item: o.item, picked: body.reason, reason: body.reason, amount: o.amount, status: 'checking', wants: body.wants, created_at: t(), updated_at: t(), due_at: null, closed_at: null, message: body.message.trim(), photo: body.photo, english: null, evidence: null, checks: null, advice: null, needed_manager: false, decision: null, note: '', events: [], timings: {}, sample: true, person: db.me, order: o }
      db.all.push(r); run(db, r, o)
      return { id: r.id }
    }
    const status = q.get('status') || 'all', text = (q.get('q') || '').trim(), num = text.toUpperCase().replace(/^(KF|OD)-/, '')
    let rows = db.all.filter(r => (status === 'waiting' || r.created_at >= t() - (q.get('days') || 1) * DAY) && (!text || r.customer.toLowerCase().includes(text.toLowerCase()) || String(r.id) === num || String(r.order_id) === num))
    const counts = Object.fromEntries(Object.entries(GROUPS).map(([k, v]) => [k, rows.filter(r => v.includes(r.status)).length])); counts.all = rows.length
    if (GROUPS[status]) rows = rows.filter(r => GROUPS[status].includes(r.status))
    rows.sort((x, y) => status === 'waiting' ? x.due_at - y.due_at : y.created_at - x.created_at)
    return out({ items: rows.slice(0, q.get('limit') || 9).map(brief), counts })
  }
  const r = db.all.find(x => x.id === Number(id)) || fail('We could not find that request.')
  if (verb === 'reply') {
    log(r, `reply${r.events.length}`, `${name(r)} replied: ${body.text.trim()}`); r.status = 'waiting'; r.due_at = t() + 1800
  } else if (verb === 'reason') {
    const o = r.order
    r.reading = { ...r.reading, corrected: body.reason }; r.reason = body.reason; r.evidence = evidence(r.reason, o, r.photo);
    [r.checks, r.advice] = check(r, o, db.rules, db.paid.has(r.order_id))
    log(r, `reason${r.events.length}`, `${user.name} changed the reason to: ${body.reason.replace('_', ' ')}`)
  } else if (verb === 'decision') {
    if (body.action === 'ask') { if (r.status !== 'waiting') fail('This request is not waiting for you.'); log(r, `ask${r.events.length}`, `Manager asked: ${body.note.trim()}`); r.status = 'asked' }
    else {
      if (!['waiting', 'asked'].includes(r.status)) fail('Someone already decided this request.')
      r.decision = body.action; r.note = (body.note || '').trim(); log(r, 'decided', body.action === 'approve' ? `${user.name} approved` : `${user.name} rejected: ${r.note}`); finish(db, r)
    }
  }
  return out(r)
}
