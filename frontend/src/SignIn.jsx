import { useState } from 'react'
import { Inbox, Smartphone } from 'lucide-react'
import { api } from './api.js'
import { Button, Logo } from './ui.jsx'

export function SignIn({ demo, signup, view, done }) {
  const [fresh, setFresh] = useState(false) // creating an account
  const [f, setF] = useState({ name: '', username: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const put = o => { setF({ ...f, ...o }); setError('') }
  const enter = async (kind, path, body, isNew) => {
    setBusy(kind); setError('')
    try { done(await api(path, body), isNew) } catch (x) { setError(x.message); setBusy('') }
  }
  const send = e => {
    e.preventDefault()
    const { name, username, password } = f
    if (!fresh) return username.trim() && password ? enter('form', '/login', { username, password }) : setError('Enter your user name and password')
    if (name.trim().length < 2) return setError('Enter your name')
    if (!/^[a-z0-9._]{3,30}$/i.test(username.trim())) return setError('The user name needs 3 to 30 letters, numbers, dots or underscores')
    if (password.length < 8) return setError('The password needs at least 8 characters')
    enter('form', '/signup', f, true)
  }
  return <main className="signin"><div>
    <div className="brand"><Logo size={40} /><b>KaamFlow</b></div>
    <form className="dialog" onSubmit={send} noValidate><h1>{fresh ? 'Create account' : 'Sign in'}</h1>
      {fresh && <><label htmlFor="name">Your name</label><span className="field"><input id="name" autoComplete="name" value={f.name} onChange={e => put({ name: e.target.value })} /></span></>}
      <label htmlFor="username">User name</label><span className="field"><input id="username" autoComplete="username" autoCapitalize="none" spellCheck="false" value={f.username} onChange={e => put({ username: e.target.value })} /></span>
      <label htmlFor="password">Password{fresh && <small>, at least 8 characters</small>}</label><span className="field"><input id="password" type="password" autoComplete={fresh ? 'new-password' : 'current-password'} value={f.password} onChange={e => put({ password: e.target.value })} /></span>
      {error && <p className="error" role="alert">{error}</p>}
      <Button busy={busy === 'form'}>{fresh ? 'Create account' : 'Sign in'}</Button>
      {signup && <button type="button" className="link" onClick={() => { setFresh(!fresh); setError('') }}>{fresh ? 'I already have an account' : 'New here? Create an account'}</button>}</form>
    {demo && <section><p>Just looking? Use a sample account. No password needed.</p><div className="two">
      <Button kind="onnavy" busy={busy === 'manager'} onClick={() => enter('manager', '/login/demo', { role: 'manager' })}><Inbox size={20} />{view ? 'View as manager' : 'Try as manager'}</Button>
      <Button kind="onnavy" busy={busy === 'customer'} onClick={() => enter('customer', '/login/demo', { role: 'customer' })}><Smartphone size={20} />Try as customer</Button></div></section>}
  </div></main>
}
