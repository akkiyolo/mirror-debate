import { useState } from 'react'
import Go from './Go'
import { post, savedVoice, setTurnSeconds, type Debate } from './api'

const TOPICS = [
  'क्या स्कूल यूनिफॉर्म ज़रूरी है?',
  'Should homework be banned?',
  'Work from home is better than the office',
  'क्या AI से रोज़गार कम होंगे?',
  "Cricket shouldn't overshadow other sports",
  'क्या कॉलेज डिग्री अब भी ज़रूरी है?',
]

function seg<T extends string | number>(val: T, set: (v: T) => void, opts: [T, string][], label: string) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {opts.map(([k, l]) => <button key={String(k)} aria-pressed={val === k} onClick={() => set(k)}>{l}</button>)}
    </div>
  )
}

export default function Pick({ go }: { go: (h: string) => void }) {
  const [topic, setTopic] = useState(TOPICS[0])
  const [own, setOwn] = useState('')
  const [side, setSide] = useState<'for' | 'against'>('for')
  const [language, setLanguage] = useState('hinglish')
  const [rounds, setRounds] = useState(3)
  const [difficulty, setDifficulty] = useState('sharp')
  const [secs, setSecs] = useState(60)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const voice = savedVoice()
  const [fresh, setFresh] = useState(false)       // learn the voice again even though one is saved
  const [consent, setConsent] = useState(false)
  const live = !voice || fresh

  const motion = own.trim() || topic
  const start = async () => {
    setBusy(true); setErr('')
    try {
      const d = await post<Debate>('/api/debates', { voice_id: live ? null : voice, topic: motion, side, language, rounds, difficulty })
      setTurnSeconds(d.id, secs); go(`#/stage/${d.id}`)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <main>
      <section style={{ padding: '40px 0 48px' }}>
        <h1 style={{ padding: '0 32px 22px', fontSize: 22, fontWeight: 700 }}>Choose a motion</h1>
        <div className="motions">
          {TOPICS.map((t) => <button key={t} className="topic" aria-pressed={!own.trim() && topic === t} onClick={() => { setTopic(t); setOwn('') }}>{t}</button>)}
        </div>
        <input className="ownline" aria-label="Your own topic" value={own} maxLength={200} onChange={(e) => setOwn(e.target.value)} placeholder="Or type your own, in Hindi, English or Hinglish" />
      </section>
      <section className="duel" role="group" aria-label="Your side">
        {(['for', 'against'] as const).map((x) => (
          <button key={x} aria-pressed={side === x} onClick={() => setSide(x)}><span>{side === x ? 'You argue' : 'Your mirror argues'}</span><b className="x1">{x}</b></button>
        ))}
      </section>
      <section className="band rules" style={{ background: 'var(--cream)', color: 'var(--ink)' }}>
        <div><div className="k">Language</div>{seg<string>(language, setLanguage, [['hindi', 'Hindi'], ['english', 'English'], ['hinglish', 'Hinglish']], 'Language')}</div>
        <div><div className="k">Rounds</div>{seg<number>(rounds, setRounds, [[3, '3'], [5, '5'], [7, '7']], 'Rounds')}</div>
        <div><div className="k">Opponent</div>{seg<string>(difficulty, setDifficulty, [['friendly', 'Friendly'], ['sharp', 'Sharp'], ['ruthless', 'Ruthless']], 'Difficulty')}</div>
        <div><div className="k">Each turn</div>{seg<number>(secs, setSecs, [[30, '30 s'], [60, '60 s']], 'Time per turn')}</div>
      </section>
      <section className="band p split">
        <div><h2>{live ? 'It learns your voice as you talk' : 'It has your voice'}</h2>
          {voice && <button className="btn quiet" onClick={() => setFresh(!fresh)}>{fresh ? 'Use my saved voice' : 'Learn it again live'}</button>}</div>
        {live ? <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <label className="check"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>I will be the one speaking, and I agree to my voice being cloned for this app.</span></label>
          <p className="note">Make your first point about 12 seconds or longer. <a href="#/setup">Use a recording instead</a></p>
        </div> : <p style={{ fontWeight: 600, fontSize: 20 }}>Mirror You will speak in the voice you already gave.</p>}
      </section>
      {err && <div className="err" role="alert">{err}</div>}
      <Go tone="y" disabled={busy || motion.length < 3 || (live && !consent)} onClick={start}>{busy ? 'Setting up…' : live && !consent ? 'Tick the box first' : 'Enter the stage'}</Go>
    </main>
  )
}
