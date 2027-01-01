// Talks to the FastAPI server. In the demo build, demo.js answers instead.
const DEMO = import.meta.env.VITE_DEMO
const demo = DEMO ? import('./demo.js') : null

// Other parts of the app listen for this when a session ends.
export const signedOut = new EventTarget()

export async function api(path, body, method = body ? 'POST' : 'GET') {
  if (DEMO) return (await demo).handle(method, path, body)
  let r
  try {
    r = await fetch('/api' + path, { method, headers: body && { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) })
  } catch {
    throw new Error('We could not reach the server. Check your connection and try again.')
  }
  const data = await r.json().catch(() => null)
  if (r.status === 401 && path !== '/login') signedOut.dispatchEvent(new Event('out'))
  if (!r.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Something in the form is not right. Check it and try again.')
  return data
}
