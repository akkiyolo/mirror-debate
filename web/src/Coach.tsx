import { useEffect, useRef, useState } from 'react'
import { del, get, post, postForm, saveVoice, savedVoice, SKILLS as NAMES, type Debate } from './api'
import Mic from './Mic'

const tagClass = (t: string) => (/strong/i.test(t) ? 'good' : /fallacy|ignored/i.test(t) ? 'bad' : 'warn')

/** One coached line: hear the better version in your own voice, then say it again and see the change. */
function Moment({ d, i, onUpdate }: { d: Debate; i: number; onUpdate: (d: Debate) => void }) {
  const m = d.coach!.moments[i]
  const tries = d.drills.filter((x) => x.moment === i), last = tries[tries.length - 1]
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')
  const [typed, setTyped] = useState('')
  const player = useRef<HTMLAudioElement | null>(null)
  useEffect(() => () => player.current?.pause(), [])
  const strong = /strong/i.test(m.tag)

  const hear = async () => {
    setBusy('hear'); setErr('')
    try {
      const { audio } = await post<{ audio: string }>(`/api/debates/${d.id}/moments/${i}/say`)
      player.current?.pause(); player.current = new Audio(audio); await player.current.play()
    } catch (e) { setErr((e as Error).message) } finally { setBusy('') }
  }
  const drill = async (part: Blob | string) => {
    player.current?.pause(); setBusy('drill'); setErr('')
    const f = new FormData()
    if (typeof part === 'string') f.append('text', part); else f.append('file', part, 'drill.wav')
    try { onUpdate(await postForm<Debate>(`/api/debates/${d.id}/moments/${i}/drill`, f)); setTyped('') }
    catch (e) { setErr((e as Error).message) } finally { setBusy('') }
  }

  return (
    <div className="moment">
      <div className="row between"><span className="mono note">Round {Math.ceil(m.turn / 2)}</span><span className={`tag ${tagClass(m.tag)}`}>{m.tag}</span></div>
      <div className="deva" style={{ fontSize: 18 }}>“{m.quote}”</div>
      {m.why && <div className="note deva" style={{ fontSize: 15 }}>{m.why}</div>}
      {!strong && m.better && (
        <div className="better">
          <div className="k">1 · HEAR YOURSELF SAY IT BETTER</div>
          <div className="deva" style={{ fontSize: 17, marginBottom: 12 }}>“{m.better}”</div>
          {d.voice_live && <button className="btn cyanbtn" onClick={hear} disabled={!!busy}>{busy === 'hear' ? 'Preparing your voice…' : 'Play in my voice'}</button>}
        </div>
      )}
      {!strong && (
        <div className="better">
          <div className="k">2 · NOW YOU SAY IT</div>
          <div className="row">
            <Mic max={30} label={tries.length ? 'Try again' : 'Record my new version'} disabled={!!busy} onDone={(w) => drill(w)} />
            <input className="own deva" style={{ flex: '1 1 180px', width: 'auto', padding: '12px 14px' }} aria-label="Type your new version" placeholder="or type it and press Enter" value={typed}
              disabled={!!busy} onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && typed.trim() && drill(typed)} />
          </div>
          {busy === 'drill' && <div className="note" style={{ marginTop: 12 }}>The coach is comparing both versions…</div>}
          {last && busy !== 'drill' && (
            <div className="result" aria-live="polite">
              <div className="ba"><span>{last.before}</span><em>→</em><span className={last.after > last.before ? 'up' : 'same'}>{last.after}</span></div>
              <div><div className="deva">“{last.said}”</div><div className="note deva" style={{ marginTop: 6 }}>{last.feedback}</div></div>
            </div>
          )}
        </div>
      )}
      {err && <div className="err" role="alert">{err}</div>}
    </div>
  )
}

export default function Coach({ id, go }: { id: string; go: (h: string) => void }) {
  const [d, setD] = useState<Debate | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const asked = useRef('')
  const report = () => {
    setBusy(true); setErr('')
    const go = () => post<Debate>(`/api/debates/${id}/coach`).then((x) => { setD(x); setBusy(false) }).catch((e: Error) => {
      if (/^Still working/.test(e.message) && asked.current === id) setTimeout(go, 1500)      // already being written
      else { setErr(e.message); setBusy(false) }
    })
    go()
  }

  useEffect(() => {
    get<Debate>(`/api/debates/${id}`).then((x) => {
      setD(x)
      if (!x.coach && x.turns.length && asked.current !== id) { asked.current = id; report() }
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
      {busy && <div className="empty">Your coach is reading every line of the debate. This usually takes 15 to 25 seconds.</div>}
      {err && <div className="err" role="alert">{err} {!c && <button className="btn" onClick={report}>Try again</button>}</div>}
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
              {c.moments.map((_, i) => <Moment key={i} d={d} i={i} onUpdate={setD} />)}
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
