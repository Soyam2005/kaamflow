export const rupees = n => '₹' + Math.round(n).toLocaleString('en-IN')
export const day = t => new Date(t * 1000).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '')
export const clock = (t, s) => new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: s ? '2-digit' : undefined })
export const when = t => (new Date(t * 1000).toDateString() === new Date().toDateString() ? clock(t) : day(t))
export const first = name => name.split(' ')[0]
export const now = () => Date.now() / 1000
export const span = s => {
  s = Math.round(s)
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.floor(s / 60)} min${s % 60 ? ` ${s % 60} s` : ''}`
  return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
}
export const mins = s => (s < 3600 ? `${Math.max(1, Math.round(s / 60))} min` : `${Math.round(s / 3600)} h`)
// Three days on, and never a Sunday.
export const expected = t => { const d = t + 3 * 86400; return day(new Date(d * 1000).getDay() ? d : d + 86400) }

export const REASON = { wrong_size: 'Wrong size', damaged: 'Damaged item', not_as_shown: 'Not as shown', not_arrived: 'Late or missing', changed_mind: 'Changed mind', charged_twice: 'Charged twice', other: 'Something else' }
export const STATUS = {
  waiting: ['amber', 'Needs you'], checking: ['sand', 'Checking'], sending: ['sand', 'Sending'], asked: ['sand', 'Asked customer'],
  refunded: ['emerald', 'Refunded'], replaced: ['emerald', 'Replaced'], rejected: ['brick', 'Rejected'],
}
