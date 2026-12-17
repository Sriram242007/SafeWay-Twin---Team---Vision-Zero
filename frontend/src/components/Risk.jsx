import { tierMeta } from '../lib/risk.js'

/**
 * Road-sign shape per tier: circle (low), triangle (medium), diamond (high), octagon (critical).
 * Gives every tier a second, non-colour cue.
 */
export function TierGlyph({ tier, size = 12, className = '' }) {
  const m = tierMeta(tier)
  const s = size
  const common = { fill: m.color }
  let shape
  switch (m.shape) {
    case 'triangle':
      shape = <path d={`M${s / 2} 1 ${s - 0.5} ${s - 1} H0.5Z`} {...common} />
      break
    case 'diamond':
      shape = <path d={`M${s / 2} 0 ${s} ${s / 2} ${s / 2} ${s} 0 ${s / 2}Z`} {...common} />
      break
    case 'octagon': {
      const a = s * 0.29
      shape = <path d={`M${a} 0H${s - a}L${s} ${a}V${s - a}L${s - a} ${s}H${a}L0 ${s - a}V${a}Z`} {...common} />
      break
    }
    default:
      shape = <circle cx={s / 2} cy={s / 2} r={s / 2 - 0.5} {...common} />
  }
  return (
    <svg width={s} height={s} viewBox={`0 0 ${s} ${s}`} className={`shrink-0 ${className}`} aria-hidden="true">
      {shape}
    </svg>
  )
}

/** Tier badge: glyph + text label. The text stays in ink colour for legibility. */
export function RiskBadge({ tier, score, size = 'md', className = '' }) {
  const m = tierMeta(tier)
  const sm = size === 'sm'
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold uppercase ${
        sm ? 'px-2 py-0.5 text-[10px] tracking-[0.12em]' : 'px-2.5 py-1 text-[11px] tracking-[0.14em]'
      } ${className}`}
      style={{ borderColor: `${m.color}66`, background: `${m.color}1a` }}
    >
      <TierGlyph tier={tier} size={sm ? 9 : 10} />
      <span className="text-paint">{m.label}</span>
      {typeof score === 'number' ? <span className="num font-mono text-paint-2">{score.toFixed(1)}</span> : null}
    </span>
  )
}
