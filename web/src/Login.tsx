import { useState, type FormEvent } from 'react'
import { post, saveVoice } from './api'
import Face from './Face'

/** Log in or make an account. The rest of the app opens where the person was going. */
export default function Login({ onIn }: { onIn: (name: string) => void }) {
  const [fresh, setFresh] = useState(true)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { const u = await post<{ name: string }>(`/api/auth/${fresh ? 'signup' : 'login'}`, { name, password }); saveVoice(null); onIn(u.name) }
    catch (x) { setErr((x as Error).message); setBusy(false) }
  }
  return (
    <main className="gate">
      <Face />
      <form onSubmit={submit}>
        <h1 className="x1">{fresh ? 'Sign up' : 'Log in'}</h1>
        <label>Username<input className="own" value={name} onChange={(e) => setName(e.target.value)} autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={40} required autoFocus /></label>
        <label>Password<input className="own" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={fresh ? 'new-password' : 'current-password'} minLength={fresh ? 8 : undefined} maxLength={200} required /></label>
        {fresh && <p className="note">At least 8 characters. It cannot be reset, so keep it safe.</p>}
        {err && <div className="err" role="alert">{err}</div>}
        <button className="btn" disabled={busy}>{busy ? 'One moment…' : fresh ? 'Make my account' : 'Log in'}</button>
        <button type="button" className="btn quiet" onClick={() => { setFresh(!fresh); setErr('') }}>{fresh ? 'I already have an account' : 'I need an account'}</button>
      </form>
      <p>Your voice, your debates and your scores open only with your login.</p>
    </main>
  )
}
