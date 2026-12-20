import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client.js'
import { HBarChart } from '../components/Charts.jsx'
import { DataTable, PageHeader, Panel, Segmented } from '../components/Layout.jsx'
import { RiskBadge } from '../components/Risk.jsx'
import { AsyncBlock, Empty } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { fmtInt, fmtPct } from '../lib/format.js'

const roadCell = (r) => <Link to={`/passport/${r.er_id}`} className="text-hivis hover:underline">{r.road_name || `ER ${r.er_id}`}</Link>
const kmph = (key, label) => ({ key, label, align: 'right', render: (r) => Math.round(r[key]) })
const tier = { key: 'risk_tier', label: 'Risk', render: (r) => <RiskBadge tier={r.risk_tier} /> }

export default function SpeedAnalytics() {
  const [source, setSource] = useState('gps')
  const state = useApi((signal) => api.speedAnalytics({ source, limit: 20 }, { signal }), [source])

  return (
    <>
      <PageHeader km="07" eyebrow="Observed speeds" title="Speed analytics">Speeds recorded from drives, and roads whose shape asks for less than their design speed.</PageHeader>
      <div className="mb-4 max-w-md">
        <Segmented label="Readings from" value={source} onChange={setSource} options={[['gps', 'Real GPS drives'], ['simulated', 'Simulated drives']]} />
      </div>
      <AsyncBlock state={state}>
        {(data) => (
          <div className="space-y-4">
            <Panel title={source === 'gps' ? 'Speed hotspots' : 'Speed hotspots (simulated, not real traffic)'}>
              <p className="mb-3 text-sm text-paint-2">
                {fmtInt(data.readings_by_source.gps)} GPS and {fmtInt(data.readings_by_source.simulated)} simulated readings recorded. A road needs {data.min_readings_for_hotspot} readings before its share means much.
              </p>
              {data.hotspots.length ? (
                <DataTable
                  caption="Speed hotspots"
                  columns={[
                    { key: 'road', label: 'Road', render: roadCell },
                    tier,
                    { key: 'readings', label: 'Readings', align: 'right', render: (r) => `${fmtInt(r.readings)}${r.enough_readings ? '' : ' (too few)'}` },
                    { key: 'share', label: 'Over advised', align: 'right', render: (r) => fmtPct(r.over_advisory_share, 1) },
                    kmph('p85_speed_kmph', '85th percentile km/h'),
                    kmph('max_speed_kmph', 'Top km/h'),
                  ]}
                  rows={data.hotspots.map((r) => ({ ...r, key: r.er_id }))}
                />
              ) : (
                <Empty title="No readings yet" icon="info">
                  {source === 'gps' ? 'Drivers who turn on speed sharing appear here.' : 'Run a simulated route in the driver app to see it here.'}
                </Empty>
              )}
            </Panel>
            {data.design_gap ? (
              <>
                <Panel title="Design speed against advised speed">
                  <p className="mb-3 text-sm text-paint-2">
                    From road passports, not from traffic: {fmtInt(data.design_gap.segments_with_gap)} of {fmtInt(data.design_gap.total_segments)} roads have curves that call for less than their design speed.
                  </p>
                  <HBarChart data={data.design_gap.bands.map((b) => ({ label: b.label, value: b.segments }))} />
                </Panel>
                <Panel title="Largest gaps">
                  <DataTable
                    caption="Largest gaps between design and advised speed"
                    columns={[{ key: 'road', label: 'Road', render: roadCell }, tier, kmph('design_speed_kmph', 'Design km/h'), kmph('advisory_speed_kmph', 'Advised km/h'), kmph('gap_kmph', 'Gap km/h')]}
                    rows={data.design_gap.largest.map((r) => ({ ...r, key: r.er_id }))}
                  />
                </Panel>
              </>
            ) : null}
          </div>
        )}
      </AsyncBlock>
    </>
  )
}
