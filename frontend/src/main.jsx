import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Check, Inbox, LayoutDashboard, LogOut, SlidersHorizontal, Smartphone } from 'lucide-react'
import '@fontsource-variable/anek-latin'
import '@fontsource-variable/anek-devanagari'
import './styles.css'
import { api, signedOut } from './api.js'
import { Failed, Logo, Me, useLive } from './ui.jsx'
import { Approvals, Case, Requests, RulesPage } from './Manager.jsx'
import { Help, Shop, Track } from './Customer.jsx'
import { SignIn } from './SignIn.jsx'

const read = () => { const [page, id] = location.hash.slice(1).split('-'); return { page, id: Number(id) || null } }
const NAV = [['approvals', 'Approvals', Inbox], ['requests', 'Requests', LayoutDashboard], ['rules', 'Refund rules', SlidersHorizontal]]

function App() {
  const [at, setAt] = useState(read)
  const [note, setNote] = useState(null)
  const [user, setUser] = useState(undefined) // undefined: not known yet, null: signed out
  const [start, setStart] = useState({})
  const [broken, setBroken] = useState(null)
  const timer = useRef()
  useEffect(() => { const f = () => { setAt(read()); scrollTo(0, 0) }; addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  const go = useCallback(to => { location.hash = to }, [])
  const toast = useCallback(text => { clearTimeout(timer.current); setNote({ text, key: Date.now() }); timer.current = setTimeout(() => setNote(null), 4500) }, [])
  const load = useCallback(async () => {
    setBroken(null)
    try { setStart(await api('/start')) } catch (e) { return setBroken(e) }
    try { setUser(await api('/me')) } catch { setUser(null) }
  }, [])
  useEffect(() => { load(); const out = () => setUser(u => u === undefined ? u : null); signedOut.addEventListener('out', out); return () => signedOut.removeEventListener('out', out) }, [])
  const signOut = async () => { await api('/logout', {}).catch(() => {}); location.hash = ''; setUser(null) }
  // Sample accounts only: step into the other side of the counter.
  const become = async (body, to) => { try { const u = await api('/login/demo', body); location.hash = to; setAt(read()); setUser(u) } catch (e) { toast(e.message) } }
  const said = <div className="toasts" role="status">{note && <div className="toast" key={note.key}><span><Check size={18} /></span>{note.text}</div>}</div>

  if (broken) return <main className="signin"><div><div className="dialog"><Failed error={broken} retry={load} /></div></div></main>
  if (user === undefined) return null
  if (!user) return <><SignIn {...start} done={(u, fresh) => { setUser(u); if (fresh) toast('Welcome! We added 4 sample orders for you to try.') }} />{said}</>
  if (user.role === 'customer') return <Shop.Provider value={{ user, signOut, toManager: () => become({ role: 'manager' }, 'approvals') }}>
    {at.page === 'track' && at.id ? <Track key={at.id} id={at.id} go={go} toast={toast} /> : <Help key={user.name} go={go} />}{said}</Shop.Provider>
  const peek = user.demo && (id => become({ role: 'customer', request_id: id }, `track-${id}`))
  const here = at.page === 'request' ? 'requests' : ['requests', 'rules'].includes(at.page) ? at.page : 'approvals'
  return <Me.Provider value={user}><div className="app"><Nav here={here} go={go} user={user} signOut={signOut} shop={user.demo && (() => become({ role: 'customer' }, 'help'))} /><main>
    {here === 'requests' ? (at.page === 'request' && at.id ? <Case key={at.id} wide id={at.id} toast={toast} back={() => go('requests')} peek={peek} /> : <Requests go={go} />) :
      here === 'rules' ? <RulesPage toast={toast} /> : <Approvals id={at.id} go={go} toast={toast} peek={peek} />}</main>{said}</div></Me.Provider>
}

function Nav({ here, go, user, signOut, shop }) {
  const n = useLive(() => api('/requests?status=waiting&limit=1'), 4000, []).data?.counts.waiting
  return <nav className="rail" aria-label="Main"><div className="brand"><Logo /><b>KaamFlow</b></div>
    {NAV.map(([k, l, I]) => <a key={k} href={`#${k}`} aria-current={here === k ? 'page' : undefined} onClick={e => { e.preventDefault(); go(k) }}><I size={20} /><span>{l}</span>{k === 'approvals' && n > 0 && <em>{n}</em>}</a>)}
    {shop && <button className="shop" onClick={shop}><Smartphone size={20} /><span>Customer view</span></button>}
    <div className={`me ${shop ? '' : 'shop'}`}><span><b>{user.name}</b><small>{user.view ? 'Sample, view only' : 'Support manager'}</small></span><button onClick={signOut} aria-label="Sign out" title="Sign out"><LogOut size={20} /></button></div></nav>
}

createRoot(document.getElementById('root')).render(<App />)
