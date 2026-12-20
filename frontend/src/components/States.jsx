import Icon from './Icon.jsx'

/** Placeholder shapes in roughly the layout that is coming. `label` is for screen readers. */
export function Skeleton({ label = 'Loading', compact = false }) {
  return (
    <div role="status" aria-live="polite" className={compact ? 'space-y-3 py-2' : 'grid gap-4 lg:grid-cols-12'}>
      <span className="sr-only">{label}…</span>
      {compact
        ? ['w-2/3', 'w-full', 'w-5/6'].map((w) => <div key={w} className={`skeleton h-5 ${w}`} />)
        : ['lg:col-span-7', 'lg:col-span-5', 'lg:col-span-5', 'lg:col-span-7'].map((w, i) => (
            <div key={i} className={`panel space-y-3 p-5 ${w}`}>
              <div className="skeleton h-6 w-1/3" />
              <div className="skeleton h-32 w-full" />
              <div className="skeleton h-4 w-3/4" />
            </div>
          ))}
    </div>
  )
}

/** Work in progress with no layout to hint at, such as models reading a photo. */
export function Loading({ label = 'Loading road data', className = '', compact = false }) {
  return (
    <div role="status" aria-live="polite" className={`flex flex-col items-center justify-center gap-3 ${compact ? 'py-6' : 'py-14'} ${className}`}>
      <div className="relative h-2 w-40 overflow-hidden rounded-full bg-night">
        <div
          className="absolute inset-0"
          style={{
            background: 'repeating-linear-gradient(90deg, var(--color-hivis) 0 18px, transparent 18px 30px)',
            animation: 'lane-sweep 0.7s linear infinite',
            opacity: 0.85,
          }}
        />
      </div>
      <span className="eyebrow">{label}…</span>
    </div>
  )
}

export function Empty({ title = 'Nothing here yet', children, icon = 'route', className = '' }) {
  return (
    <div className={`flex flex-col items-center justify-center gap-2 px-6 py-12 text-center ${className}`}>
      <span className="grid h-11 w-11 place-items-center rounded-full border border-seam-2 text-paint-2">
        <Icon name={icon} />
      </span>
      <p className="font-semibold">{title}</p>
      {children ? <div className="max-w-sm text-sm text-paint-2">{children}</div> : null}
    </div>
  )
}

/**
 * One error state for the whole app. A missing service (offline, 404, 501, 503) reads as
 * "not available yet" rather than as a failure, and always shows the API's own message.
 */
export function ErrorState({ error, onRetry, title, className = '', compact = false }) {
  const unavailable = error?.isUnavailable
  const offline = error?.code === 'NETWORK_ERROR'
  const heading =
    title || (offline ? 'The server is offline' : unavailable ? 'Not available yet' : 'Something went wrong')
  return (
    <div
      role="alert"
      className={`flex flex-col items-center justify-center gap-2 px-6 text-center ${compact ? 'py-6' : 'py-12'} ${className}`}
    >
      <span
        className={`grid h-11 w-11 place-items-center rounded-full border ${
          unavailable ? 'border-seam-2 text-paint-2' : 'border-risk-critical/60 text-danger'
        }`}
      >
        <Icon name={unavailable ? 'info' : 'alert'} />
      </span>
      <p className="font-semibold">{heading}</p>
      <p className="max-w-md text-sm text-paint-2">{error?.message || 'Unknown error.'}</p>
      {error?.code ? <code className="font-mono text-[11px] text-paint-3">{error.code}</code> : null}
      {offline ? (
        <p className="max-w-md text-xs text-paint-3">
          Start the FastAPI backend on port 8000, or set <code className="font-mono">VITE_API_PROXY_TARGET</code> in{' '}
          <code className="font-mono">frontend/.env.local</code>.
        </p>
      ) : null}
      {onRetry ? (
        <button type="button" onClick={onRetry} className="btn-ghost mt-2">
          <Icon name="refresh" size={16} /> Try again
        </button>
      ) : null}
    </div>
  )
}

/** Wrap an async block: loading → error → empty → children(data). Holds old data while refetching. */
export function AsyncBlock({ state, isEmpty, empty, loadingLabel, compact, children }) {
  const { data, error, loading, reload } = state
  if (data === undefined && loading) return <Skeleton label={loadingLabel} compact={compact} />
  if (error && data === undefined) return <ErrorState error={error} onRetry={reload} compact={compact} />
  if (data !== undefined && isEmpty?.(data)) return empty || <Empty />
  if (data === undefined) return null
  return <div className={`transition-opacity ${loading ? 'opacity-50' : ''}`}>{children(data)}</div>
}
