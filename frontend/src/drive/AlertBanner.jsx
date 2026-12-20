import { Link } from 'react-router'
import { TierGlyph } from '../components/Risk.jsx'
import { compatMeta, tierMeta } from '../lib/risk.js'
import { useDrive } from './useDrive.js'

const LEVEL_TIER = { critical: 'critical', warning: 'high', caution: 'medium', info: 'low' }

/** The one thing the driver should know now. Further alerts follow in a short list. */
export default function AlertBanner({ compact = false }) {
  const { alerts, result, running } = useDrive()
  const [top, ...more] = alerts
  const status = compatMeta(result?.compatibility_status)
  const tier = top ? LEVEL_TIER[top.level] : result ? status.tier : null
  const title = top?.title || (result ? status.headline : running ? 'Finding your road…' : 'Ready when you are')
  const action = top?.action || (result ? result.recommended_speed_message : 'Start a drive to get warnings.')
  const color = tierMeta(tier).color

  const body = (
    <div
      role="status"
      aria-live="assertive"
      className={`rounded-[14px] border-2 transition-colors ${compact ? 'px-4 py-3' : 'px-5 py-5'}`}
      style={{
        borderColor: tier ? color : 'var(--color-seam)',
        background: tier ? `${color}26` : 'var(--color-night)',
        '--alert': color,
        animation: top?.level === 'critical' ? 'alert-pulse 1.2s infinite' : 'none',
      }}
    >
      <div className="flex items-center gap-3">
        {tier ? <TierGlyph tier={tier} size={compact ? 16 : 26} /> : null}
        <div className="min-w-0">
          <p className={`display font-extrabold leading-tight ${compact ? 'text-lg' : 'text-3xl sm:text-4xl'}`}>{title}</p>
          <p className={compact ? 'text-sm' : 'mt-1 text-lg'}>{action}</p>
        </div>
      </div>
      {!compact && more.length ? (
        <ul className="mt-4 space-y-1.5 border-t border-paint/15 pt-3 text-sm">
          {more.slice(0, 2).map((a) => (
            <li key={a.key} className="flex items-center gap-2">
              <TierGlyph tier={LEVEL_TIER[a.level]} size={11} />
              <span><b>{a.title}.</b> {a.action}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
  return compact ? <Link to="/drive/live" className="block">{body}</Link> : body
}
