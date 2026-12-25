// Bars drawn from real levels (mic, reply audio or an uploaded file). Idle = flat.
export default function Bars({ levels, color, n = 24, label }: { levels: number[] | null; color: string; n?: number; label: string }) {
  const v = levels && levels.length ? levels : Array(n).fill(0)
  return (
    <div className="bars" role="img" aria-label={label}>
      {v.map((x, i) => <span key={i} style={{ height: `${Math.max(6, x * 100)}%`, background: color, opacity: levels ? 1 : 0.35 }} />)}
    </div>
  )
}
