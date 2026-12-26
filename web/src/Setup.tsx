import { useRef, useState } from 'react'
import { postForm, saveVoice } from './api'
import { inspectWav } from './audio'
import Bars from './Bars'
import Mic from './Mic'

type Info = { ok: true; seconds: number; rate: number; bytes: number; env: number[] } | { ok: false; error: string }
const MAX_BYTES = 2 * 1024 * 1024

function problem(i: Info | null) {
  if (!i) return null
  if ('error' in i) return i.error
  if (i.bytes > MAX_BYTES) return `Too big: ${(i.bytes / 1048576).toFixed(1)} MB. It must be under 2 MB.`
  if (i.seconds > 15.05) return `Too long: ${i.seconds.toFixed(1)} s. Trim it to 15 s.`
  if (i.seconds < 5) return `Too short: ${i.seconds.toFixed(1)} s. Record at least 5 s.`
  return null
}

export default function Setup({ go }: { go: (h: string) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [info, setInfo] = useState<Info | null>(null)
  const [consent, setConsent] = useState(false)
  const [lang, setLang] = useState('hinglish')
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [playing, setPlaying] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const audio = useRef<HTMLAudioElement | null>(null)

  const take = async (f: File | undefined) => {
    if (!f) return
    setErr(''); setFile(f); setInfo(null)
    setInfo(await inspectWav(f))
  }
  const bad = problem(info)
  const ready = !!file && info?.ok && !bad

  const toggle = () => {
    if (!file) return
    if (playing) { audio.current?.pause(); setPlaying(false); return }
    const a = new Audio(URL.createObjectURL(file)); audio.current = a
    a.onended = () => setPlaying(false); a.play().then(() => setPlaying(true)).catch(() => setPlaying(false))
  }

  const create = async () => {
    if (!file) return
    setBusy(true); setErr('')
    const f = new FormData(); f.append('file', file); f.append('consent', String(consent)); f.append('language', lang)
    try {
      const v = await postForm<{ id: string }>('/api/voice', f)
      saveVoice(v.id); go('#/pick')
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  return (
    <div className="page">
      <div>
        <div className="eyebrow dot">Create your mirror</div>
        <h1 className="big">DEBATE YOURSELF.</h1>
        <p className="lead">Give 15 seconds of your voice. Your opponent will speak with it.</p>
      </div>
      <section className="card" style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
        <div className={`drop ${over ? 'over' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]) }}>
          <div className="ic" aria-hidden="true">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M12 18v-6M9 15l3-3 3 3" /></svg>
          </div>
          <div style={{ fontSize: 20, fontWeight: 600 }}>Record 15 seconds, or drop a WAV file</div>
          <div className="note">Speak naturally in Hindi, English or Hinglish, in a quiet room. Nothing to say? Read this:</div>
          <p className="script deva">“नमस्ते, आज मैं खुद से debate के लिए तैयार हूँ। I like clear arguments, real examples, और थोड़ा सा मज़ाक। देखते हैं कि आज कौन जीतता है, मैं या मेरी अपनी आवाज़।”</p>
          <Mic max={14.5} min={5} label="Record my voice" disabled={busy}
            onDone={(wav) => take(new File([wav], 'my-voice.wav', { type: 'audio/wav' }))} />
          <div className="row" style={{ justifyContent: 'center' }}>
            {['WAV', 'up to 15 s', 'under 2 MB', 'only you speaking'].map((c) => <span key={c} className="chip">{c}</span>)}
          </div>
          <input ref={input} type="file" accept=".wav,audio/wav,audio/x-wav" hidden onChange={(e) => take(e.target.files?.[0])} />
          <button className="btn" onClick={() => input.current?.click()}>Choose WAV file</button>
        </div>

        {file && (
          <div className="file">
            <div className="row between">
              <div className="row" style={{ flexWrap: 'nowrap', minWidth: 0 }}>
                <button className="play" onClick={toggle} disabled={!info?.ok} aria-label={playing ? 'Pause sample' : 'Play sample'}>
                  {playing ? <svg width="16" height="16" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 2h3v10H3zM8 2h3v10H8z" fill="currentColor" /></svg>
                    : <svg width="16" height="16" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 1.5v11l9-5.5z" fill="currentColor" /></svg>}
                </button>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, overflowWrap: 'anywhere' }}>{file.name}</div>
                  <div className="mono note">{info?.ok ? `${info.seconds.toFixed(1)} s · ${(info.bytes / 1048576).toFixed(2)} MB · ${(info.rate / 1000).toFixed(1)} kHz` : 'checking…'}</div>
                </div>
              </div>
              {info && (bad ? <span className="status bad">{bad}</span> : <span className="status ok">Ready to clone</span>)}
            </div>
            {info?.ok && <Bars levels={info.env} n={48} color="#FFB347" label="Waveform of your sample" />}
          </div>
        )}

        <div>
          <div className="note" style={{ marginBottom: 8 }}>Language of your sample</div>
          <div className="seg" role="group" aria-label="Language">
            {[['hinglish', 'Hinglish'], ['hindi', 'Hindi'], ['english', 'English']].map(([k, l]) =>
              <button key={k} aria-pressed={lang === k} onClick={() => setLang(k)}>{l}</button>)}
          </div>
        </div>

        <label className="check">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>This is my own voice and I agree to it being cloned for this app.</span>
        </label>
        <div className="row between">
          <a href="#/" className="note">You can delete your voice anytime from Home.</a>
          <button className="btn primary" disabled={!ready || !consent || busy} onClick={create}>
            {busy ? 'Cloning your voice…' : 'Create my mirror'}
          </button>
        </div>
        {err && <div className="err" role="alert">{err}</div>}
      </section>
    </div>
  )
}
