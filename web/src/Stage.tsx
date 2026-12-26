import { useEffect, useRef, useState } from 'react'
import { get, post, postForm, saveVoice, SKILLS, turnSeconds, type Debate } from './api'
import { firstSeconds, playWithLevels, startRecording, type Recorder } from './audio'
import { Arrow } from './Go'
import Face from './Face'

const LEARN_AT = 12      // seconds of speech after which the voice is cloned, while the user is still talking
const LEARN_MIN = 6
type Phase = 'idle' | 'recording' | 'thinking' | 'speaking'
const fmt = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}`

/** Where your colour meets the mirror's. Each strip is one slice of the real sound, pushing into the other side. */
function Seam({ you, mir }: { you: number[] | null; mir: number[] | null }) {
  const lv = you ?? mir
  if (!lv) return (      // nobody is speaking: a still, stepped edge
    <div className="seam" aria-hidden="true">
      <i style={{ left: 'var(--x)', top: 0, width: '9%', height: '8%', background: 'var(--you)' }} />
      <i style={{ left: 'var(--x)', top: '8%', width: '4%', height: '6%', background: 'var(--you)' }} />
    </div>
  )
  return (
    <div className="seam" aria-hidden="true">
      {lv.map((v, i) => <i key={i} style={{ top: `${(i * 100) / lv.length}%`, height: `${100 / lv.length + 0.2}%`, width: `${v * 34}%`,
        ...(you ? { left: 'var(--x)', background: 'var(--you)' } : { right: 'calc(100% - var(--x))', background: 'var(--mir)' }) }} />)}
    </div>
  )
}

export default function Stage({ id, go }: { id: string; go: (h: string) => void }) {
  const [d, setD] = useState<Debate | null>(null)
  const [phase, setPhase] = useState<Phase>('idle')
  const [left, setLeft] = useState(turnSeconds(id))
  const [youLv, setYouLv] = useState<number[] | null>(null)
  const [mirLv, setMirLv] = useState<number[] | null>(null)
  const [err, setErr] = useState('')
  const [typed, setTyped] = useState('')
  const [unsent, setUnsent] = useState<Blob | null>(null)      // a recorded turn the server could not answer
  const [learning, setLearning] = useState<'' | 'busy' | 'ready'>('')
  const clone = useRef<Promise<void> | null>(null)
  const rec = useRef<Recorder | null>(null)
  const player = useRef<{ stop: () => void; level: () => number[] } | null>(null)
  const raf = useRef(0)
  const startedAt = useRef(0)
  const limit = turnSeconds(id)
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

  useEffect(() => { get<Debate>(`/api/debates/${id}`).then(setD).catch((e) => setErr(e.message)) }, [id])
  useEffect(() => () => { cancelAnimationFrame(raf.current); rec.current?.cancel(); player.current?.stop() }, [])

  // The first turn doubles as the voice sample. Consent was given on the previous screen.
  const learn = (sample: Blob) => {
    setLearning('busy')
    const f = new FormData()
    f.append('file', sample, 'voice.wav'); f.append('consent', 'true'); f.append('debate_id', id); f.append('language', d!.language)
    clone.current = postForm<{ id: string }>('/api/voice', f).then((v) => { saveVoice(v.id); setLearning('ready'); dispatchEvent(new Event('voice')) })
    clone.current.catch(() => { clone.current = null; setLearning('') })
  }
  const mustLearn = () => !!d?.needs_voice && learning !== 'ready'

  const loop = () => {
    if (rec.current) {
      if (!reduce) setYouLv(rec.current.level())
      const el = (performance.now() - startedAt.current) / 1000
      setLeft(Math.max(0, limit - el))
      if (el >= LEARN_AT && mustLearn() && !clone.current) learn(rec.current.soFar())
      if (el >= limit) { stopRec(); return }
    }
    if (player.current && !reduce) setMirLv(player.current.level())
    raf.current = requestAnimationFrame(loop)
  }

  const speak = (url: string) => {
    setPhase('speaking')
    player.current = playWithLevels(url, () => { player.current = null; setMirLv(null); setPhase('idle'); cancelAnimationFrame(raf.current) })
    cancelAnimationFrame(raf.current); raf.current = requestAnimationFrame(loop)
  }

  const after = (nd: Debate) => {
    setD(nd)
    // the coach starts reading while the opponent is still speaking
    if (nd.status === 'done') post(`/api/debates/${id}/coach`).catch(() => {})
    const last = nd.turns[nd.turns.length - 1]
    if (last?.who === 'opponent' && last.audio) speak(last.audio)
    else setPhase('idle')
  }

  const startRec = async () => {
    setErr(''); setUnsent(null)
    try {
      rec.current = await startRecording()
      startedAt.current = performance.now(); setLeft(limit); setPhase('recording')
      cancelAnimationFrame(raf.current); raf.current = requestAnimationFrame(loop)
    } catch {
      setErr('Microphone not available. Allow mic access, or type your turn.')
    }
  }

  const stopRec = async () => {
    const r = rec.current; if (!r) return
    rec.current = null; cancelAnimationFrame(raf.current); setYouLv(null); setPhase('thinking')
    const { wav, seconds } = await r.stop()
    if (seconds < 0.6) { setPhase('idle'); setErr('That was too short. Tap the mic and speak.'); return }
    setLeft(limit)
    if (mustLearn() && !clone.current && seconds < LEARN_MIN) {
      setPhase('idle'); setErr(`Speak for at least ${LEARN_MIN} seconds this first time, so Mirror You can learn your voice.`); return
    }
    send(wav)
  }

  const send = async (wav: Blob) => {
    setPhase('thinking'); setErr(''); setUnsent(null)
    const f = new FormData(); f.append('file', wav, 'turn.wav')
    try {
      if (mustLearn()) { if (!clone.current) learn(await firstSeconds(wav)); await clone.current }
      after(await postForm<Debate>(`/api/debates/${id}/turn`, f))
    }
    catch (e) { setErr((e as Error).message); setUnsent(wav); setPhase('idle') }
  }

  // Space bar = the mic button, unless you are typing or on another control
  const space = useRef(() => {})
  space.current = () => {
    if (phase === 'recording') stopRec()
    else if (phase === 'idle' && d?.status === 'live') startRec()
  }
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (e.code !== 'Space' || e.repeat || (e.target as HTMLElement).closest('input, button, a')) return
      e.preventDefault(); space.current()
    }
    addEventListener('keydown', f); return () => removeEventListener('keydown', f)
  }, [])

  const sendTyped = async () => {
    const t = typed.trim(); if (!t) return
    setPhase('thinking'); setErr('')
    try { const nd = await post<Debate>(`/api/debates/${id}/text-turn`, { text: t }); setTyped(''); after(nd) }
    catch (e) { setErr((e as Error).message); setPhase('idle') }
  }

  const finish = async () => {
    player.current?.stop(); rec.current?.cancel(); rec.current = null
    setPhase('thinking')
    try { if (d?.status === 'live') await post(`/api/debates/${id}/end`); go(`#/coach/${id}`) }
    catch (e) { setErr((e as Error).message); setPhase('idle') }
  }

  if (err && !d) return <div className="empty err">{err}</div>
  if (!d) return <div className="empty">Loading the stage…</div>

  const done = d.status === 'done', other = d.side === 'for' ? 'against' : 'for'
  const last = (who: string) => [...d.turns].reverse().find((t) => t.who === who)
  const mine = last('user'), theirs = last('opponent'), wait = theirs?.wait_ms
  const learnt = learning === 'ready'
  const state = phase === 'speaking' ? 'Speaking in your voice'
    : d.needs_voice && !learnt ? (learning ? 'Learning your voice…' : 'Waiting to hear you')
    : d.needs_voice && phase === 'recording' ? 'Got your voice. Keep going!'
    : phase === 'thinking' ? 'Preparing a rebuttal…' : phase === 'recording' ? 'Listening' : done ? 'Debate over' : 'Your turn'

  return (
    <main>
      <div className="strip d">
        <div className="note"><b>Round {Math.min(d.round + (done ? 0 : 1), d.rounds)} of {d.rounds}</b>
          {d.focus && <div style={{ color: 'var(--mir)' }}>Pressing your {SKILLS[d.focus].toLowerCase()}</div>}</div>
        <h1 className="t">{d.topic}</h1>
        <div className={`timer x1 num ${phase === 'recording' && left <= 10 ? 'low' : ''}`} aria-label="Time left in your turn">{fmt(left)}</div>
      </div>
      <div className={`arena ${phase === 'recording' ? 'you-on' : phase === 'speaking' ? 'mir-on' : ''}`}>
        <div className="ground" /><Seam you={youLv} mir={mirLv} />
        <Face levels={youLv ?? mirLv} turn={phase === 'recording' ? -0.42 : phase === 'speaking' ? 0.42 : undefined} />
        <section className="half you" aria-label="You">
          <div><h2>You</h2><div className="stance">argue {d.side}{d.pace_wpm ? `, ${d.pace_wpm} words a minute` : ''}</div></div>
          <div className="saying">{mine ? mine.text : d.needs_voice ? 'You open. Make your first point: your mirror learns your voice while you talk.' : 'You open. Make your first point.'}</div>
          <div className="end">
            {err && <div className="err" role="alert" style={{ maxWidth: 430 }}>{err}
              {unsent && <> Your round is safe. <button className="btn sun" onClick={() => send(unsent)}>Send again</button></>}</div>}
            {done ? <button className="mic x1" style={{ fontSize: 42 }} onClick={finish} disabled={phase === 'thinking'}><span>See your coach</span><Arrow /></button> : <>
              <button className={`mic x1 ${phase === 'recording' ? 'rec' : ''}`} disabled={phase === 'thinking' || phase === 'speaking'}
                onClick={() => (phase === 'recording' ? stopRec() : startRec())} aria-label={phase === 'recording' ? 'Stop and send your turn' : 'Start speaking'}>
                <span>{phase === 'recording' ? 'Send' : 'Speak'}</span>
                <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="4.5" aria-hidden="true"><circle cx="24" cy="24" r="21" />
                  {phase === 'recording' ? <path d="M17 17h14v14H17z" fill="currentColor" stroke="none" /> : <circle cx="24" cy="24" r="8" fill="currentColor" stroke="none" />}</svg>
              </button>
              {!d.needs_voice && <div className="typed">
                <input aria-label="Type your turn instead" placeholder="Or type your turn" value={typed}
                  onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && phase === 'idle' && sendTyped()} disabled={phase !== 'idle'} />
                <button className="btn" onClick={sendTyped} disabled={phase !== 'idle' || !typed.trim()}>Send</button></div>}
              <div className="row between" style={{ maxWidth: 430 }}><span className="note">Up to {limit} s. Space bar works too.</span>
                {d.round > 0 && <button className="btn quiet" onClick={finish} disabled={phase === 'thinking'}>End debate</button>}</div>
            </>}
          </div>
        </section>
        <section className="half mirror" aria-label="Mirror You">
          <div><h2>Mirror</h2><div className="stance">argues {other}, {d.difficulty}</div></div>
          {theirs && <div className="saying">{theirs.text}</div>}
          <div className="end">
            <div className="state" aria-live="polite">{state}</div>
            <div className="row"><span className="note">{wait ? `Answered in ${(wait / 1000).toFixed(1)} s. ` : ''}Sarvam 105B argues in your cloned voice.</span>
              {theirs?.audio && <button className="btn" onClick={() => speak(theirs.audio!)} disabled={phase !== 'idle'}>Replay</button>}</div>
          </div>
        </section>
      </div>
      {d.turns.length > 2 && <section className="band d"><h2 style={{ marginBottom: 28 }}>Everything said</h2>
        <div className="said">{d.turns.map((t) => (
          <div key={t.id} className={t.who === 'user' ? 'y' : 'p'}>{t.text}
            {t.audio && <div><button className="btn quiet" onClick={() => speak(t.audio!)} disabled={phase !== 'idle'}>Replay</button></div>}</div>))}</div></section>}
    </main>
  )
}
