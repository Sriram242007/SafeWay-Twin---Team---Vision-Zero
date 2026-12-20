import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmtInt } from '../lib/format.js'
import { TierGlyph } from './Risk.jsx'
import { TIER_META, TIERS } from '../lib/risk.js'

function DarkTooltip({ active, payload, valueFormat = fmtInt, total }) {
  if (!active || !payload?.length) return null
  const p = payload[0]
  return (
    <div className="rounded-[8px] border border-seam-2 bg-deck-2 px-3 py-2 text-xs shadow-xl">
      <p className="font-semibold text-paint">{p.payload.label}</p>
      <p className="num mt-0.5 font-mono text-paint-2">
        {valueFormat(p.value)}
        {total ? ` · ${((p.value / total) * 100).toFixed(1)}%` : ''}
      </p>
    </div>
  )
}

/**
 * Single-series horizontal bars (one colour, sorted by the caller).
 * Thin 14px marks, rounded data-end, value at the tip, recessive axis.
 */
export function HBarChart({ data, color = '#7fb0f5', valueFormat = fmtInt, total, height }) {
  const h = height || Math.max(140, data.length * 40 + 10)
  return (
    <div style={{ height: h }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 64, bottom: 4, left: 4 }} barCategoryGap={8}>
          <XAxis type="number" hide domain={[0, 'dataMax']} />
          <YAxis
            type="category"
            dataKey="label"
            width={170}
            tickLine={false}
            axisLine={{ stroke: '#22344f' }}
            tick={{ fill: '#b3c0d3', fontSize: 12, fontFamily: 'Overpass Variable' }}
          />
          <Tooltip
            cursor={{ fill: 'rgba(238,240,234,0.04)' }}
            content={<DarkTooltip valueFormat={valueFormat} total={total} />}
          />
          <Bar dataKey="value" fill={color} barSize={14} radius={[0, 4, 4, 0]} isAnimationActive animationDuration={900}>
            <LabelList
              dataKey="value"
              position="right"
              formatter={valueFormat}
              style={{ fill: '#f1f5fa', fontSize: 12, fontFamily: 'Overpass Mono Variable' }}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/**
 * Tall segmented bar for the risk-tier split: one whole, four parts in tier order.
 * Shares print inside a block only when the block is wide enough; the legend and the
 * table view carry every value.
 */
export function TierRibbon({ distribution }) {
  const total = TIERS.reduce((s, t) => s + (distribution?.[t] || 0), 0)
  if (!total) return null
  return (
    <div>
      <div
        className="flex h-7 w-full gap-[2px] overflow-hidden rounded-[4px]"
        role="img"
        aria-label={TIERS.map((t) => `${TIER_META[t].label}: ${fmtInt(distribution?.[t] || 0)}`).join(', ')}
      >
        {TIERS.map((t, i) => {
          const v = distribution?.[t] || 0
          if (!v) return null
          const share = v / total
          const pct = `${(share * 100).toFixed(share < 0.1 ? 1 : 0)}%`
          return (
            <div
              key={t}
              className="relative flex items-center rounded-[4px] px-2 transition-[flex-grow] duration-700"
              style={{ flexGrow: share, flexBasis: 0, background: TIER_META[t].color, animation: `rise .8s ${i * 90}ms both` }}
              title={`${TIER_META[t].label}: ${fmtInt(v)} (${pct})`}
            >
              {share > 0.08 ? <span className={`num font-mono text-[11px] font-semibold ${t === 'critical' ? 'text-white' : 'text-night'}`}>{pct}</span> : null}
            </div>
          )
        })}
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        {TIERS.map((t) => (
          <li key={t} className="flex items-start gap-2">
            <TierGlyph tier={t} size={11} className="mt-1" />
            <span>
              <span className="block text-sm text-paint-2">{TIER_META[t].label}</span>
              <span className="num block font-mono text-base font-semibold">{fmtInt(distribution?.[t] || 0)}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
