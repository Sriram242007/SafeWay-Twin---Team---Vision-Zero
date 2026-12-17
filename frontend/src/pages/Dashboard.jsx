import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client.js'
import { HBarChart, TierRibbon } from '../components/Charts.jsx'
import Icon from '../components/Icon.jsx'
import { DataTable, PageHeader, Panel, ViewToggle } from '../components/Layout.jsx'
import { TierGlyph } from '../components/Risk.jsx'
import { AsyncBlock, Empty, ErrorState, Loading } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { useCountUp } from '../hooks/useCountUp.js'
import { fmtInt, fmtNum, fmtPct, humanize } from '../lib/format.js'
import { interventionMeta } from '../lib/interventions.js'
import { TIER_META, TIERS } from '../lib/risk.js'

const sum = (obj) => Object.values(obj || {}).reduce((s, v) => s + (Number(v) || 0), 0)
const toRows = (obj, labelFor = humanize) =>
  Object.entries(obj || {})
    .map(([key, value]) => ({ key, label: labelFor(key), value: Number(value) || 0 }))
    .sort((a, b) => b.value - a.value)

function HeroCount({ value }) {
  const v = useCountUp(value)
  return <span>{fmtInt(Math.round(v))}</span>
}

function NetworkPanel({ summary }) {
  const [view, setView] = useState('chart')
  const total = summary.total_segments
  const tiers = summary.risk_tier_distribution || {}
  const severe = (tiers.high || 0) + (tiers.critical || 0)
  return (
    <Panel
      className="lg:col-span-7"
      eyebrow="Network under watch"
      action={<ViewToggle value={view} onChange={setView} />}
      delay={60}
    >
      <p className="text-[clamp(56px,9vw,112px)] font-semibold leading-[0.9] tracking-[-0.03em]">
        <HeroCount value={total} />
      </p>
      <p className="mt-2 text-paint-2">road segments carry a Road Safety Passport</p>

      <dl className="mt-7 grid grid-cols-2 gap-px overflow-hidden rounded-[12px] border border-seam bg-seam sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
        {[
          { label: 'High + critical', value: fmtInt(severe), hint: fmtPct(severe, total) },
          { label: 'School zones', value: fmtInt(summary.school_zone_segments), hint: fmtPct(summary.school_zone_segments, total) },
          { label: 'Speed mismatch', value: fmtInt(summary.speed_incompatible_segments), hint: fmtPct(summary.speed_incompatible_segments, total) },
          { label: 'Districts', value: fmtInt(summary.unique_districts ?? summary.districts?.length), hint: 'covered' },
        ].map((s) => (
          <div key={s.label} className="bg-deck p-4">
            <dt className="eyebrow text-[10px]">{s.label}</dt>
            <dd className="mt-1.5 text-2xl font-semibold">{s.value}</dd>
            <dd className="num font-mono text-xs text-paint-3">{s.hint}</dd>
          </div>
        ))}
      </dl>

      <div className="mt-8">
        <div className="mb-3 flex items-baseline justify-between">
          <h3 className="display text-xl font-bold">Risk tiers</h3>
          <span className="eyebrow">Passport score bands</span>
        </div>
        {view === 'chart' ? (
          <TierRibbon distribution={tiers} />
        ) : (
          <DataTable
            caption="Segments by risk tier"
            columns={[
              { key: 'label', label: 'Tier', render: (r) => <span className="inline-flex items-center gap-2"><TierGlyph tier={r.key} size={10} />{r.label}</span> },
              { key: 'value', label: 'Segments', align: 'right', render: (r) => fmtInt(r.value) },
              { key: 'share', label: 'Share', align: 'right', render: (r) => fmtPct(r.value, sum(tiers)) },
            ]}
            rows={TIERS.map((t) => ({ key: t, label: TIER_META[t].label, value: tiers[t] || 0 }))}
          />
        )}
      </div>
    </Panel>
  )
}

