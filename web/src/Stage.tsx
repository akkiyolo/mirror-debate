import { useEffect, useRef, useState } from 'react'
import { get, post, postForm, saveVoice, SKILLS, turnSeconds, type Debate } from './api'
import { firstSeconds, playWithLevels, startRecording, type Recorder } from './audio'
import Bars from './Bars'

const LEARN_AT = 12      // seconds of speech after which the voice is cloned, while the user is still talking
const LEARN_MIN = 6
type Phase = 'idle' | 'recording' | 'thinking' | 'speaking'
const fmt = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}`

function Person({ who }: { who: 'you' | 'mirror' }) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" style={who === 'mirror' ? { transform: 'scaleX(-1)' } : undefined}>
      <circle cx="12" cy="8" r="4" /><path d="M4 20c0-4 4-6 8-6s8 2 8 6z" />
    </svg>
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
    clone.current = postForm<{ id: string }>('/api/voice', f).then((v) => { saveVoice(v.id); setLearning('ready') })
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
      setErr('Microphone not available. Allow mic access, or type your turn below.')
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

  if (err && !d) return <div className="page"><div className="empty err">{err}</div></div>
  if (!d) return <div className="page"><div className="empty">Loading the stage…</div></div>

  const done = d.status === 'done'
  const youSide = d.side === 'for' ? 'FOR' : 'AGAINST', mirSide = d.side === 'for' ? 'AGAINST' : 'FOR'
  const label = { idle: done ? 'debate over' : 'your turn', recording: 'listening…', thinking: 'thinking…', speaking: 'speaking…' }[phase]
  const lastWait = [...d.turns].reverse().find((t) => t.wait_ms)?.wait_ms
  const lastUser = [...d.turns].reverse().find((t) => t.who === 'user')

  return (
    <div className="page wide">
      <div className="stagebar">
        <div className="row"><span className="pill">Round {Math.min(d.round + (done ? 0 : 1), d.rounds)} of {d.rounds}</span>
          <span className="pill">{d.difficulty}</span>
          {d.focus && <span className="pill live" style={{ color: 'var(--amber)' }}>Pressing your {SKILLS[d.focus].toLowerCase()}</span>}</div>
        <div className="motion"><div className="k">LIVE MOTION · {d.language.toUpperCase()}</div><div className="t">{d.topic}</div></div>
        <div className={`timer ${phase === 'recording' && left <= 10 ? 'low' : ''}`} aria-label="Time left in your turn">
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: phase === 'recording' ? '#FFB347' : '#4A454E' }} />{fmt(left)}
        </div>
      </div>

      <div className="stage">
        <section className={`side-panel you ${phase === 'speaking' ? 'dim' : ''}`} aria-label="You">
          <div className="who" style={{ color: 'var(--amber)' }}>
            <span className="av"><Person who="you" /></span>
            <span><b>YOU</b><small>Live mic</small></span>
            <span className="stance" style={{ background: 'var(--amber)', color: 'var(--on-amber)' }}>{youSide}</span>
          </div>
          <div style={{ marginTop: 'auto' }} />
          <Bars levels={youLv} color="#FFB347" label="Your live microphone level" />
          <button className={`mic ${phase === 'recording' ? 'rec' : ''}`} disabled={done || phase === 'thinking' || phase === 'speaking'}
            onClick={() => (phase === 'recording' ? stopRec() : startRec())} aria-label={phase === 'recording' ? 'Stop and send your turn' : 'Start speaking'}>
            <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
              {phase === 'recording' ? <rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor" /> : <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></>}
            </svg>
            {phase === 'recording' ? 'TAP TO SEND' : 'TAP TO SPEAK'}
          </button>
          <div className="note" style={{ textAlign: 'center' }}>Up to {limit} s per turn · or press Space</div>
          <div style={{ marginBottom: 'auto' }} />
          <div className="foot"><span style={{ color: 'var(--amber)' }}>{done ? 'Debate over' : phase === 'recording' ? 'Your turn' : 'Ready'}</span>
            <span className="mono note">{d.pace_wpm ? `${d.pace_wpm} words/min` : lastUser ? '' : 'pace: after your first turn'}</span></div>
        </section>

        <section className="center" aria-label="Transcript">
          <div className="statebar"><span className="pill" aria-live="polite">{label}</span></div>
          <div className="transcript">
            {d.turns.length === 0 && <div className="note" style={{ textAlign: 'center', padding: 24 }}>{d.needs_voice ? 'You open. Make your first point: Mirror You learns your voice while you talk.' : 'You open. Make your first point.'}</div>}
            {d.turns.map((t) => (
              <div key={t.id} className={`bub ${t.who === 'user' ? 'you' : 'mirror'}`}>
                <div className="m"><span>{t.who === 'user' ? 'YOU' : 'MIRROR YOU'} · TURN {Math.ceil(t.n / 2)}</span>
                  {t.seconds ? <span className="mono">{fmt(t.seconds)}</span> : null}</div>
                <div className="x">{t.text}</div>
                {t.audio && <button className="btn" style={{ minHeight: 36, padding: '0 12px', alignSelf: 'flex-end', fontSize: 13 }}
                  onClick={() => speak(t.audio!)} disabled={phase !== 'idle'}>Replay</button>}
              </div>
            ))}
          </div>
          {!done && !d.needs_voice && (
            <div className="typed">
              <input aria-label="Type your turn instead" placeholder="No mic? Type your turn…" className="deva" value={typed}
                onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && phase === 'idle' && sendTyped()} disabled={phase !== 'idle'} />
              <button className="btn" onClick={sendTyped} disabled={phase !== 'idle' || !typed.trim()}>Send</button>
            </div>
          )}
          {err && <div className="err" role="alert" style={{ position: 'relative', zIndex: 1 }}>{err}
            {unsent && <> Your round is safe. <button className="btn" style={{ minHeight: 36 }} onClick={() => send(unsent)}>Send again</button></>}</div>}
          <div className="controls">
            {done ? <button className="btn primary" onClick={finish}>See your coach report</button>
              : <button className="btn danger" onClick={finish} disabled={d.round === 0}>End debate</button>}
          </div>
        </section>

        <section className={`side-panel mirror ${phase === 'recording' ? 'dim' : ''}`} aria-label="Mirror You">
          <div className="who" style={{ color: 'var(--cyan)' }}>
            <span className="stance" style={{ background: 'var(--cyan)', color: 'var(--on-cyan)', marginLeft: 0, marginRight: 'auto' }}>{mirSide}</span>
            <span style={{ textAlign: 'right' }}><b>MIRROR YOU</b><small>AI opponent · {d.difficulty}</small></span>
            <span className="av"><Person who="mirror" /></span>
          </div>
          <div style={{ marginTop: 'auto' }} />
          <Bars levels={mirLv} color="#5CE1E6" label="Mirror You's voice level" />
          <div className="row" style={{ justifyContent: 'center' }}>
            <span className="pill ok">{phase === 'speaking' ? 'Speaking in your voice' : d.needs_voice && learning !== 'ready' ? (learning ? 'Learning your voice…' : 'Waiting to hear you') : d.needs_voice && phase === 'recording' ? 'Got your voice. Keep going!' : phase === 'thinking' ? 'Preparing a rebuttal…' : 'Speaks in your cloned voice'}</span>
          </div>
          <div style={{ marginBottom: 'auto' }} />
          <div className="foot"><span className="note">Sarvam 105B argues · your voice speaks{lastWait ? ` · answered in ${(lastWait / 1000).toFixed(1)} s` : ''}</span>
            <span style={{ color: 'var(--cyan)' }}>{phase === 'speaking' ? 'On air' : 'Standing by'}</span></div>
        </section>
      </div>
    </div>
  )
}
