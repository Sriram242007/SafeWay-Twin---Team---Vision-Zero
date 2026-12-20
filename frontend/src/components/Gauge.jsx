/**
 * Instrument-cluster arc gauge (240° sweep).
 * - value: the needle / filled arc
 * - marker: a hi-vis notch (e.g. advisory speed)
 * - band: [from, to] shaded zone (e.g. weather-adjusted advisory up to advisory)
 */
const SWEEP = 240
const START = 150 // degrees, measured clockwise from +x

function polar(cx, cy, r, deg) {
  const rad = (deg * Math.PI) / 180
  return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)]
}

function arc(cx, cy, r, from, to) {
  const [x1, y1] = polar(cx, cy, r, from)
  const [x2, y2] = polar(cx, cy, r, to)
  const large = to - from > 180 ? 1 : 0
  return `M${x1} ${y1} A${r} ${r} 0 ${large} 1 ${x2} ${y2}`
}

export default function Gauge({
  value,
  max = 120,
  marker,
  band,
  color = '#3ddc97',
  size = 300,
  label,
  unit,
  display,
  ticks = 6,
  children,
}) {
  const cx = size / 2
  const cy = size / 2
  const r = size / 2 - 18
  const clamp = (v) => Math.max(0, Math.min(max, v))
  const angle = (v) => START + (clamp(v) / max) * SWEEP
  const hasValue = typeof value === 'number' && Number.isFinite(value)

  return (
    <div className="relative mx-auto" style={{ width: size, maxWidth: '100%', aspectRatio: '1 / 0.86' }}>
      <svg viewBox={`0 0 ${size} ${size * 0.86}`} className="h-full w-full overflow-visible" role="img" aria-label={label ? `${label}: ${hasValue ? Math.round(value) : 'no reading'} ${unit || ''}` : undefined}>
        <path d={arc(cx, cy, r, START, START + SWEEP)} fill="none" stroke="#182a44" strokeWidth="16" strokeLinecap="round" />
        {band && band[1] > band[0] ? (
          <path d={arc(cx, cy, r, angle(band[0]), angle(band[1]))} fill="none" stroke="#3ddc97" strokeOpacity="0.16" strokeWidth="16" />
        ) : null}
        {hasValue && value > 0 ? (
          <path
            d={arc(cx, cy, r, START, Math.max(START + 0.5, angle(value)))}
            fill="none"
            stroke={color}
            strokeWidth="16"
            strokeLinecap="round"
            style={{ transition: 'all .6s cubic-bezier(.2,.7,.1,1)', filter: `drop-shadow(0 0 10px ${color}55)` }}
          />
        ) : null}
        {Array.from({ length: ticks * 2 + 1 }, (_, i) => {
          const v = (max / (ticks * 2)) * i
          const a = angle(v)
          const major = i % 2 === 0
          const [x1, y1] = polar(cx, cy, r - 14, a)
          const [x2, y2] = polar(cx, cy, r - (major ? 24 : 19), a)
          const [tx, ty] = polar(cx, cy, r - 38, a)
          return (
            <g key={i}>
              <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={major ? '#8a9ab3' : '#33496b'} strokeWidth={major ? 2 : 1} />
              {major ? (
                <text x={tx} y={ty} fill="#8a9ab3" fontSize="11" fontFamily="Overpass Mono Variable" textAnchor="middle" dominantBaseline="middle">
                  {Math.round(v)}
                </text>
              ) : null}
            </g>
          )
        })}
        {typeof marker === 'number' && Number.isFinite(marker) ? (
          (() => {
            const a = angle(marker)
            const [x1, y1] = polar(cx, cy, r + 12, a)
            const [x2, y2] = polar(cx, cy, r - 10, a)
            return (
              <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#f1f5fa" strokeWidth="3.5" strokeLinecap="round" style={{ transition: 'all .6s' }} />
            )
          })()
        ) : null}
      </svg>
      <div className="pointer-events-none absolute inset-x-0 top-[34%] flex flex-col items-center">
        <span className="font-display text-[clamp(56px,18vw,96px)] font-black leading-[1.05]">{display ?? (hasValue ? Math.round(value) : '—')}</span>
        {unit ? <span className="eyebrow mt-2">{unit}</span> : null}
        {children}
      </div>
    </div>
  )
}
