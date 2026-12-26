import { useEffect, useRef, useState } from 'react'
import { startRecording, type Recorder } from './audio'
import Bars from './Bars'

/** A record button with live levels. Stops by itself at `max` seconds. */
export default function Mic({ max, min = 0.6, label, disabled, onDone }: {
  max: number; min?: number; label: string; disabled?: boolean; onDone: (wav: Blob, seconds: number) => void
}) {
  const [levels, setLevels] = useState<number[] | null>(null)
  const [left, setLeft] = useState(max)
  const [on, setOn] = useState(false)
  const [err, setErr] = useState('')
  const rec = useRef<Recorder | null>(null)
  const raf = useRef(0)

  useEffect(() => () => { cancelAnimationFrame(raf.current); rec.current?.cancel(); rec.current = null }, [])

  const stop = async () => {
    const r = rec.current; if (!r) return
    rec.current = null; cancelAnimationFrame(raf.current); setOn(false); setLevels(null); setLeft(max)
    const { wav, seconds } = await r.stop()
    if (seconds < min) { setErr(`Too short: ${seconds.toFixed(1)} s. Speak for at least ${min} s.`); return }
    onDone(wav, seconds)
  }
  const start = async () => {
    setErr('')
    try { rec.current = await startRecording() } catch { setErr('Microphone not available. Allow mic access in the browser.'); return }
    const t0 = performance.now(); setOn(true)
    const tick = () => {
      if (!rec.current) return
      const el = (performance.now() - t0) / 1000
      setLevels(rec.current.level()); setLeft(Math.max(0, max - el))
      if (el >= max) stop(); else raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
  }

  return (
    <div className="micrec">
      <button className={`btn ${on ? 'danger' : 'primary'}`} disabled={disabled} onClick={on ? stop : start}>
        {on ? `Stop · ${Math.ceil(left)} s left` : label}
      </button>
      {on && <Bars levels={levels} color="#FFB347" label="Your live microphone level" />}
      {err && <span className="err" role="alert">{err}</span>}
    </div>
  )
}
