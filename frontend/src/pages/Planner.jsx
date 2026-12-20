import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client.js'
import { HBarChart } from '../components/Charts.jsx'
import Icon from '../components/Icon.jsx'
import { DataTable, PageHeader, Panel, ViewToggle } from '../components/Layout.jsx'
import { TierGlyph } from '../components/Risk.jsx'
import { AsyncBlock, Empty, ErrorState, Loading } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { cleanDistrict, districtLabel, isDistrict } from '../lib/assessment.js'
import { fmtINR, fmtInt, fmtNum, fmtPct } from '../lib/format.js'
import { interventionMeta } from '../lib/interventions.js'

const PRESETS = [500000, 2500000, 10000000, 50000000]

const COLLAPSED_ROWS = 12

function Recommendations({ districtId }) {
  const [filter, setFilter] = useState('')
  const [expanded, setExpanded] = useState(false)
  const state = useApi(
    (signal) => api.interventions({ district_id: isDistrict(districtId) ? districtId : undefined, limit: 50 }, { signal }),
    [districtId],
  )
  return (
    <Panel className="lg:col-span-7" eyebrow="Passport recommendations" title={isDistrict(districtId) ? districtLabel(districtId) : 'All districts'} delay={80} bodyClass="p-3 sm:p-4">
      <AsyncBlock
        state={state}
        loadingLabel="Loading recommendations"
        isEmpty={(d) => !d?.items?.length}
        empty={<Empty title="No recommendations returned" icon="check">The API has no recommended treatments for this selection.</Empty>}
      >
        {(d) => {
          const types = [...new Set(d.items.map((i) => i.recommended_intervention || i.intervention_type).filter(Boolean))]
          const matching = filter ? d.items.filter((i) => (i.recommended_intervention || i.intervention_type) === filter) : d.items
          const items = expanded ? matching : matching.slice(0, COLLAPSED_ROWS)
          return (
            <>
              <div className="mb-3 flex flex-wrap gap-1.5 px-1" role="group" aria-label="Filter by treatment">
                <button type="button" onClick={() => setFilter('')} aria-pressed={!filter} className={`rounded-full border px-2.5 py-1 text-xs ${!filter ? 'border-paint bg-paint text-night' : 'border-seam-2 text-paint-2 hover:text-paint'}`}>
                  All
                </button>
                {types.map((t) => (
                  <button key={t} type="button" onClick={() => setFilter(filter === t ? '' : t)} aria-pressed={filter === t} className={`rounded-full border px-2.5 py-1 text-xs ${filter === t ? 'border-paint bg-paint text-night' : 'border-seam-2 text-paint-2 hover:text-paint'}`}>
                    {interventionMeta(t).short}
                  </button>
                ))}
              </div>
              <ol className="divide-y divide-seam/70">
                {items.map((r, i) => {
                  const iv = interventionMeta(r.recommended_intervention || r.intervention_type)
                  return (
                    <li key={`${r.er_id}-${i}`}>
                      <Link to={`/passport/${r.er_id}`} className="group flex items-center gap-3 rounded-[10px] px-2 py-3 transition hover:bg-deck-2">
                        <span className="num w-7 font-mono text-xs text-paint-3">{String(r.priority_rank ?? i + 1).padStart(2, '0')}</span>
                        <TierGlyph tier={r.risk_tier} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-semibold">{r.road_name || `Segment ${r.er_id}`}</span>
                          <span className="block truncate text-xs text-paint-2">{iv.label}</span>
                        </span>
                        <span className="num text-right font-mono">
                          <span className="block text-base font-semibold">{fmtNum(r.passport_risk_score)}</span>
                          <span className="eyebrow block">score</span>
                        </span>
                      </Link>
                    </li>
                  )
                })}
              </ol>
              {matching.length > COLLAPSED_ROWS ? (
                <button type="button" className="btn-quiet mt-1 w-full text-xs" onClick={() => setExpanded((e) => !e)}>
                  {expanded ? 'Show fewer' : `Show all ${matching.length}`}
                </button>
              ) : null}
              <p className="px-2 pt-3 text-xs text-paint-3">
                {filter ? `${matching.length} of ${d.items.length} on this page match. ` : ''}
                {typeof d.total === 'number' && d.total > d.items.length ? `Top ${d.items.length} of ${fmtInt(d.total)} by risk score.` : `${d.items.length} segments.`}
              </p>
            </>
          )
        }}
      </AsyncBlock>
    </Panel>
  )
}

