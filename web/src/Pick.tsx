import { useState } from 'react'
import { post, savedVoice, setTurnSeconds, type Debate } from './api'

const TOPICS = [
  { lang: 'HINDI', t: 'क्या स्कूल यूनिफॉर्म ज़रूरी है?', d: 'Equality and discipline vs self-expression.' },
  { lang: 'ENGLISH', t: 'Should homework be banned?', d: 'Rest and play vs daily practice.' },
  { lang: 'ENGLISH', t: 'Work from home is better than the office', d: 'Flexibility vs mentoring and teamwork.' },
  { lang: 'HINDI', t: 'क्या AI से रोज़गार कम होंगे?', d: 'Automation vs new kinds of work.' },
  { lang: 'ENGLISH', t: "Cricket shouldn't overshadow other sports", d: 'Money and viewers vs a wider sporting culture.' },
  { lang: 'HINDI', t: 'क्या कॉलेज डिग्री अब भी ज़रूरी है?', d: 'Skills-first hiring vs a broad education.' },
]

function seg<T extends string | number>(val: T, set: (v: T) => void, opts: [T, string][], label: string) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {opts.map(([k, l]) => <button key={String(k)} aria-pressed={val === k} onClick={() => set(k)}>{l}</button>)}
    </div>
  )
}

export default function Pick({ go }: { go: (h: string) => void }) {
  const [topic, setTopic] = useState(TOPICS[0].t)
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
    <div className="page">
      <div className="row between" style={{ alignItems: 'flex-end' }}>
        <div>
          <div className="eyebrow">Match setup</div>
          <h1 className="big">PICK THE FIGHT</h1>
        </div>
        <p className="lead" style={{ maxWidth: 440 }}>Choose a motion, lock your stance and set the rules. Mirror You takes the other side.</p>
      </div>
      <h2 className="h">CHOOSE A MOTION</h2>
      <div className="topics">
        {TOPICS.map((x) => (
          <button key={x.t} className="topic" aria-pressed={!own.trim() && topic === x.t} onClick={() => { setTopic(x.t); setOwn('') }}>
            <span className="lang">{x.lang}</span><span className="t deva">{x.t}</span><span className="d">{x.d}</span>
          </button>
        ))}
      </div>
      <label style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 14, fontWeight: 600 }}>
        Or write your own topic
        <input className="own deva" value={own} maxLength={200} onChange={(e) => setOwn(e.target.value)} placeholder="Type any debate topic in Hindi, English or Hinglish…" />
      </label>
      <section className="card" style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        <div className="row between"><h2 className="h">CHOOSE YOUR SIDE</h2>
          <span className="note" style={{ color: 'var(--cyan)' }}>Mirror You argues {side === 'for' ? 'AGAINST' : 'FOR'}</span></div>
        <div className="sides">
          <button className="side" aria-pressed={side === 'for'} onClick={() => setSide('for')}><b>I ARGUE FOR</b>You defend the motion</button>
          <button className="side" aria-pressed={side === 'against'} onClick={() => setSide('against')}><b>I ARGUE AGAINST</b>You challenge the motion</button>
        </div>
      </section>
      <section className="card rules">
        <div><div className="k">LANGUAGE</div>{seg<string>(language, setLanguage, [['hindi', 'Hindi'], ['english', 'English'], ['hinglish', 'Hinglish']], 'Language')}</div>
        <div><div className="k">ROUNDS</div>{seg<number>(rounds, setRounds, [[3, '3'], [5, '5'], [7, '7']], 'Rounds')}</div>
        <div><div className="k">DIFFICULTY</div>{seg<string>(difficulty, setDifficulty, [['friendly', 'Friendly'], ['sharp', 'Sharp'], ['ruthless', 'Ruthless']], 'Difficulty')}</div>
        <div><div className="k">TIME PER TURN</div>{seg<number>(secs, setSecs, [[30, '30 s'], [60, '60 s']], 'Time per turn')}</div>
      </section>
      <section className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="row between"><h2 className="h">YOUR OPPONENT'S VOICE</h2>
          {voice && <div className="seg" role="group" aria-label="Opponent's voice">
            <button aria-pressed={!fresh} onClick={() => setFresh(false)}>My saved voice</button>
            <button aria-pressed={fresh} onClick={() => setFresh(true)}>Learn it live</button></div>}</div>
        {live ? <>
          <p className="lead">Nothing to upload. Mirror You learns your voice while you make your first point. Speak for about 12 seconds or more.</p>
          <label className="check"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>I will be the one speaking, and I agree to my voice being cloned for this app.</span></label>
          <a href="#/setup" className="note">Or make it from a recording or WAV file</a>
        </> : <p className="lead">Mirror You will speak in the voice you already gave.</p>}
      </section>
      <div className="row" style={{ justifyContent: 'flex-end' }}>
        {err && <span className="err" role="alert">{err}</span>}
        <button className="btn cta" disabled={busy || motion.length < 3 || (live && !consent)} onClick={start}>{busy ? 'SETTING UP…' : 'ENTER THE STAGE'}</button>
      </div>
    </div>
  )
}
