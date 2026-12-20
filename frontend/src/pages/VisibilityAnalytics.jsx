import { Link } from 'react-router'
import { api } from '../api/client.js'
import { HBarChart } from '../components/Charts.jsx'
import { DataTable, PageHeader, Panel } from '../components/Layout.jsx'
import { AsyncBlock, Empty } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { fmtWhen, fmtInt, fmtNum, humanize } from '../lib/format.js'

const GROUPS = [
  ['by_day_night', 'Day or night (model)'],
  ['by_weather', 'Weather (model)'],
  ['by_visibility', 'Visibility (OpenCV)'],
  ['by_screening', 'Brightness (OpenCV)'],
]
const roadCell = (r) => (r.er_id ? <Link to={`/passport/${r.er_id}`} className="text-hivis hover:underline">{r.road_name || `ER ${r.er_id}`}</Link> : 'No road')

export default function VisibilityAnalytics() {
  const state = useApi((signal) => api.visibilityAnalytics({ limit: 20 }, { signal }), [])
  return (
    <>
      <PageHeader km="08" eyebrow="Photo evidence" title="Visibility analytics">
        What the vision models and OpenCV read from photos sent by drivers and officials.
      </PageHeader>
      <AsyncBlock
        state={state}
        isEmpty={(d) => !d.total_photos}
        empty={<div className="panel"><Empty title="No photos checked yet" icon="info">Check a photo in AI inspection or in the driver app and it is counted here.</Empty></div>}
      >
        {(data) => (
          <div className="space-y-4">
            <p className="text-sm text-paint-2">{fmtInt(data.total_photos)} photos checked. Each model’s answer is an unverified estimate.</p>
            <div className="grid gap-4 lg:grid-cols-2">
              {GROUPS.map(([key, title]) => (
                <Panel key={key} title={title}>
                  {data[key].length ? (
                    <HBarChart data={data[key].map((c) => ({ label: humanize(c.key), value: c.count }))} />
                  ) : (
                    <Empty title="No answers" icon="info">This model has not run on any photo.</Empty>
                  )}
                </Panel>
              ))}
            </div>
            <Panel title="By road">
              {data.roads.length ? (
                <DataTable
                  caption="Photos by road"
                  columns={[
                    { key: 'road', label: 'Road', render: roadCell },
                    { key: 'photos', label: 'Photos', align: 'right' },
                    { key: 'mean_low_visibility_index', label: 'Mean low-visibility', align: 'right', render: (r) => fmtNum(r.mean_low_visibility_index, 2) },
                    { key: 'low_light_photos', label: 'Dark photos', align: 'right' },
                    { key: 'potholes_found', label: 'Potholes', align: 'right' },
                  ]}
                  rows={data.roads.map((r) => ({ ...r, key: r.er_id }))}
                />
              ) : (
                <p className="text-sm text-paint-2">No photo has been linked to a road yet.</p>
              )}
            </Panel>
            <Panel title="Recent photos">
              <DataTable
                caption="Recent photo checks"
                columns={[
                  { key: 'checked_at', label: 'Checked', render: (r) => fmtWhen(r.checked_at) },
                  { key: 'road', label: 'Road', render: roadCell },
                  { key: 'source', label: 'From', render: (r) => humanize(r.source) },
                  { key: 'day_night', label: 'Day or night', render: (r) => (r.day_night ? humanize(r.day_night) : 'Not checked') },
                  { key: 'weather_class', label: 'Weather', render: (r) => (r.weather_class ? humanize(r.weather_class) : 'Not checked') },
                  { key: 'visibility_tier', label: 'Visibility', render: (r) => humanize(r.visibility_tier) },
                ]}
                rows={data.recent.map((r, i) => ({ ...r, key: i }))}
              />
            </Panel>
          </div>
        )}
      </AsyncBlock>
    </>
  )
}
