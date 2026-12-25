import { useEffect, useState } from 'react'
import { del, get, post, saveVoice, savedVoice, type Debate } from './api'

const NAMES = { clarity: 'Clarity', evidence: 'Evidence', rebuttal: 'Rebuttal', logic: 'Logic' } as const
const tagClass = (t: string) => (/strong/i.test(t) ? 'good' : /fallacy|ignored/i.test(t) ? 'bad' : 'warn')

export default function Coach({ id, go }: { id: string; go: (h: string) => void }) {
  const [d, setD] = useState<Debate | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    get<Debate>(`/api/debates/${id}`).then((x) => {
      setD(x)
      if (!x.coach && x.turns.some((t) => t.who === 'user')) {
        setBusy(true)
        post<Debate>(`/api/debates/${id}/coach`).then(setD).catch((e) => setErr(e.message)).finally(() => setBusy(false))
      }
    }).catch((e) => setErr(e.message))
  }, [id])

  if (err && !d) return <div className="page"><div className="empty err">{err}</div></div>
  if (!d) return <div className="page"><div className="empty">Loading…</div></div>
  const c = d.coach
  const avg = c ? (Object.values(c.scores).reduce((a, b) => a + b, 0) / 4).toFixed(1) : null

  const deleteVoice = async () => {
    const v = savedVoice(); if (!v) return
    try { await del(`/api/voice/${v}`); saveVoice(null); go('#/') } catch (e) { setErr((e as Error).message) }
  }
  const rematch = async () => {
    try {
      const nd = await post<Debate>('/api/debates', { voice_id: savedVoice(), topic: d.topic, side: d.side, language: d.language, rounds: d.rounds, difficulty: d.difficulty })
      go(`#/stage/${nd.id}`)
    } catch (e) { setErr((e as Error).message) }
  }

  return (
    <div className="page">
      <section className="banner">
        <div style={{ flex: '1 1 480px' }}>
          <div className="eyebrow">Coach's corner · post-match breakdown</div>
          <h1 className="big">ROUND-BY-ROUND</h1>
          <p className="lead"><span className="deva">Motion: {d.topic}</span>{c ? ` · ${c.verdict}` : ''}</p>
        </div>
        {c && <div className="winner"><div className="note" style={{ color: 'var(--amber)', fontWeight: 600 }}>WINNER</div>
          <b>{c.winner === 'user' ? 'YOU' : c.winner === 'opponent' ? 'MIRROR YOU' : 'DRAW'}</b>
          <div className="mono note">Your average {avg} / 10</div></div>}
      </section>
      {busy && <div className="empty">Your coach is reading the debate…</div>}
      {err && <div className="err" role="alert">{err}</div>}
      {!c && !busy && !err && <div className="empty">No report yet: say at least one thing in the debate first.</div>}
      {c && (
        <>
          <div className="row between"><h2 className="h">SKILL SCORECARD</h2><span className="note">Scored by {c.judged_by}. An AI opinion, not a fact.</span></div>
          <div className="scores">
            {(Object.keys(NAMES) as (keyof typeof NAMES)[]).map((k) => (
              <div className="score" key={k}><div className="row"><span>{NAMES[k]}</span><span className="mono" style={{ color: 'var(--amber)' }}>{c.scores[k]}</span></div>
                <div className="meter"><i style={{ width: `${c.scores[k] * 10}%` }} /></div></div>
            ))}
            <div className="score"><div className="row"><span>Pace</span><span className="mono" style={{ color: 'var(--cyan)' }}>{d.pace_wpm ?? '—'}</span></div>
              <div className="note">{d.pace_wpm ? 'words per minute, measured from your recordings' : 'measured when you speak (not for typed turns)'}</div></div>
          </div>
          <div className="coachgrid">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <h2 className="h">YOUR ARGUMENTS</h2>
              {c.moments.length === 0 && <div className="empty">The coach did not single out any moment.</div>}
              {c.moments.map((m, i) => (
                <div className="moment" key={i}>
                  <div className="row between"><span className="mono note">Turn {Math.ceil(m.turn / 2) || m.turn}</span><span className={`tag ${tagClass(m.tag)}`}>{m.tag}</span></div>
                  <div className="deva" style={{ fontSize: 17 }}>“{m.quote}”</div>
                  {m.better && <div className="better"><div className="k">TRY SAYING IT LIKE THIS</div><div className="deva">{m.better}</div></div>}
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <section className="card"><h2 className="h" style={{ marginBottom: 16 }}>3 THINGS TO PRACTISE</h2>
                <ol className="tips">{c.practise.map((p, i) => <li key={i} className="deva">{p}</li>)}</ol></section>
              <button className="btn primary" onClick={rematch} disabled={!savedVoice()}>Rematch</button>
              <a className="btn" href="#/pick">New topic</a>
              <button className="btn danger" onClick={deleteVoice} disabled={!savedVoice()}>Delete my voice</button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
