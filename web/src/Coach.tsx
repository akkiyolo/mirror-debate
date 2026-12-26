import { useEffect, useRef, useState } from 'react'
import { del, get, post, postForm, saveVoice, savedVoice, SKILLS as NAMES, type Debate } from './api'
import Mic from './Mic'
import Go, { Arrow } from './Go'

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
    <article className="moment">
      <div className="y" style={strong ? { gridColumn: '1 / -1' } : undefined}>
        <div className="k">You said, round {Math.ceil(m.turn / 2)}: {m.tag.toLowerCase()}</div>
        <div className="q">“{m.quote}”</div>
        {m.why && <div style={{ fontWeight: 500 }}>{m.why}</div>}
      </div>
      {!strong && <div className="p">
        <div className="k">You, but better</div>
        {m.better && <div className="q">“{m.better}”</div>}
        {m.better && d.voice_live && <button className="btn" onClick={hear} disabled={!!busy}>{busy === 'hear' ? 'Preparing your voice…' : 'Play in my voice'}</button>}
      </div>}
      {!strong && <div className="try">
        <div className="k">Now you say it</div>
        <div className="row" style={{ width: '100%' }}>
          <Mic max={30} label={tries.length ? 'Try again' : 'Record my new version'} disabled={!!busy} onDone={(w) => drill(w)} />
          <input className="own" aria-label="Type your new version" placeholder="Or type it and press Enter" value={typed}
            disabled={!!busy} onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && typed.trim() && drill(typed)} />
        </div>
        {busy === 'drill' && <div className="note">The coach is comparing both versions…</div>}
        {last && busy !== 'drill' && (
          <div className="result" aria-live="polite">
            <div className="ba x1 num"><span>{last.before}</span><Arrow /><span className={last.after > last.before ? 'up' : ''}>{last.after}</span></div>
            <div><div style={{ fontSize: 24 }}>“{last.said}”</div><div className="note" style={{ marginTop: 8 }}>{last.feedback}</div></div>
          </div>
        )}
        {err && <div className="err" role="alert">{err}</div>}
      </div>}
    </article>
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

  if (err && !d) return <div className="empty err">{err}</div>
  if (!d) return <div className="empty">Loading…</div>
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
    <main>
      <section className={c?.winner === 'user' ? 'y' : 'p'}>
        <h1 className={`won x1 ${c?.winner === 'draw' ? 'd' : ''}`}>{!c ? 'The coach' : c.winner === 'user' ? 'You won' : c.winner === 'opponent' ? 'Mirror won' : 'A draw'}</h1>
        <div style={{ padding: '20px 32px 40px' }} className="split">
          <p style={{ fontSize: 26, fontWeight: 700, lineHeight: 1.35 }}>{d.topic}</p>
          {c && <p style={{ fontSize: 22, fontWeight: 600 }}>{c.verdict}</p>}
          {busy && <p style={{ fontSize: 22, fontWeight: 600 }}>Your coach is reading every line of the debate. This usually takes 15 to 25 seconds.</p>}
          {!c && !busy && !err && <p style={{ fontSize: 22, fontWeight: 600 }}>No report yet: say at least one thing in the debate first.</p>}
        </div>
      </section>
      {err && <div className="err" role="alert">{err} {!c && <button className="btn sun" onClick={report}>Try again</button>}</div>}
      {c && <>
        <section className="scores" aria-label="Skill scorecard">
          {(Object.keys(NAMES) as (keyof typeof NAMES)[]).map((k) => (
            <div className="score" key={k} style={{ background: 'var(--you)', color: 'var(--ink)' }}><i className="fill" style={{ height: `${c.scores[k] * 10}%` }} />
              <b>{NAMES[k]}</b><span className="n x1 num">{c.scores[k]}</span></div>
          ))}
          <div className="score"><b>Words a minute</b>{d.pace_wpm ? <span className="n x1 num">{d.pace_wpm}</span> : <span className="note">Measured when you speak, not for typed turns.</span>}</div>
        </section>
        <p className="note" style={{ padding: '14px 32px 0' }}>Out of 10, average {avg}. Scored by {c.judged_by}. An AI opinion, not a fact.</p>
        <h2 style={{ padding: '64px 32px 28px' }}>{c.moments.length ? 'Say it better' : 'The coach did not single out any line'}</h2>
        {c.moments.map((_, i) => <Moment key={i} d={d} i={i} onUpdate={setD} />)}
        {c.practise.length > 0 && <section className="band p"><h2>Practise this</h2><ol className="tips">{c.practise.map((p, i) => <li key={i}>{p}</li>)}</ol></section>}
        <Go tone="y" onClick={rematch} disabled={!savedVoice()}>Rematch</Go>
        <div className="band row between"><a className="btn sun" href="#/pick">New topic</a>
          <button className="btn quiet" onClick={deleteVoice} disabled={!savedVoice()}>Delete my voice</button></div>
      </>}
    </main>
  )
}
