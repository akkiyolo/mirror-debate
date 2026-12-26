import { useEffect, useState } from 'react'
import { del, get, saveVoice, SKILLS, type Skill, type Voice } from './api'
import Setup from './Setup'
import Pick from './Pick'
import Stage from './Stage'
import Coach from './Coach'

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
    <section className="card">
      <div className="row between" style={{ marginBottom: 18 }}><h2 className="h">YOUR PROGRESS</h2>
        <span className="note">Work on <b style={{ color: 'var(--amber)' }}>{SKILLS[weak].toLowerCase()}</b> next. Mirror You will press you on it.</span></div>
      <div className="prog">
        {keys.map((k) => (
          <div key={k}>
            <div className="row between"><b>{SKILLS[k]}</b><span className="mono" style={{ color: 'var(--amber)' }}>
              {done.length > 1 && last[k] !== done[done.length - 2].scores![k] ? `${done[done.length - 2].scores![k]} → ` : ''}{last[k]}</span></div>
            <div className="spark" role="img" aria-label={`${SKILLS[k]} scores: ${done.map((r) => r.scores![k]).join(', ')}`}>
              {done.slice(-12).map((r) => <i key={r.id} style={{ height: `${Math.max(4, r.scores![k] * 10)}%` }} />)}</div>
          </div>
        ))}
      </div>
      <div className="note" style={{ marginTop: 12 }}>One bar per coached debate, oldest first. Scores out of 10 from an AI judge.</div>
    </section>
  )
}

function Home({ voice, onDeleted }: { voice: Voice | null; onDeleted: () => void }) {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { get<Row[]>('/api/debates').then(setRows).catch((e) => setErr(e.message)) }, [])
  const remove = async () => {
    if (!voice) return
    try { await del(`/api/voice/${voice.id}`); saveVoice(null); onDeleted() } catch (e) { setErr((e as Error).message) }
  }
  return (
    <div className="page">
      <div><div className="eyebrow dot">You vs you</div><h1 className="big">MIRROR DEBATE</h1>
        <p className="lead">Practise debating against an opponent that speaks in your own voice, then get coached on every argument.</p></div>
      <section className="card row between">
        {voice && !voice.deleted ? (
          <>
            <div><div style={{ fontWeight: 600, fontSize: 18 }}>Your mirror is ready</div>
              <div className="note">Cloned from a {voice.seconds.toFixed(1)} s sample · {voice.language}{voice.is_mock ? ' · MOCK' : ''}</div></div>
            <div className="row"><a className="btn primary" href="#/pick">Start a debate</a><a className="btn" href="#/setup">Re-record</a>
              <button className="btn danger" onClick={remove}>Delete my voice</button></div>
          </>
        ) : (
          <>
            <div><div style={{ fontWeight: 600, fontSize: 18 }}>No mirror yet</div><div className="note">Just start: it learns your voice while you make your first point.</div></div>
            <a className="btn primary" href="#/pick">Start a debate</a>
          </>
        )}
      </section>
      {rows && <Progress rows={rows} />}
      <h2 className="h">PAST DEBATES</h2>
      {err && <div className="err">{err}</div>}
      {!rows ? <div className="empty">Loading…</div> : rows.length === 0 ? <div className="empty">No debates yet.</div> : (
        <div className="hist">
          {rows.map((r) => (
            <a className="hrow" key={r.id} href={r.status === 'done' ? `#/coach/${r.id}` : `#/stage/${r.id}`}>
              <span className="deva" style={{ fontSize: 17 }}>{r.topic}</span>
              <span className="note">{new Date(r.created * 1000).toLocaleDateString()} · you argued {r.side.toUpperCase()}{r.is_mock ? ' · MOCK' : ''}</span>
              <span className="pill">{r.status === 'done' ? 'Report' : 'Continue'}</span>
            </a>
          ))}
        </div>
      )}
    </div>
  )
}

export default function App() {
  const hash = useHash()
  const [, screen, id] = hash.split('/')
  const [voice, setVoice] = useState<Voice | null>(null)
  const [mock, setMock] = useState(false)
  const go = (h: string) => { location.hash = h }
  const loadVoice = () => {
    get<Voice | null>('/api/voice').then((x) => { saveVoice(x?.id ?? null); setVoice(x) }).catch(() => setVoice(null))
  }
  useEffect(() => { loadVoice(); get<{ mock: boolean }>('/api/health').then((h) => setMock(h.mock)).catch(() => {}) }, [hash])
  const s = screen || ''
  const nav: [string, string, string][] = [['#/', 'Home', ''], ['#/setup', 'Voice Setup', 'setup'], ['#/pick', 'Pick the Fight', 'pick'],
    ['#/stage', 'Stage', 'stage'], ['#/coach', "Coach's Corner", 'coach']]

  return (
    <>
      {mock && <div className="mockbar">MOCK MODE: no Sarvam calls. Transcripts, replies and scores are fake test data.</div>}
      <header className="top">
        <a className="logo" href="#/"><i aria-hidden="true" />MIRROR DEBATE</a>
        <nav className="nav" aria-label="Main">
          {nav.filter(([, , k]) => !(k === 'stage' || k === 'coach') || s === k).map(([h, l, k]) =>
            <a key={h} href={k === s && id ? `#/${k}/${id}` : h} aria-current={k === s ? 'page' : undefined}>{l}</a>)}
        </nav>
        {voice ? <span className="pill ok">Mirror voice active</span> : <span className="pill">No voice yet</span>}
      </header>
      {s === 'setup' ? <Setup go={go} />
        : s === 'pick' ? <Pick go={go} />
        : s === 'stage' && id ? <Stage id={id} go={go} />
        : s === 'coach' && id ? <Coach id={id} go={go} />
        : <Home voice={voice} onDeleted={loadVoice} />}
    </>
  )
}
