/** The circled arrow used on every big action. */
export const Arrow = () => (
  <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="4.5" aria-hidden="true"><circle cx="24" cy="24" r="21" /><path d="M16 32 32 16M19 16h13v13" /></svg>
)
/** A full-width action in screen-sized type. */
export default function Go({ children, tone, href, onClick, disabled }: { children: string; tone: 'y' | 'p' | 'd'; href?: string; onClick?: () => void; disabled?: boolean }) {
  const inside = <><span className="lbl">{children}</span><Arrow /></>
  return href ? <a className={`go x1 ${tone}`} href={href}>{inside}</a>
    : <button className={`go x1 ${tone}`} onClick={onClick} disabled={disabled}>{inside}</button>
}
