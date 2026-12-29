import { useRef, useState } from 'react'
import { LANGUAGES, postForm, saveVoice } from './api'
import { inspectWav } from './audio'
import Bars from './Bars'
import Mic from './Mic'
import Go from './Go'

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
    <main>
      <section className={`band y split drop ${over ? 'over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]) }}>
        <div><h1 className="x1" style={{ fontSize: 112 }}>Give it your voice</h1>
          <p style={{ marginTop: 18, fontWeight: 600, maxWidth: 480 }}>Optional: a debate learns your voice by itself. Record here for a cleaner copy, in a quiet room.</p></div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 22, alignItems: 'flex-start' }}>
          <p className="script">“नमस्ते, आज मैं खुद से debate के लिए तैयार हूँ। I like clear arguments, real examples, और थोड़ा सा मज़ाक। देखते हैं कि आज कौन जीतता है, मैं या मेरी अपनी आवाज़।”</p>
          <Mic max={14.5} min={5} label="Record my voice" disabled={busy}
            onDone={(wav) => take(new File([wav], 'my-voice.wav', { type: 'audio/wav' }))} />
          <input ref={input} type="file" accept=".wav,audio/wav,audio/x-wav" hidden onChange={(e) => take(e.target.files?.[0])} />
          <button className="btn quiet" onClick={() => input.current?.click()}>Choose a WAV file</button>
          <p className="note">WAV, 5 to 15 seconds, under 2 MB, only you speaking. Reading something else in your own language is fine. You can also drop it here.</p>
        </div>
      </section>
      {file && (
        <section className="band d" style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div className="row between">
            <div><b style={{ fontSize: 24, overflowWrap: 'anywhere' }}>{file.name}</b>
              <div className="note num">{info?.ok ? `${info.seconds.toFixed(1)} s · ${(info.bytes / 1048576).toFixed(2)} MB · ${(info.rate / 1000).toFixed(1)} kHz` : info ? '' : 'Checking…'}</div></div>
            <div className="row">{info && (bad ? <span className="err">{bad}</span> : <b>Ready to clone</b>)}
              <button className="btn sun" onClick={toggle} disabled={!info?.ok}>{playing ? 'Pause' : 'Play'}</button></div>
          </div>
          {info?.ok && <Bars levels={info.env} n={48} label="Waveform of your sample" />}
        </section>
      )}
      <section className="band p split">
        <div><div style={{ fontWeight: 700, marginBottom: 8 }}>Language of your sample</div>
          <div className="seg" role="group" aria-label="Language">
            {LANGUAGES.map(([k, l]) =>
              <button key={k} aria-pressed={lang === k} onClick={() => setLang(k)}>{l}</button>)}</div></div>
        <label className="check"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>This is my own voice and I agree to it being cloned for this app. I can delete it any time from Home.</span></label>
      </section>
      {err && <div className="err" role="alert">{err}</div>}
      <Go tone="d" disabled={!ready || !consent || busy} onClick={create}>{busy ? 'Cloning…' : 'Create my mirror'}</Go>
    </main>
  )
}