function Watchlist() {
  const state = useApi((signal) => api.roads({ risk_tier: 'critical', limit: 8 }, { signal }), [])
  return (
    <Panel
      className="lg:col-span-5"
      eyebrow="Critical watchlist"
      title="Roads to fix first"
      delay={140}
      bodyClass="px-2 pb-3 pt-3"
      action={
        <Link to="/map" className="btn-quiet px-2 py-1 text-xs">
          Map <Icon name="arrow" size={14} />
        </Link>
      }
    >
      <AsyncBlock
        state={state}
        compact
        loadingLabel="Finding critical roads"
        isEmpty={(d) => !d?.items?.length}
        empty={<Empty title="No critical segments returned" icon="check">The API reports no segments in the critical tier.</Empty>}
      >
        {(d) => (
          <>
            <ol className="divide-y divide-seam/70">
              {d.items.map((r, i) => (
                <li key={r.er_id} className="reveal" style={{ '--d': `${200 + i * 50}ms` }}>
                  <Link
                    to={`/passport/${r.er_id}`}
                    className="group flex items-center gap-3 rounded-[10px] px-3 py-3 transition hover:bg-deck-2"
                  >
                    <span className="num w-6 font-mono text-xs text-paint-3">{String(i + 1).padStart(2, '0')}</span>
                    <TierGlyph tier={r.risk_tier} size={12} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-semibold">{r.road_name || `Segment ${r.er_id}`}</span>
                      <span className="num block truncate font-mono text-[11px] text-paint-3">
                        ER {r.er_id} · D{r.district_id} · {r.road_category || '—'}
                        {r.school_zone_flag ? ' · school zone' : ''}
                      </span>
                    </span>
                    <span className="text-right">
                      <span className="num block font-mono text-lg font-semibold">{fmtNum(r.passport_risk_score)}</span>
                      <span className="eyebrow block text-[9px]">score</span>
                    </span>
                    <Icon name="arrow" size={16} className="text-paint-3 transition group-hover:translate-x-0.5 group-hover:text-hivis" />
                  </Link>
                </li>
              ))}
            </ol>
            {d.total > d.items.length ? (
              <p className="px-3 pt-3 text-xs text-paint-3">
                Showing {d.items.length} of {fmtInt(d.total)} critical segments.
              </p>
            ) : null}
          </>
        )}
      </AsyncBlock>
    </Panel>
  )
}

function DistributionPanel({ eyebrow, title, data, labelFor, className, delay, note, color }) {
  const [view, setView] = useState('chart')
  const rows = toRows(data, labelFor)
  const total = sum(data)
  return (
    <Panel className={className} eyebrow={eyebrow} title={title} delay={delay} action={rows.length ? <ViewToggle value={view} onChange={setView} /> : null}>
      {!rows.length ? (
        <Empty title="No data returned">The summary endpoint did not include this breakdown.</Empty>
      ) : view === 'chart' ? (
        <HBarChart data={rows} total={total} color={color} />
      ) : (
        <DataTable
          caption={title}
          columns={[
            { key: 'label', label: 'Category' },
            { key: 'value', label: 'Segments', align: 'right', render: (r) => fmtInt(r.value) },
            { key: 'share', label: 'Share', align: 'right', render: (r) => fmtPct(r.value, total) },
          ]}
          rows={rows}
        />
      )}
      {note ? <p className="mt-3 text-xs text-paint-3">{note}</p> : null}
    </Panel>
  )
}

function VisibilityPanel({ visibility }) {
  const classes = visibility?.class_distribution
  return (
    <Panel className="lg:col-span-5" eyebrow="Day · night · weather" title="Visibility" delay={260}>
      {!visibility ? (
        <div className="flex flex-col items-start gap-3 py-4">
          <div className="flex items-center gap-2 text-paint-2">
            <span className="h-2 w-2 rounded-full bg-paint-3" style={{ animation: 'blink 1.6s infinite' }} />
            <span className="eyebrow">Awaiting vision module</span>
          </div>
          <p className="text-sm text-paint-2">
            Visibility statistics appear here once the backend's vision module reports them. Nothing is shown until then.
          </p>
          <Link to="/inspect" className="btn-ghost mt-1 text-xs">
            <Icon name="inspect" size={16} /> Try an image inspection
          </Link>
        </div>
      ) : (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <p className="eyebrow">Images assessed</p>
              <p className="mt-1 text-3xl font-semibold">{fmtInt(visibility.images_assessed)}</p>
            </div>
            <div>
              <p className="eyebrow">Mean low-visibility index</p>
              <p className="mt-1 text-3xl font-semibold">{fmtNum(visibility.mean_low_visibility_index, 2)}</p>
              <p className="text-xs text-paint-3">0 = clear · 1 = very poor</p>
            </div>
          </div>
          {classes ? <HBarChart data={toRows(classes)} total={sum(classes)} color="#eef0ea" /> : null}
        </div>
      )}
    </Panel>
  )
}

