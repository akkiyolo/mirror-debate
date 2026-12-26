import { useEffect, useRef } from 'react'
import { F, V } from './faceMesh'

// Point numbers of the parts we treat specially
const LOWER = [324, 318, 402, 317, 14, 87, 178, 88, 95], INNER = new Set([78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, ...LOWER])
const EYES = [[33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246], [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]]
const BROWS = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46, 300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
const LIPS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146, ...INNER]

const N = V.length / 3, T = F.length / 3, COLS = 116, ROWS = 74
const tint = new Float32Array(N); BROWS.forEach((i) => (tint[i] = 0.5)); LIPS.forEach((i) => (tint[i] = 0.24))
const eyeOf = EYES.map((e) => new Set(e))
/** 1 = inside of the mouth, 2 and 3 = the eyes, 0 = skin */
const part = Uint8Array.from({ length: T }, (_, t) => {
  const p = [F[t * 3], F[t * 3 + 1], F[t * 3 + 2]]
  return p.every((i) => INNER.has(i)) ? 1 : p.every((i) => eyeOf[0].has(i)) ? 2 : p.every((i) => eyeOf[1].has(i)) ? 3 : 0
})
const lipY = (V[13 * 3 + 1] + V[14 * 3 + 1]) / 2, low = new Set(LOWER)
/** How far each point drops when the jaw opens */
const jaw = Float32Array.from({ length: N }, (_, i) => {
  const x = V[i * 3], y = V[i * 3 + 1]
  return low.has(i) || y < lipY - 8 ? Math.max(0, 1 - (x / 620) ** 2) : 0
})

/** A face printed in horizontal ink strips. It looks towards the pointer, or towards whoever speaks,
 *  and its mouth opens only with the real sound it is given. */
export default function Face({ levels, turn }: { levels?: number[] | null; turn?: number }) {
  const ref = useRef<HTMLCanvasElement>(null), live = useRef({ levels, turn })
  live.current = { levels, turn }
  useEffect(() => {
    const c = ref.current!, g = c.getContext('2d')!, still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const P = new Float32Array(N * 3), M = new Float32Array(N * 3), depth = new Float32Array(COLS * ROWS), ink = new Float32Array(COLS * ROWS)
    let yaw = 0, pitch = 0, open = 0, mx = 0, my = 0, raf = 0, then = 0
    const move = (e: PointerEvent) => { const r = c.getBoundingClientRect(); mx = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / 600)); my = Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / 500)) }

    const draw = () => {
      const { levels: lv, turn: to } = live.current
      const loud = lv ? Math.min(1, (lv.reduce((a, b) => a + b, 0) / lv.length) * 2.6) : 0
      yaw += ((to ?? mx * 0.5) - yaw) * 0.12; pitch += ((to === undefined ? my * 0.22 : 0) - pitch) * 0.12; open += (loud - open) * 0.45
      const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch)
      for (let i = 0; i < N; i++) {
        const x = V[i * 3], y = V[i * 3 + 1] - jaw[i] * open * 190 + 15, z = V[i * 3 + 2] - 200
        const zz = -x * sy + z * cy
        P[i * 3] = x * cy + z * sy; P[i * 3 + 1] = y * cp - zz * sp; P[i * 3 + 2] = y * sp + zz * cp
      }
      M.fill(0)
      for (let t = 0; t < T; t++) {
        const [a, b, d] = [F[t * 3] * 3, F[t * 3 + 1] * 3, F[t * 3 + 2] * 3]
        const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], vx = P[d] - P[a], vy = P[d + 1] - P[a + 1], vz = P[d + 2] - P[a + 2]
        const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
        for (const k of [a, b, d]) { M[k] += nx; M[k + 1] += ny; M[k + 2] += nz }
      }
      const shade = new Float32Array(N)
      for (let i = 0; i < N; i++) {
        const l = Math.hypot(M[i * 3], M[i * 3 + 1], M[i * 3 + 2]) || 1
        const lit = (M[i * 3] * -0.5 + M[i * 3 + 1] * 0.4 + M[i * 3 + 2] * 0.77) / l
        shade[i] = Math.max(0.1, Math.min(0.84, 0.98 - lit * 0.95) + tint[i] * 0.8)
      }
      const eyes = EYES.map((e) => { let x = 0, y = 0; for (const i of e) { x += P[i * 3]; y += P[i * 3 + 1] } return [x / e.length + yaw * 70, y / e.length] })
      depth.fill(-1e9); ink.fill(0)
      const sx = COLS / 1700, syy = ROWS / 1960, X = (x: number) => (x + 850) * sx, Y = (y: number) => (980 - y) * syy
      for (let t = 0; t < T; t++) {
        const a = F[t * 3], b = F[t * 3 + 1], d = F[t * 3 + 2], ax = X(P[a * 3]), ay = Y(P[a * 3 + 1]), bx = X(P[b * 3]), by = Y(P[b * 3 + 1]), dx = X(P[d * 3]), dy = Y(P[d * 3 + 1])
        const area = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax); if (Math.abs(area) < 1e-6) continue
        for (let r = Math.max(0, Math.floor(Math.min(ay, by, dy))); r <= Math.min(ROWS - 1, Math.max(ay, by, dy)); r++)
          for (let q = Math.max(0, Math.floor(Math.min(ax, bx, dx))); q <= Math.min(COLS - 1, Math.max(ax, bx, dx)); q++) {
            const px = q + 0.5, py = r + 0.5
            const w1 = ((px - ax) * (dy - ay) - (py - ay) * (dx - ax)) / area, w2 = ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / area, w0 = 1 - w1 - w2
            if (w0 < -0.001 || w1 < -0.001 || w2 < -0.001) continue
            const z = w0 * P[a * 3 + 2] + w1 * P[b * 3 + 2] + w2 * P[d * 3 + 2], k = r * COLS + q
            if (z <= depth[k]) continue
            depth[k] = z
            if (part[t] === 1) ink[k] = 1
            else if (part[t]) { const e = eyes[part[t] - 2]; ink[k] = Math.hypot(px / sx - 850 - e[0], (980 - py / syy) - e[1]) < 62 ? 1 : 0.06 }
            else ink[k] = w0 * shade[a] + w1 * shade[b] + w2 * shade[d]
          }
      }
      // each row is one strip; its thickness, in steps, is how dark the face is there
      const dpr = Math.min(2, devicePixelRatio || 1), W = Math.round(c.clientWidth * dpr), H = Math.round(c.clientHeight * dpr)
      if (c.width !== W || c.height !== H) { c.width = W; c.height = H }
      g.clearRect(0, 0, W, H); g.fillStyle = getComputedStyle(c).color
      const cw = W / COLS, rh = H / ROWS
      for (let r = 0; r < ROWS; r++) for (let q = 0; q < COLS;) {
        const s = Math.min(6, Math.round(ink[r * COLS + q] * 6)); let e = q + 1
        while (e < COLS && Math.min(6, Math.round(ink[r * COLS + e] * 6)) === s) e++
        if (s) { const h = (s / 6) * rh; g.fillRect(q * cw, r * rh + (rh - h) / 2, (e - q) * cw + 0.5, h + (s === 6 ? 0.5 : 0)) }
        q = e
      }
    }
    const tick = (now: number) => { if (now - then > 30) { then = now; draw() } raf = requestAnimationFrame(tick) }
    if (still) draw(); else { addEventListener('pointermove', move); raf = requestAnimationFrame(tick) }
    return () => { cancelAnimationFrame(raf); removeEventListener('pointermove', move) }
  }, [])
  return <canvas ref={ref} className="face" aria-hidden="true" />
}