function BudgetForm({ districtId, onDistrict, onSubmit, busy }) {
  const [budget, setBudget] = useState('2500000')
  const [maxSegments, setMaxSegments] = useState('50')
  const [schools, setSchools] = useState(true)
  const value = Number(budget)
  const valid = Number.isFinite(value) && value > 0 && Number(maxSegments) >= 1 && Number(maxSegments) <= 1000

  return (
    <Panel className="lg:col-span-5" eyebrow="Budget" title="Optimise spend" delay={40}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (!valid) return
          onSubmit({
            district_id: isDistrict(districtId) ? Number(districtId) : undefined,
            budget_inr: value,
            max_segments: Number(maxSegments),
            prioritize_school_zones: schools,
          })
        }}
      >
        <label className="block">
          <span className="eyebrow mb-1 block">Budget (₹)</span>
          <div className="relative">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-paint-2">₹</span>
            <input className="field pl-7 font-mono text-lg" inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value.replace(/\D/g, ''))} aria-describedby="budget-words" />
          </div>
          <span id="budget-words" className="mt-1 block text-sm text-paint-2">{value > 0 ? `${fmtINR(value)} · ₹${fmtInt(value)}` : 'Enter an amount'}</span>
        </label>
        <div className="flex flex-wrap gap-1.5">
          {PRESETS.map((p) => (
            <button key={p} type="button" onClick={() => setBudget(String(p))} className={`rounded-full border px-3 py-1 font-mono text-xs transition ${value === p ? 'border-hivis text-hivis' : 'border-seam-2 text-paint-2 hover:text-paint'}`}>
              {fmtINR(p)}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className="block">
            <span className="eyebrow mb-1 block">District ID</span>
            <input className="field font-mono" inputMode="numeric" placeholder="All" value={districtId} onChange={(e) => onDistrict(cleanDistrict(e.target.value))} />
          </label>
          <label className="block">
            <span className="eyebrow mb-1 block">Max segments</span>
            <input className="field font-mono" inputMode="numeric" value={maxSegments} onChange={(e) => setMaxSegments(e.target.value.replace(/\D/g, ''))} />
          </label>
        </div>
        <label className="flex cursor-pointer items-center gap-2.5 text-sm">
          <input type="checkbox" className="h-4 w-4 accent-[#d4ff3a]" checked={schools} onChange={(e) => setSchools(e.target.checked)} />
          Put school zones first
        </label>
        <button type="submit" className="btn-primary w-full" disabled={!valid || busy}>
          <Icon name="plan" size={16} /> {busy ? 'Optimising…' : 'Build the plan'}
        </button>
        {!valid && budget ? <p className="text-xs text-danger">Budget must be above zero and max segments between 1 and 1,000.</p> : null}
      </form>
    </Panel>
  )
}

function PlanResult({ plan }) {
  const [view, setView] = useState('chart')
  const selected = useMemo(() => plan.selected_interventions || [], [plan.selected_interventions])
  const used = plan.budget_inr > 0 ? Math.min(1, (plan.allocated_inr || 0) / plan.budget_inr) : 0
  const byType = useMemo(() => {
    const acc = {}
    for (const s of selected) {
      const row = (acc[s.intervention_type] ||= { key: s.intervention_type, label: s.title || interventionMeta(s.intervention_type).label, value: 0 })
      row.value += s.estimated_cost_inr || 0
    }
    return Object.values(acc).sort((a, b) => b.value - a.value)
  }, [selected])
  const deferred = plan.deferred_interventions?.length || 0
  const hasReduction = plan.expected_risk_reduction_total != null

  return (
    <div className="grid gap-4 lg:col-span-12 lg:grid-cols-12">
      {plan.has_illustrative_costs ? (
        <p role="note" className="flex items-start gap-3 rounded-[12px] border border-risk-medium bg-risk-medium/10 p-4 text-sm lg:col-span-12">
          <Icon name="alert" size={18} className="mt-0.5 shrink-0 text-risk-medium" />
          <span>
            <b>Costs are illustrative.</b> {plan.cost_disclaimer}
          </span>
        </p>
      ) : null}
      <Panel className="lg:col-span-12 xl:col-span-5" eyebrow="Plan" title="Budget use" delay={0}>
        <p className="text-[clamp(44px,6vw,72px)] font-semibold leading-none tracking-[-0.02em]">{fmtINR(plan.allocated_inr)}</p>
        <p className="mt-2 text-paint-2">allocated of {fmtINR(plan.budget_inr)} ({fmtPct(plan.allocated_inr, plan.budget_inr)})</p>
        <div className="mt-4 h-3 rounded-full bg-night" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(used * 100)} aria-label="Budget used">
          <div className="h-full rounded-full bg-hivis transition-[width] duration-700" style={{ width: `${used * 100}%` }} />
        </div>
        <dl className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-[12px] border border-seam bg-seam">
          <div className="bg-deck p-4">
            <dt className="eyebrow">Segments treated</dt>
            <dd className="mt-1 text-2xl font-semibold">{fmtInt(selected.length)}</dd>
          </div>
          {hasReduction ? (
            <div className="bg-deck p-4">
              <dt className="eyebrow">Expected risk reduction</dt>
              <dd className="mt-1 text-2xl font-semibold">{fmtNum(plan.expected_risk_reduction_total)}</dd>
              <dd className="text-[11px] text-paint-3">passport score points, summed</dd>
            </div>
          ) : (
            <div className="bg-deck p-4">
              <dt className="eyebrow">Deferred</dt>
              <dd className="mt-1 text-2xl font-semibold">{fmtInt(deferred)}</dd>
              <dd className="text-[11px] text-paint-3">candidates that did not fit</dd>
            </div>
          )}
        </dl>
        {!hasReduction && selected.length ? (
          <p className="mt-3 text-xs text-paint-3">No expected risk reduction is shown: there are no verified effect studies for these treatments yet.</p>
        ) : null}
        {byType.length ? (
          <div className="mt-6">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="display text-lg font-bold">Spend by treatment</h3>
              <ViewToggle value={view} onChange={setView} />
            </div>
            {view === 'chart' ? (
              <HBarChart data={byType} valueFormat={(v) => fmtINR(v)} />
            ) : (
              <DataTable caption="Spend by treatment" columns={[{ key: 'label', label: 'Treatment' }, { key: 'value', label: 'Cost', align: 'right', render: (r) => fmtINR(r.value, { compact: false }) }]} rows={byType} />
            )}
          </div>
        ) : null}
      </Panel>

      <Panel className="lg:col-span-12 xl:col-span-7" eyebrow="Priority order" title="Prioritised interventions" delay={80} bodyClass="p-3 sm:p-4">
        {!selected.length ? (
          <Empty title="Nothing fits this budget" icon="info">No intervention fitted within the budget and limits. Try a larger budget.</Empty>
        ) : (
          <ol className="space-y-2">
            {selected.map((s, i) => {
              const iv = interventionMeta(s.intervention_type)
              return (
                <li key={`${s.er_id}-${i}`} className="reveal rounded-[10px] border border-seam bg-night/40 p-3" style={{ '--d': `${Math.min(i, 12) * 40}ms` }}>
                  <div className="flex items-start gap-3">
                    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-paint font-display text-base font-black text-night">{i + 1}</span>
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold">{s.title || iv.label}</p>
                      <Link to={`/passport/${s.er_id}`} className="num font-mono text-xs text-paint-2 hover:text-hivis">
                        {s.road_name ? `${s.road_name} · ` : ''}ER {s.er_id} →
                      </Link>
                    </div>
                    <div className="text-right">
                      <p className="num font-mono font-semibold">{fmtINR(s.estimated_cost_inr)}</p>
                      <p className="num font-mono text-[11px] text-paint-3">
                        {s.expected_risk_reduction != null
                          ? `−${fmtNum(s.expected_risk_reduction)} risk`
                          : s.safety_priority?.priority_score != null
                            ? `priority ${fmtNum(s.safety_priority.priority_score, 0)}`
                            : ''}
                      </p>
                    </div>
                  </div>
                  {s.benefit_cost_ratio != null ? (
                    <p className="mt-2 text-[11px] text-paint-3">Benefit/cost {fmtNum(s.benefit_cost_ratio, 3)} risk points per ₹1,000</p>
                  ) : null}
                </li>
              )
            })}
          </ol>
        )}
      </Panel>
    </div>
  )
}