const EXPLORE = [
  { to: '/drive', icon: 'drive', title: 'Drive a risky road', text: 'Replay a critical segment at speed and hear the warnings a driver would get.' },
  { to: '/map', icon: 'map', title: 'Scan the network', text: 'Every passport on a night map, coloured and weighted by risk.' },
  { to: '/plan', icon: 'plan', title: 'Spend a budget', text: 'See which treatments come first for a district.' },
  { to: '/inspect', icon: 'inspect', title: 'Inspect a photo', text: 'Upload a dashcam frame for hazard and visibility analysis.' },
]

function ExplorePanel() {
  return (
    <section className="reveal lg:col-span-7" style={{ '--d': '320ms' }} aria-labelledby="explore-h">
      <div className="mb-3 flex items-baseline justify-between">
        <h2 id="explore-h" className="display text-2xl font-bold">Next exits</h2>
        <span className="eyebrow">Explore the platform</span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {EXPLORE.map((e, i) => (
          <Link
            key={e.to}
            to={e.to}
            className="group relative overflow-hidden rounded-[14px] border border-sign-2/60 bg-sign/90 p-5 text-white shadow-[inset_0_0_0_3px_#0b6b44,inset_0_0_0_4.5px_rgba(255,255,255,.8)] transition hover:-translate-y-0.5 hover:brightness-110"
          >
            <span className="font-mono text-[10px] tracking-[0.2em] text-white/70">EXIT {String(i + 1).padStart(2, '0')}</span>
            <span className="mt-2 flex items-center justify-between gap-3">
              <span className="display text-2xl font-extrabold leading-none">{e.title}</span>
              <Icon name="arrow" size={22} className="shrink-0 transition group-hover:translate-x-1" />
            </span>
            <span className="mt-2 block text-sm text-white/80">{e.text}</span>
          </Link>
        ))}
      </div>
    </section>
  )
}

export default function Dashboard() {
  const summary = useApi((signal) => api.roadsSummary({ signal }), [])

  return (
    <>
      <PageHeader km="01" eyebrow="Tamil Nadu · rural road network" title={<>Every road,<br className="hidden sm:block" /> scored before it fails.</>}>
        Road Safety Passports rate each segment on geometry, speed fit, surface and who lives along it. Start with the worst, then drive it.
      </PageHeader>

      {summary.data === undefined && summary.loading ? (
        <Loading label="Reading passports" />
      ) : summary.error && summary.data === undefined ? (
        <div className="panel">
          <ErrorState error={summary.error} onRetry={summary.reload} title={summary.error.code === 'NETWORK_ERROR' ? undefined : 'Network statistics unavailable'} />
        </div>
      ) : (
        <div className={`grid gap-4 lg:grid-cols-12 ${summary.loading ? 'opacity-60' : ''}`}>
          <NetworkPanel summary={summary.data} />
          <Watchlist />
          <DistributionPanel
            className="lg:col-span-7"
            eyebrow="Recommended treatments"
            title="Intervention summary"
            data={summary.data.intervention_distribution}
            labelFor={(k) => interventionMeta(k).label}
            delay={200}
            note="Count of segments per recommended treatment in the passport data. Costs come from the planner."
          />
          <DistributionPanel
            className="lg:col-span-5"
            eyebrow="Carriageway"
            title="Surface condition"
            data={summary.data.surface_distribution}
            delay={240}
            color="#eef0ea"
            note={
              summary.data.surface_distribution?.unknown
                ? `${fmtPct(summary.data.surface_distribution.unknown, sum(summary.data.surface_distribution))} of segments have no surface match yet.`
                : null
            }
          />
          <VisibilityPanel visibility={summary.data.visibility} />
          <ExplorePanel />
        </div>
      )}
    </>
  )
}
