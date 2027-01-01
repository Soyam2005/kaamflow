import { useState } from 'react'
import { Inbox, Smartphone } from 'lucide-react'
import { api } from './api.js'
import { Button, Logo } from './ui.jsx'

export function SignIn({ demo, done }) {
  const [f, setF] = useState({ username: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const enter = async (kind, path, body) => {
    setBusy(kind); setError('')
    try { done(await api(path, body)) } catch (x) { setError(x.message); setBusy('') }
  }
  const send = e => {
    e.preventDefault()
    if (!f.username.trim() || !f.password) return setError('Enter your name and password')
    enter('form', '/login', f)
  }
  return <main className="signin"><div>
    <div className="brand"><Logo size={40} /><b>KaamFlow</b></div>
    <form className="dialog" onSubmit={send} noValidate><h1>Sign in</h1>
      <label htmlFor="username">User name</label><span className="field"><input id="username" autoComplete="username" autoCapitalize="none" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} /></span>
      <label htmlFor="password">Password</label><span className="field"><input id="password" type="password" autoComplete="current-password" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} /></span>
      {error && <p className="error" role="alert">{error}</p>}
      <Button busy={busy === 'form'}>Sign in</Button></form>
    {demo && <section><p>Just looking? Use a sample account. No password needed.</p><div className="two">
      <Button kind="onnavy" busy={busy === 'manager'} onClick={() => enter('manager', '/login/demo', { role: 'manager' })}><Inbox size={20} />Try as manager</Button>
      <Button kind="onnavy" busy={busy === 'customer'} onClick={() => enter('customer', '/login/demo', { role: 'customer' })}><Smartphone size={20} />Try as customer</Button></div></section>}
  </div></main>
}
