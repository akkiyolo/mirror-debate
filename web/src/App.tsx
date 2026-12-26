import { useEffect, useState } from 'react'
import { del, get, post, saveVoice, SKILLS, type Skill, type Voice } from './api'
import Setup from './Setup'
import Pick from './Pick'
import Stage from './Stage'
import Coach from './Coach'
import Go from './Go'
import Face from './Face'
import Login from './Login'

type Row = { id: string; topic: string; side: string; status: string; is_mock: number; created: number; scores: Record<Skill, number> | null }

function useHash() {
  const [h, set] = useState(location.hash || '#/')
  useEffect(() => { const f = () => set(location.hash || '#/'); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  return h
}

/** Coach scores over time: only debates that were really coached. */
function Progress({ rows }: { rows: Row[] }) {
  const done = rows.filter((r) => r.scores).reverse()
  if (!done.length) return null
  const last = done[done.length - 1].scores!, keys = Object.keys(SKILLS) as Skill[]
  const weak = keys.reduce((a, b) => (last[b] < last[a] ? b : a))
  return (
    <section className="band y">
      <div className="row between"><h2>Your progress</h2>
        <span className="note">Work on <b>{SKILLS[weak].toLowerCase()}</b> next. Mirror You will press you on it.</span></div>
      <div className="prog">
        {keys.map((k) => (
          <div key={k}>
            <b>{SKILLS[k]}</b><span className="n x1 num">{last[k]}</span>
            {done.length > 1 && last[k] !== done[done.length - 2].scores![k] && <span className="note">was {done[done.length - 2].scores![k]}</span>}
            <div className="spark" role="img" aria-label={`${SKILLS[k]} scores: ${done.map((r) => r.scores![k]).join(', ')}`}>
              {done.slice(-8).map((r) => <i key={r.id} style={{ height: `${Math.max(4, r.scores![k] * 10)}%` }} />)}</div>
          </div>
        ))}
      </div>
      <p className="note" style={{ marginTop: 14 }}>One bar per coached debate, oldest first. Scores out of 10 from an AI judge.</p>
    </section>
  )
}

function Home({ me, voice, onDeleted }: { me: string | null; voice: Voice | null; onDeleted: () => void }) {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { setRows(null); if (me) get<Row[]>('/api/debates').then(setRows).catch((e) => setErr(e.message)) }, [me])
  const remove = async () => {
    if (!voice) return
    try { await del(`/api/voice/${voice.id}`); saveVoice(null); onDeleted() } catch (e) { setErr((e as Error).message) }
  }
  return (
    <main>
      <section className="hero">
        <i className="s" style={{ left: '78%', right: 0, top: 0, bottom: 0 }} />
        <Face />
        <h1 style={{ font: 'inherit' }} aria-label="Argue with yourself">
          <span className="w w1 x1">Argue</span><span className="w w2 x1">with</span><span className="w w3 x1">yourself</span>
        </h1>
        <div className="say"><p>Make your point out loud. An AI answers back in your own voice, then a coach shows you how to argue it better.</p><a className="btn" href="#/pick">Start a debate</a></div>
      </section>
      <Go tone="y" href="#/pick">Start a debate</Go>
      {err && <div className="err">{err}</div>}
      <section className="band p row between">
        {voice && !voice.deleted ? <>
          <div><h2>Your voice is ready</h2><p className="note">From a {voice.seconds.toFixed(1)} s sample, {voice.language}{voice.is_mock ? ', MOCK' : ''}</p></div>
          <div className="row"><a className="btn" href="#/setup">Record it again</a><button className="btn quiet" onClick={remove}>Delete my voice</button></div>
        </> : <>
          <h2>No recording needed</h2>
          <p style={{ maxWidth: 480, fontWeight: 600 }}>It learns your voice while you make your first point. You can delete it any time.</p>
        </>}
      </section>
      {rows && <Progress rows={rows} />}
      {rows && rows.length > 0 && <section style={{ padding: '56px 0' }}>
        <h2 style={{ padding: '0 32px 24px' }}>Past debates</h2>
        {rows.map((r) => (
          <a className="hrow" key={r.id} href={r.status === 'done' ? `#/coach/${r.id}` : `#/stage/${r.id}`}>
            <span>{r.topic}</span>
            <span className="note">{new Date(r.created * 1000).toLocaleDateString()}, you argued {r.side}{r.is_mock ? ', MOCK' : ''}</span>
            <span className="note">{r.status === 'done' ? 'Report' : 'Continue'}</span>
          </a>
        ))}
      </section>}
    </main>
  )
}

export default function App() {
  const hash = useHash()
  const [, screen, id] = hash.split('/')
  const [voice, setVoice] = useState<Voice | null>(null)
  const [mock, setMock] = useState(false)
  const [me, setMe] = useState<string | null | undefined>()       // undefined: still asking
  const go = (h: string) => { location.hash = h }
  const loadVoice = () => {
    if (!me) { setVoice(null); return }
    get<Voice | null>('/api/voice').then((x) => { saveVoice(x?.id ?? null); setVoice(x) }).catch(() => setVoice(null))
  }
  useEffect(loadVoice, [hash, me])
  useEffect(() => {
    get<{ mock: boolean }>('/api/health').then((h) => setMock(h.mock)).catch(() => {})
    get<{ name: string } | null>('/api/auth/me').then((u) => setMe(u?.name ?? null)).catch(() => setMe(null))
    const out = () => setMe(null)
    addEventListener('signedout', out); return () => removeEventListener('signedout', out)
  }, [])
  const logout = async () => { await post('/api/auth/logout').catch(() => {}); saveVoice(null); setMe(null); go('#/') }
  useEffect(() => { addEventListener('voice', loadVoice); return () => removeEventListener('voice', loadVoice) }, [me])      // learnt mid-debate
  const s = screen || ''
  const nav: [string, string, string][] = [['#/', 'Home', ''], ['#/pick', 'Debate', 'pick'], ['#/setup', 'My voice', 'setup']]

  return (
    <>
      {mock && <div className="mockbar">MOCK MODE: no Sarvam calls. Transcripts, replies and scores are fake test data.</div>}
      <header className="top">
        <a className="logo" href="#/">Mirror <i aria-hidden="true">Mirror</i> Debate</a>
        <nav className="nav" aria-label="Main">{nav.map(([h, l, k]) => <a key={h} href={h} aria-current={k === s ? 'page' : undefined}>{l}</a>)}</nav>
        {me ? <span className="me"><span>{voice ? 'Voice ready' : 'No voice yet'}</span><span>{me}</span><button onClick={logout}>Log out</button></span> : <a href="#/login">Log in</a>}
      </header>
      {me === undefined ? null
        : !me && s ? <Login onIn={(n) => { setMe(n); if (s === 'login') go('#/') }} />
        : s === 'setup' ? <Setup go={go} />
        : s === 'pick' ? <Pick go={go} />
        : s === 'stage' && id ? <Stage id={id} go={go} />
        : s === 'coach' && id ? <Coach id={id} go={go} />
        : <Home me={me} voice={voice} onDeleted={loadVoice} />}
    </>
  )
}
