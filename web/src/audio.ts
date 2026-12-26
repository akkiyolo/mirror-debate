// Browser audio: record the mic as 16 kHz mono WAV, read real levels for the bars,
// and inspect an uploaded WAV. Nothing here invents a waveform.

export function encodeWav(samples: Float32Array, rate: number): Blob {
  const buf = new ArrayBuffer(44 + samples.length * 2), v = new DataView(buf)
  const w = (o: number, s: string) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)) }
  w(0, 'RIFF'); v.setUint32(4, 36 + samples.length * 2, true); w(8, 'WAVE'); w(12, 'fmt ')
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true)
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data')
  v.setUint32(40, samples.length * 2, true)
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Blob([buf], { type: 'audio/wav' })
}

function downsample(x: Float32Array, from: number, to: number) {
  if (from === to) return x
  const r = from / to, out = new Float32Array(Math.floor(x.length / r))
  for (let i = 0; i < out.length; i++) {
    const a = Math.floor(i * r), b = Math.min(x.length, Math.floor((i + 1) * r))
    let s = 0; for (let j = a; j < b; j++) s += x[j]
    out[i] = s / Math.max(1, b - a)
  }
  return out
}

export type Recorder = { stop: () => Promise<{ wav: Blob; seconds: number }>; level: () => number[]; cancel: () => void; soFar: () => Blob }

export async function startRecording(): Promise<Recorder> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } })
  const ctx = new AudioContext()
  const src = ctx.createMediaStreamSource(stream)
  const an = ctx.createAnalyser(); an.fftSize = 1024
  const proc = ctx.createScriptProcessor(4096, 1, 1)
  const chunks: Float32Array[] = []
  proc.onaudioprocess = (e) => chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)))
  src.connect(an); src.connect(proc); proc.connect(ctx.destination)
  const close = () => { proc.disconnect(); src.disconnect(); stream.getTracks().forEach((t) => t.stop()); ctx.close() }
  const pcm = () => {
    const n = chunks.reduce((a, c) => a + c.length, 0), all = new Float32Array(n)
    let o = 0; for (const c of chunks) { all.set(c, o); o += c.length }
    return downsample(all, ctx.sampleRate, 16000)
  }
  return {
    level: () => levelsFrom(an),
    cancel: close,
    soFar: () => encodeWav(pcm().slice(0, 14.5 * 16000), 16000),
    stop: async () => {
      close()
      const x = pcm()
      return { wav: encodeWav(x, 16000), seconds: x.length / 16000 }
    },
  }
}

export function levelsFrom(an: AnalyserNode, bars = 24): number[] {
  const d = new Uint8Array(an.fftSize); an.getByteTimeDomainData(d)
  const step = Math.floor(d.length / bars), out: number[] = []
  for (let b = 0; b < bars; b++) {
    let m = 0; for (let i = b * step; i < (b + 1) * step; i++) m = Math.max(m, Math.abs(d[i] - 128) / 128)
    out.push(Math.min(1, m * 1.6))
  }
  return out
}

/** Play a URL and expose live levels from its real audio. */
export function playWithLevels(url: string, onEnd: () => void) {
  const a = new Audio(url)
  const ctx = new AudioContext()
  const src = ctx.createMediaElementSource(a), an = ctx.createAnalyser(); an.fftSize = 1024
  src.connect(an); an.connect(ctx.destination)
  let over = false
  const end = () => { if (over) return; over = true; ctx.close(); onEnd() }
  a.onended = end; a.onerror = end
  a.play().catch(end)
  return { level: () => levelsFrom(an), stop: () => { a.pause(); end() } }
}

export async function inspectWav(file: File) {
  const buf = await file.arrayBuffer()
  const isWav = buf.byteLength > 12 && String.fromCharCode(...new Uint8Array(buf.slice(0, 4))) === 'RIFF'
    && String.fromCharCode(...new Uint8Array(buf.slice(8, 12))) === 'WAVE'
  if (!isWav) return { ok: false as const, error: 'Not a WAV file. Export your recording as WAV.' }
  const ctx = new AudioContext()
  try {
    const audio = await ctx.decodeAudioData(buf.slice(0))
    const ch = audio.getChannelData(0), bars = 48, step = Math.floor(ch.length / bars), env: number[] = []
    for (let b = 0; b < bars; b++) { let m = 0; for (let i = b * step; i < (b + 1) * step; i += 8) m = Math.max(m, Math.abs(ch[i])); env.push(m) }
    const peak = Math.max(...env, 1e-6)
    return { ok: true as const, seconds: audio.duration, rate: new DataView(buf).getUint32(24, true), bytes: file.size, env: env.map((x) => x / peak) }
  } catch {
    return { ok: false as const, error: 'This WAV could not be read. Try exporting it again as PCM WAV.' }
  } finally { ctx.close() }
}

/** The first 14.5 s of a WAV made by encodeWav (16 kHz mono, 44-byte header). */
export async function firstSeconds(wav: Blob) {
  const x = new Int16Array((await wav.arrayBuffer()).slice(44, 44 + 14.5 * 32000))
  return encodeWav(Float32Array.from(x, (v) => v / 0x8000), 16000)
}
