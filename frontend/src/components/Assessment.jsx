import { useState } from 'react'
import { Link } from 'react-router'
import { componentLabel, confidenceStreams, lightingView, scoreTiles, streamLabel, tidyDetail, weatherLabel, weatherView } from '../lib/assessment.js'
import { fmtINR, fmtNum, fmtPct, humanize } from '../lib/format.js'
import { modelEvidence } from '../lib/modelEvidence.js'
import { tierMeta } from '../lib/risk.js'
import Icon from './Icon.jsx'
import { TierGlyph } from './Risk.jsx'

const pct = (v) => `${Math.round(v * 100)}%`

/** Where a reading came from. A model's answer always says it is an estimate. */
function Provenance({ view }) {
  const look = {
    entered: ['check', 'Entered'],
    predicted: ['inspect', 'Model estimate'],
    unsure: ['info', 'Model estimate'],
    offline: ['alert', 'Model offline'],
    none: ['info', 'No data'],
  }[view.state]
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-seam-2 px-2 py-0.5 text-[11px] text-paint-2">
      <Icon name={look[0]} size={12} /> {look[1]}
    </span>
  )
}

function ConfidenceBar({ value, label }) {
  return (
    <div className="mt-3">
      <div className="flex justify-between text-xs text-paint-2">
        <span>{label}</span>
        <span className="num font-mono text-paint">{pct(value)}</span>
      </div>
      <div className="mt-1 h-1.5 rounded-full bg-deck-2">
        <div className="h-full rounded-full bg-hivis" style={{ width: pct(value) }} />
      </div>
    </div>
  )
}