export default function Planner() {
  const [params, setParams] = useSearchParams()
  const districtId = params.get('district_id') || ''
  const [plan, setPlan] = useState({ loading: false, error: null, data: null })
  const resultRef = useRef(null)

  useEffect(() => {
    if (plan.data) resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [plan.data])

  const setDistrict = (v) => setParams(v ? { district_id: v } : {}, { replace: true })

  const optimise = async (body) => {
    setPlan({ loading: true, error: null, data: null })
    try {
      const data = await api.optimizeInterventions(body)
      setPlan({ loading: false, error: null, data })
    } catch (error) {
      setPlan({ loading: false, error, data: null })
    }
  }

  return (
    <>
      <PageHeader km="06" eyebrow="Budget-aware planning" title="Intervention Planner">
        Start from the treatments each passport recommends, then give the optimiser a budget to see what to fund first.
      </PageHeader>

      <div className="grid items-start gap-4 lg:grid-cols-12">
        <div className="flex flex-col gap-4 lg:col-span-5">
          <BudgetForm districtId={districtId} onDistrict={setDistrict} onSubmit={optimise} busy={plan.loading} />
          {plan.loading ? (
            <div className="panel"><Loading label="Optimising the budget" compact /></div>
          ) : plan.error ? (
            <div className="panel">
              <ErrorState
                compact
                error={plan.error}
                title={plan.error.isUnavailable && plan.error.code !== 'NETWORK_ERROR' ? 'Budget optimiser not available yet' : undefined}
              />
            </div>
          ) : plan.data ? (
            <a href="#plan-result" className="btn-ghost text-xs">
              <Icon name="arrow" size={16} /> Plan ready: {fmtInt(plan.data.selected_interventions?.length || 0)} interventions below
            </a>
          ) : null}
        </div>
        <Recommendations districtId={districtId} />
        {plan.data ? (
          <div id="plan-result" ref={resultRef} className="scroll-mt-6 lg:col-span-12">
            <PlanResult plan={plan.data} />
          </div>
        ) : null}
      </div>
    </>
  )
}
