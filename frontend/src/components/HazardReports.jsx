import { Link } from 'react-router'
import { api } from '../api/client.js'
import { useApi } from '../hooks/useApi.js'
import { fmtWhen } from '../lib/format.js'
import { reportLabel } from '../lib/risk.js'
import Icon from './Icon.jsx'
import { AsyncBlock } from './States.jsx'

const ICON = { pothole: 'alert', near_miss: 'alert', missing_sign: 'flag', faded_marking: 'route', poor_lighting: 'info' }

/** Reports drivers sent in, newest first: for one road, or for the whole network. */
export default function HazardReports({ erId, limit = 5 }) {
  const state = useApi((signal) => api.hazardReports({ er_id: erId, limit }, { signal }), [erId, limit])
  return (
    <AsyncBlock
      state={state}
      compact
      loadingLabel="Loading reports"
      isEmpty={(d) => !d?.length}
      empty={<p className="py-3 text-sm text-paint-2">{erId ? 'No driver has reported a hazard on this road.' : 'No reports yet. Drivers send them from the Driver page, without signing in.'}</p>}
    >
      {(reports) => (
        <ol className="divide-y divide-seam/70">
          {reports.map((r) => (
            <li key={r.report_id} className="flex items-start gap-3 py-3">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-seam-2 text-paint-2">
                <Icon name={ICON[r.hazard_type] || 'flag'} size={15} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{reportLabel(r.hazard_type)}</p>
                {r.description ? <p className="break-words text-sm text-paint-2">{r.description}</p> : null}
                {!erId ? (
                  <p className="num font-mono text-[11px] text-paint-3">
                    {r.er_id ? <Link to={`/passport/${r.er_id}`} className="hover:text-hivis">ER {r.er_id} →</Link> : `${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`}
                  </p>
                ) : null}
              </div>
              <time dateTime={r.reported_at} className="shrink-0 pt-0.5 text-xs text-paint-3">{fmtWhen(r.reported_at)}</time>
            </li>
          ))}
        </ol>
      )}
    </AsyncBlock>
  )
}
