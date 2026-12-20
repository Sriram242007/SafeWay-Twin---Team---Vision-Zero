import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../api/client.js'
import { ConfidenceMeter, TreatmentList } from '../components/Assessment.jsx'
import Gauge from '../components/Gauge.jsx'
import Icon from '../components/Icon.jsx'
import { PageHeader, Panel } from '../components/Layout.jsx'
import LiveAssessment from '../components/LiveAssessment.jsx'
import { RiskBadge, TierGlyph } from '../components/Risk.jsx'
import { SegmentMap } from '../components/RoadMap.jsx'
import { AsyncBlock, Empty, ErrorState, Skeleton } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { districtLabel, parseRoadId } from '../lib/assessment.js'
import { fmtDistance, fmtInt, fmtNum, humanize } from '../lib/format.js'
import { interventionMeta } from '../lib/interventions.js'
import { tierMeta } from '../lib/risk.js'

const has = (v) => v !== undefined && v !== null && v !== ''

function Lookup() {
  const navigate = useNavigate()
  const [value, setValue] = useState('')
  const critical = useApi((signal) => api.roads({ risk_tier: 'critical', limit: 6 }, { signal }), [])
  const submit = (e) => {
    e.preventDefault()
    const road = parseRoadId(value)
    if (road) navigate(`/passport/${encodeURIComponent(road.id)}`)
  }
  return (
    <>
      <PageHeader km="03" eyebrow="Road Safety Passport" title="Open a passport">
        Every segment has a passport: its shape, what makes it risky, the evidence behind the score and what to fix.
      </PageHeader>
      <div className="grid gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-5" eyebrow="Look up" title="By road ID">
          <form onSubmit={submit} className="flex gap-2">
            <label htmlFor="er" className="sr-only">ER_ID or road code</label>
            <input
              id="er"
              className="field font-mono text-base"
              placeholder="e.g. 1845258"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              aria-describedby="er-hint"
            />
            <button type="submit" className="btn-primary" disabled={!parseRoadId(value)}>
              <Icon name="search" size={16} /> Open
            </button>
          </form>
          <p id="er-hint" className="mt-2 text-xs text-paint-3">An ER_ID number, or a DRRP road code such as RR(VR)D-0144.</p>
          <p className="mt-3 text-sm text-paint-2">
            Or <Link to="/map" className="text-hivis underline-offset-4 hover:underline">pick a road on the map</Link>.
          </p>
        </Panel>
        <Panel className="lg:col-span-7" eyebrow="Start here" title="Critical passports" delay={80} bodyClass="p-3">
          <AsyncBlock state={critical} compact isEmpty={(d) => !d?.items?.length} empty={<Empty title="No critical segments returned" />}>
            {(d) => (
              <ul className="grid gap-2 sm:grid-cols-2">
                {d.items.map((r) => (
                  <li key={r.er_id}>
                    <Link to={`/passport/${r.er_id}`} className="group flex items-center gap-3 rounded-[10px] border border-seam p-3 transition hover:border-paint-3 hover:bg-deck-2">
                      <TierGlyph tier={r.risk_tier} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold">{r.road_name || `Segment ${r.er_id}`}</span>
                        <span className="num block font-mono text-[11px] text-paint-3">ER {r.er_id} · score {fmtNum(r.passport_risk_score)}</span>
                      </span>
                      <Icon name="arrow" size={16} className="text-paint-3 group-hover:text-hivis" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </AsyncBlock>
        </Panel>
      </div>
    </>
  )
}

function Metric({ label, value, unit, hint }) {
  return (
    <div className="bg-deck p-3.5">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1 text-xl font-semibold">
        {value}
        {unit ? <span className="ml-1 text-xs font-normal text-paint-2">{unit}</span> : null}
      </dd>
      {hint ? <dd className="text-[11px] text-paint-3">{hint}</dd> : null}
    </div>
  )
}

function SpeedFit({ road }) {
  const design = road.design_speed_kmph
  const advisory = road.advisory_speed_kmph
  const scale = Math.max(design || 0, advisory || 0, 1) * 1.1
  const bars = [
    { label: 'Category design speed', v: design, color: '#767c73', note: 'Engineering reference, not a legal limit' },
    { label: 'Curve advisory (IRC:73 estimate)', v: advisory, color: '#d4ff3a', note: 'Uncertified geometry estimate' },
  ]
  return (
    <Panel className="lg:col-span-4" eyebrow="Speed–geometry" title="Speed fit" delay={120}>
      <div className="space-y-5">
        {bars.map((b) => (
          <div key={b.label}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-sm text-paint-2">{b.label}</span>
              <span className="num font-mono text-lg font-semibold">{fmtNum(b.v, 0)}<span className="ml-1 text-xs text-paint-3">km/h</span></span>
            </div>
            <div className="mt-1.5 h-2.5 rounded-full bg-night">
              <div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${((b.v || 0) / scale) * 100}%`, background: b.color }} />
            </div>
            <p className="mt-1 text-[11px] text-paint-3">{b.note}</p>
          </div>
        ))}
      </div>
      <div className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-[10px] border border-seam bg-seam">
        <div className="bg-deck p-3">
          <p className="eyebrow">Gap</p>
          <p className="mt-1 text-2xl font-semibold">{fmtNum(road.speed_geometry_gap_kmph, 0)}<span className="ml-1 text-xs text-paint-2">km/h</span></p>
        </div>
        <div className="bg-deck p-3">
          <p className="eyebrow">Incompatibility</p>
          <p className="mt-1 text-2xl font-semibold">{has(road.speed_incompatibility_ratio) ? `${fmtNum(road.speed_incompatibility_ratio * 100, 0)}%` : '—'}</p>
        </div>
      </div>
      <Link to={`/drive/live?er_id=${road.er_id}`} className="btn-ghost mt-5 w-full text-xs">
        <Icon name="drive" size={16} /> Simulate a drive on this road
      </Link>
    </Panel>
  )
}

/** The API names factors after dataset columns; these are the words people read. */
const FACTOR_LABEL = {
  speed_geometry_gap_kmph: 'Speed-geometry gap',
  sharp_curve_count: 'Sharp curves',
  hairpin_count: 'Hairpin bends',
  min_curve_radius_m: 'Tightest curve radius',
  length_m: 'Segment length',
  surface_clean: 'Road surface',
  school_zone_flag: 'School zone',
  pop_within_250m: 'People within 250 m',
  habitations_250m: 'Habitations within 250 m',
  nearest_habitation_m: 'Nearest habitation',
  total_facilities_250m: 'Facilities within 250 m',
  design_speed_kmph: 'Design speed',
  advisory_speed_kmph: 'Curve advisory speed',
  roadcatego: 'Road category',
  district_id: 'District',
  district_i: 'District',
}

/** Accepts factors as strings or objects ({ code|factor, label, value, unit, contribution|points|weight, detail }). */
function normaliseFactor(f) {
  if (typeof f === 'string') return { key: f, label: humanize(f) }
  const amount = f.contribution ?? f.points ?? f.weight ?? null
  return {
    key: f.code || f.factor || f.label,
    label: FACTOR_LABEL[String(f.code || f.factor || '').toLowerCase()] || f.label || humanize(f.code || f.factor),
    value: f.value,
    unit: f.unit,
    amount: typeof amount === 'number' ? amount : null,
    detail: f.detail || f.description,
  }
}

function ContributingRisks({ risk }) {
  return (
    <Panel className="lg:col-span-7" eyebrow="Why this score" title="Contributing risks" delay={160}>
      <AsyncBlock
        state={risk}
        compact
        loadingLabel="Scoring risk factors"
        isEmpty={(d) => !d?.contributing_factors?.length}
        empty={<Empty title="No contributing factors reported" icon="check">The risk endpoint returned no factors for this segment.</Empty>}
      >
        {(d) => {
          const factors = d.contributing_factors.map(normaliseFactor)
          const maxAmount = Math.max(...factors.map((f) => f.amount || 0), 0)
          return (
            <>
              {has(d.dynamic_risk_score) ? (
                <p className="mb-4 text-sm text-paint-2">
                  Live score <b className="text-paint">{fmtNum(d.dynamic_risk_score)}</b> against a base passport score of{' '}
                  <b className="text-paint">{fmtNum(d.base_passport_score ?? d.passport_risk_score)}</b>.
                </p>
              ) : null}
              <ol className="space-y-3">
                {factors.map((f, i) => (
                  <li key={f.key || i} className="reveal rounded-[10px] border border-seam bg-night/40 p-3" style={{ '--d': `${i * 60}ms` }}>
                    <div className="flex items-baseline justify-between gap-3">
                      <span className="font-semibold">
                        <span className="num mr-2 font-mono text-xs text-paint-3">{String(i + 1).padStart(2, '0')}</span>
                        {f.label}
                      </span>
                      {has(f.value) ? (
                        <span className="num font-mono text-sm text-paint-2">
                          {typeof f.value === 'number' ? fmtNum(f.value) : String(f.value)}
                          {f.unit ? ` ${f.unit}` : ''}
                        </span>
                      ) : null}
                    </div>
                    {f.amount !== null && maxAmount > 0 ? (
                      <div className="mt-2 flex items-center gap-3">
                        <div className="h-1.5 flex-1 rounded-full bg-night">
                          <div className="h-full rounded-full bg-hivis" style={{ width: `${(f.amount / maxAmount) * 100}%` }} />
                        </div>
                        <span className="num w-14 text-right font-mono text-xs text-paint-2">+{fmtNum(f.amount)}</span>
                      </div>
                    ) : null}
                    {f.detail ? <p className="mt-1.5 text-xs text-paint-3">{f.detail}</p> : null}
                  </li>
                ))}
              </ol>
            </>
          )
        }}
      </AsyncBlock>
    </Panel>
  )
}

/** Which inputs this passport actually has, read straight from the passport record. */
function passportInputs(road) {
  const surfaceKnown = has(road.surface_clean) && road.surface_clean !== 'unknown'
  const osmMatched = has(road.osm_highway) && road.osm_highway !== 'unmatched'
  return [
    { label: 'Road geometry', ok: !!road.geometry || has(road.length_m), detail: has(road.n_vertices) ? `${fmtInt(road.n_vertices)} vertices, PMGSY DRRP` : 'PMGSY DRRP network' },
    { label: 'Surface type', ok: surfaceKnown, detail: surfaceKnown ? `${humanize(road.surface_clean)}${has(road.surface_match_dist_m) ? `, matched within ${fmtNum(road.surface_match_dist_m, 0)} m` : ''}` : 'No HeiGIT surface match' },
    { label: 'OSM road class', ok: osmMatched, detail: osmMatched ? humanize(road.osm_highway) : 'No OpenStreetMap match' },
    { label: 'Settlements nearby', ok: has(road.habitations_250m), detail: has(road.habitations_250m) ? `${fmtInt(road.habitations_250m)} habitations within 250 m` : 'Not recorded' },
    { label: 'Schools & facilities', ok: has(road.total_facilities_250m) || has(road.osm_edu_150m), detail: has(road.total_facilities_250m) ? `${fmtInt(road.total_facilities_250m)} facilities within 250 m` : 'Not recorded' },
  ]
}

function Evidence({ road, risk, assessment }) {
  const evidence = risk.data?.evidence
  const inputs = Array.isArray(evidence)
    ? evidence.map((e) => ({ label: e.label || humanize(e.source), ok: e.status ? e.status === 'present' || e.status === 'verified' : !!e.ok, detail: e.detail }))
    : passportInputs(road)

  return (
    <Panel className="lg:col-span-5" eyebrow="Trust" title="Confidence & evidence" delay={200}>
      <AsyncBlock state={assessment} compact loadingLabel="Weighing the evidence">
        {(a) => <ConfidenceMeter confidence={a.data_confidence} />}
      </AsyncBlock>
      <h3 className="display mt-6 text-lg font-bold">What the passport is built on</h3>
      <ul className="mt-3 space-y-2.5">
        {inputs.map((e) => (
          <li key={e.label} className="flex items-start gap-3">
            <span className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full ${e.ok ? 'bg-hivis text-hivis-ink' : 'border border-seam-2 text-paint-3'}`}>
              <Icon name={e.ok ? 'check' : 'close'} size={12} strokeWidth={2.5} />
            </span>
            <span>
              <span className={`block text-sm font-semibold ${e.ok ? '' : 'text-paint-2'}`}>{e.label}</span>
              {e.detail ? <span className="block text-xs text-paint-3">{e.detail}</span> : null}
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function Exposure({ road }) {
  return (
    <Panel className="lg:col-span-5" eyebrow="Vulnerable road users" title="Who lives along it" delay={240}>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-[12px] border border-seam bg-seam">
        <Metric label="People within 250 m" value={fmtInt(road.pop_within_250m)} />
        <Metric label="Habitations within 250 m" value={fmtInt(road.habitations_250m)} />
        <Metric label="Nearest habitation" value={fmtDistance(road.nearest_habitation_m)} />
        <Metric label="Schools within 150 m" value={fmtInt(road.osm_edu_150m)} hint={has(road.edu_pmgsy_250m) ? `${fmtInt(road.edu_pmgsy_250m)} PMGSY education sites ≤ 250 m` : null} />
        <Metric label="Medical within 250 m" value={fmtInt(road.medical_250m)} />
        <Metric label="All facilities ≤ 250 m" value={fmtInt(road.total_facilities_250m)} />
      </dl>
      {road.school_zone_flag ? (
        <p className="mt-4 inline-flex items-center gap-2 rounded-full border border-risk-medium/50 bg-risk-medium/10 px-3 py-1.5 text-sm">
          <Icon name="school" size={16} /> Flagged as a school zone
        </p>
      ) : null}
    </Panel>
  )
}

function Recommendation({ road, plan }) {
  const iv = interventionMeta(road.recommended_intervention)
  return (
    <Panel className="lg:col-span-7" eyebrow="Recommendation" title="What to fix" delay={280}>
      <div className="relative overflow-hidden rounded-[14px] bg-sign p-6 text-white shadow-[inset_0_0_0_3px_#0b6b44,inset_0_0_0_5px_rgba(255,255,255,.85)]">
        <p className="font-mono text-[10px] tracking-[0.2em] text-white/70">RECOMMENDED TREATMENT</p>
        <p className="display mt-2 text-3xl font-black leading-tight sm:text-4xl">{iv.label}</p>
        {iv.description ? <p className="mt-3 max-w-xl text-sm text-white/85">{iv.description}</p> : null}
      </div>
      {plan ? <div className="mt-6"><TreatmentList plan={plan} /></div> : null}
      <div className="mt-5 flex flex-wrap gap-2">
        <Link to={`/plan?district_id=${road.district_id}`} className="btn-primary text-xs">
          <Icon name="plan" size={16} /> Plan {districtLabel(road.district_id).toLowerCase()}
        </Link>
        <Link to={`/map?district=${road.district_id}`} className="btn-ghost text-xs">
          <Icon name="map" size={16} /> See the district on the map
        </Link>
      </div>
    </Panel>
  )
}

function PassportView({ erId, byCode }) {
  const road = useApi((signal) => api.road(erId, { signal }), [erId])
  // A road code can open this page, but everything after that asks by the exact ER_ID.
  const exactId = road.data?.er_id
  const risk = useApi((signal) => api.roadRisk(exactId, { signal }), [exactId], { enabled: !!exactId })
  const base = useApi((signal) => api.roadAssessment(exactId, {}, { signal }), [exactId], { enabled: !!exactId })
  const [live, setLive] = useState(null)
  const assessment = live ? { data: live.assessment } : base

  if (road.data === undefined && road.loading) return <Skeleton label={`Opening passport ${erId}`} />
  if (road.error && road.data === undefined) {
    return (
      <>
        <PageHeader km="03" eyebrow="Road Safety Passport" title={`ER ${erId}`} />
        <div className="panel">
          <ErrorState
            error={road.error}
            onRetry={road.reload}
            title={road.error.status === 404 && road.error.code !== 'HTTP_404' ? 'No passport for this ID' : undefined}
          />
          <div className="flex justify-center pb-8">
            <Link to="/passport" className="btn-ghost text-xs">Look up another road</Link>
          </div>
        </div>
      </>
    )
  }
  const r = road.data
  const m = tierMeta(r.risk_tier)

  return (
    <>
      <header className="reveal panel mb-4 overflow-hidden">
        <div className="grid items-center gap-6 p-5 sm:p-7 lg:grid-cols-[1fr_auto]">
          <div className="min-w-0">
            <p className="eyebrow">KM 03 · Road Safety Passport · ER {r.er_id}</p>
            <h1 className="display mt-2 text-4xl font-black leading-[1.05] sm:text-6xl">{r.road_name || `Segment ${r.er_id}`}</h1>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <RiskBadge tier={r.risk_tier} />
              <span className="sign-plate text-xs">{districtLabel(r.district_id)}</span>
              {r.road_category ? <span className="rounded-full border border-seam-2 px-2.5 py-1 font-mono text-[11px] text-paint-2">{r.road_category}</span> : null}
              {r.surface_clean ? <span className="rounded-full border border-seam-2 px-2.5 py-1 text-[11px] text-paint-2">Surface: {humanize(r.surface_clean)}</span> : null}
            </div>
          </div>
          <div className="w-[230px] justify-self-center">
            <Gauge value={r.passport_risk_score} max={100} color={m.color} size={230} unit="risk score / 100" ticks={5} display={fmtNum(r.passport_risk_score, 0)} label="Passport risk score" />
          </div>
        </div>
      </header>

      {byCode ? (
        <p role="note" className="mb-4 flex items-start gap-3 rounded-[12px] border border-seam-2 bg-deck p-4 text-sm">
          <Icon name="info" size={18} className="mt-0.5 shrink-0 text-paint-2" />
          <span>Several roads can share the code <b className="font-mono">{erId}</b>. This is the first one found. To open an exact road, use its ER_ID.</span>
        </p>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-8" eyebrow="Geometry" title="Shape of the road" delay={80}>
          {r.geometry ? (
            <SegmentMap geometry={r.geometry} tier={r.risk_tier} className="h-72 sm:h-80" />
          ) : (
            <Empty title="No geometry returned" icon="map">The passport record came without a line geometry.</Empty>
          )}
          <dl className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-[12px] border border-seam bg-seam sm:grid-cols-4">
            <Metric label="Length" value={fmtDistance(r.length_m)} />
            <Metric label="Tightest curve" value={has(r.min_curve_radius_m) ? fmtNum(r.min_curve_radius_m, 0) : '—'} unit="m radius" />
            <Metric label="Sharp curves" value={fmtInt(r.sharp_curve_count)} />
            <Metric label="Hairpins" value={fmtInt(r.hairpin_count)} />
            <Metric label="Max deflection" value={has(r.max_deflection_deg) ? fmtNum(r.max_deflection_deg, 0) : '—'} unit="°" />
            <Metric label="Sinuosity" value={fmtNum(r.sinuosity, 2)} hint="1.00 = dead straight" />
            <Metric label="Straight-line span" value={fmtDistance(r.straight_dist_m)} />
            <Metric label="Vertex density" value={fmtNum(r.vertex_density_per_km, 1)} unit="/ km" />
          </dl>
        </Panel>
        <SpeedFit road={r} />
        <LiveAssessment road={r} base={base} live={live} onLive={setLive} />
        <ContributingRisks risk={risk} />
        <Evidence road={r} risk={risk} assessment={assessment} />
        <Exposure road={r} />
        <Recommendation road={r} plan={assessment.data?.recommended_interventions} />
      </div>
    </>
  )
}

export default function Passport() {
  const { erId } = useParams()
  if (!erId) return <Lookup />
  const road = parseRoadId(erId)
  if (!road) {
    return (
      <>
        <PageHeader km="03" eyebrow="Road Safety Passport" title="Invalid road ID" />
        <div className="panel">
          <Empty title={`"${erId}" is not a road ID`} icon="alert">Use an ER_ID number, or a DRRP road code such as RR(VR)D-0144.</Empty>
          <div className="flex justify-center pb-8"><Link to="/passport" className="btn-ghost text-xs">Look up a road</Link></div>
        </div>
      </>
    )
  }
  return <PassportView key={road.id} erId={road.id} byCode={road.kind === 'drrp'} />
}