/** Day or night from the ACDC-trained classifier, with how well it tested. */
export function DayNightReading({ visibility, hadPhoto }) {
  const v = lightingView(visibility, { hadPhoto })
  const model = modelEvidence('day_night')
  return (
    <div className="rounded-[12px] border border-seam bg-night/40 p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="eyebrow">Day or night</p>
        <Provenance view={v} />
      </div>
      <p className={`display mt-2 text-3xl font-black leading-none ${v.state === 'entered' || v.state === 'predicted' ? '' : 'text-paint-2'}`}>{v.title}</p>
      {v.state === 'offline' ? (
        <p className="mt-2 text-sm text-paint-2">
          The ACDC day/night model didn't run. Its file, <code className="font-mono text-xs text-paint">models/visibility/<wbr />day_night_<wbr />classifier.joblib</code>, is probably missing on this server.
        </p>
      ) : (
        <p className="mt-2 text-sm text-paint-2">{v.source}</p>
      )}
      {v.confidence !== null ? <ConfidenceBar value={v.confidence} label="Model confidence" /> : null}
      {v.screening && v.state !== 'predicted' ? <p className="mt-3 text-xs text-paint-2">{v.screening}, by a brightness check. That alone doesn't decide day or night.</p> : null}
      {v.state === 'predicted' || v.state === 'unsure' ? (
        <p className="mt-2 text-xs text-paint-3">Trained on {model.data}: {fmtPct(model.metric, 1)} {model.metricLabel}. Not yet tested on Indian roads.</p>
      ) : null}
    </div>
  )
}

export function WeatherReading({ weather }) {
  const v = weatherView(weather)
  const probs = Object.entries(weather?.probabilities || {}).sort((a, b) => b[1] - a[1])
  return (
    <div className="rounded-[12px] border border-seam bg-night/40 p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="eyebrow">Weather</p>
        <Provenance view={v} />
      </div>
      <p className={`display mt-2 text-3xl font-black leading-none ${v.state === 'none' ? 'text-paint-2' : ''}`}>{v.title}</p>
      <p className="mt-2 text-sm text-paint-2">{v.source}</p>
      {probs.length ? (
        <dl className="mt-3 space-y-1.5">
          {probs.map(([k, p]) => (
            <div key={k} className="grid grid-cols-[48px_1fr_38px] items-center gap-2 text-xs">
              <dt className="text-paint-2">{weatherLabel(k)}</dt>
              <dd className="h-1.5 rounded-full bg-deck-2"><span className="block h-full rounded-full bg-paint" style={{ width: pct(p) }} /></dd>
              <dd className="num text-right font-mono">{pct(p)}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {v.state === 'predicted' ? <p className="mt-3 text-xs text-paint-3">Trained on daytime photos, so treat it as a rough guess at night.</p> : null}
    </div>
  )
}

/** The five separate scores. Unknown stays blank: it never reads as zero or safe. */
export function ScoreStrip({ assessment }) {
  return (
    <ul className="grid gap-px overflow-hidden rounded-[12px] border border-seam bg-seam grid-cols-2 xl:grid-cols-5">
      {scoreTiles(assessment).map((t) => {
        const known = typeof t.score === 'number'
        const color = t.tier ? tierMeta(t.tier).color : '#f1f5fa'
        return (
          <li key={t.key} className="flex flex-col bg-deck p-4 first:max-xl:col-span-2">
            <p className="eyebrow">{t.label}</p>
            <p className="mt-1.5 flex items-baseline gap-1">
              <span className={`num text-3xl font-semibold ${known ? '' : 'text-paint-3'}`}>{known ? fmtNum(t.score, 0) : '—'}</span>
              {known ? <span className="text-xs text-paint-3">/ 100</span> : null}
            </p>
            <div className={`mt-2 h-1.5 rounded-full ${known ? 'bg-night' : 'border border-dashed border-seam-2'}`}>
              {known ? <div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${Math.max(t.score, 1)}%`, background: color }} /> : null}
            </div>
            <p className="mt-3 flex items-start gap-1.5 text-sm font-semibold leading-snug">
              {t.tier ? <TierGlyph tier={t.tier} size={10} className="mt-1" /> : null}
              {t.headline}
            </p>
            <p className="mt-1 text-xs text-paint-2">{t.note}</p>
          </li>
        )
      })}
    </ul>
  )
}

/** What would make this assessment stronger, from the engine itself. */
export function EvidenceGaps({ actions }) {
  if (!actions?.length) return null
  return (
    <div>
      <h3 className="display text-lg font-bold">To learn more about this road</h3>
      <ul className="mt-2 divide-y divide-seam/70">
        {actions.map((a) => (
          <li key={a.stream} className="py-2.5">
            <p className="text-sm font-semibold">{streamLabel(a.stream)}</p>
            <p className="text-sm text-paint-2">{a.action}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}

const STREAM_LOOK = {
  present: { icon: 'check', cls: 'bg-hivis text-hivis-ink', word: 'Have it' },
  estimate: { icon: 'info', cls: 'border border-hivis text-hivis', word: 'Estimate' },
  missing: { icon: 'close', cls: 'border border-seam-2 text-paint-3', word: 'Missing' },
}

/** How much evidence stands behind the assessment, input by input. */
export function ConfidenceMeter({ confidence }) {
  const score = confidence.overall_score
  return (
    <>
      <div className="rounded-[12px] border border-seam bg-night/50 p-4">
        <p className="eyebrow">Data confidence</p>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-4xl font-semibold">{pct(score)}</span>
          <span className="eyebrow">{confidence.level}</span>
        </div>
        <div className="mt-2 h-2 rounded-full bg-deck-2">
          <div className="h-full rounded-full bg-hivis transition-[width] duration-700" style={{ width: pct(score) }} />
        </div>
        <p className="mt-2 text-xs text-paint-2">How much evidence is in, not how safe the road is.</p>
      </div>
      <ul className="mt-4 space-y-2.5">
        {confidenceStreams(confidence).map((s) => {
          const look = STREAM_LOOK[s.state]
          return (
            <li key={s.key} className="flex items-center gap-3">
              <span className={`grid h-5 w-5 shrink-0 place-items-center rounded-full ${look.cls}`}>
                <Icon name={look.icon} size={12} strokeWidth={2.5} />
              </span>
              <span className={`flex-1 text-sm font-semibold ${s.state === 'missing' ? 'text-paint-2' : ''}`}>{s.label}</span>
              <span className="text-xs text-paint-3">{look.word}</span>
            </li>
          )
        })}
      </ul>
    </>
  )
}

/** The four weighted parts behind the road design score. */
export function ScoreBreakdown({ road }) {
  return (
    <ol className="grid gap-3 sm:grid-cols-2">
      {road.components.map((c) => {
        const known = typeof c.score === 'number'
        return (
          <li key={c.name} className="rounded-[10px] border border-seam bg-night/40 p-3">
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-semibold">{componentLabel(c.name)}</span>
              <span className="num font-mono text-sm">{known ? fmtNum(c.score, 0) : 'Unknown'}</span>
            </div>
            <div className={`mt-2 h-1.5 rounded-full ${known ? 'bg-night' : 'border border-dashed border-seam-2'}`}>
              {known ? <div className="h-full rounded-full bg-hivis" style={{ width: `${c.score}%` }} /> : null}
            </div>
            <p className="mt-1.5 text-xs text-paint-2">{tidyDetail(c.detail)}</p>
            <p className="text-xs text-paint-3">{pct(c.weight)} of the score</p>
          </li>
        )
      })}
    </ol>
  )
}

/** Candidate treatments for one road, worst deficiency first. */
export function TreatmentList({ plan }) {
  const [open, setOpen] = useState(false)
  const items = plan?.items || []
  if (!items.length) return null
  const shown = open ? items : items.slice(0, 3)
  const budgeted = plan.budget_inr != null
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="display text-lg font-bold">Treatments to consider</h3>
        {budgeted ? (
          <span className="text-sm text-paint-2">{plan.selected_count} of {items.length} fit {fmtINR(plan.budget_inr)}</span>
        ) : null}
      </div>
      <ol className="mt-3 space-y-2">
        {shown.map((t) => (
          <li key={t.category} className="rounded-[10px] border border-seam bg-night/40 p-3">
            <div className="flex items-start gap-3">
              <TierGlyph tier={t.safety_priority.priority_tier} size={12} className="mt-1.5" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{t.title}</p>
                <p className="mt-0.5 text-xs text-paint-2">
                  {humanize(t.safety_priority.priority_tier)} priority
                  {t.safety_priority.driving_deficiencies[0] ? `: ${tidyDetail(t.safety_priority.driving_deficiencies[0].evidence_summary)}` : ''}
                </p>
                {budgeted ? <p className={`mt-1 text-xs ${t.selected_for_action_plan ? 'text-hivis' : 'text-paint-3'}`}>{t.selected_for_action_plan ? 'Fits the budget' : 'Over the budget'}</p> : null}
              </div>
              <p className="num shrink-0 font-mono text-sm font-semibold">{fmtINR(t.estimated_cost.estimated_cost_inr)}</p>
            </div>
          </li>
        ))}
      </ol>
      {items.length > 3 ? (
        <button type="button" className="btn-quiet mt-1 w-full text-xs" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          {open ? 'Show fewer' : `Show all ${items.length}`}
        </button>
      ) : null}
      {plan.has_illustrative_costs ? <p className="mt-2 text-xs text-paint-3">Costs are planning guesses, not quotes. Replace them with local rates before any tender.</p> : null}
    </div>
  )
}

/** Shortcut from a photo check to the road it belongs to. */
export function PassportLink({ erId, name }) {
  return (
    <Link to={`/passport/${erId}`} className="btn-ghost w-full text-xs">
      <Icon name="passport" size={16} /> Open the passport for {name || `ER ${erId}`}
    </Link>
  )
}
