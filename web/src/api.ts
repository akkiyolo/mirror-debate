export type Turn = { id: number; n: number; who: 'user' | 'opponent'; text: string; seconds: number | null; audio: string | null; wait_ms: number | null }
export type Skill = 'clarity' | 'evidence' | 'rebuttal' | 'logic'
export const SKILLS: Record<Skill, string> = { clarity: 'Clarity', evidence: 'Evidence', rebuttal: 'Rebuttal', logic: 'Logic' }
/** The same list as LANGS in mirror/debate.py */
export const LANGUAGES: [string, string][] = ['Hinglish', 'Hindi', 'English', 'Bengali', 'Tamil', 'Telugu', 'Kannada', 'Malayalam', 'Marathi', 'Gujarati', 'Punjabi', 'Odia']
  .map((l) => [l.toLowerCase(), l])
export type Drill = { moment: number; said: string; before: number; after: number; feedback: string }
export type Coach = {
  scores: Record<Skill, number>
  verdict: string; winner: 'user' | 'opponent' | 'draw'
  moments: { turn: number; quote: string; tag: string; why?: string; better: string }[]
  practise: string[]; judged_by: string
}
export type Debate = {
  id: string; topic: string; side: 'for' | 'against'; language: string; rounds: number; difficulty: string
  status: 'live' | 'done'; is_mock: boolean; round: number; coach: Coach | null; spent_inr: number
  pace_wpm: number | null; turns: Turn[]; focus: Skill | null; voice_live: boolean; needs_voice: boolean; drills: Drill[]
}
export type Voice = { id: string; name: string; language: string; seconds: number; deleted: boolean; is_mock: boolean }

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    if (r.status === 401 && !r.url.includes('/api/auth/')) dispatchEvent(new Event('signedout'))
    const { detail } = await r.json().catch(() => ({ detail: '' }))
    // 405, or a 422 with its list: the page and the server do not agree on the request, usually after an update
    throw new Error(typeof detail === 'string' && detail && r.status !== 405 ? detail : r.status === 422 || r.status === 405
      ? 'The app was updated. Restart the server and refresh this page.' : `${r.status} ${r.statusText}`)
  }
  return r.json()
}
export const get = <T,>(p: string) => fetch(p).then((r) => handle<T>(r))
export const post = <T,>(p: string, body?: unknown) =>
  fetch(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) }).then((r) => handle<T>(r))
export const postForm = <T,>(p: string, f: FormData) => fetch(p, { method: 'POST', body: f }).then((r) => handle<T>(r))
export const del = <T,>(p: string) => fetch(p, { method: 'DELETE' }).then((r) => handle<T>(r))

const KEY = 'mirror.voice'
export const savedVoice = () => localStorage.getItem(KEY)
export const saveVoice = (id: string | null) => (id ? localStorage.setItem(KEY, id) : localStorage.removeItem(KEY))
export const turnSeconds = (id: string) => Number(localStorage.getItem('mirror.turn.' + id) || 60)
export const setTurnSeconds = (id: string, s: number) => localStorage.setItem('mirror.turn.' + id, String(s))
