import Icon from './Icon.jsx'

/** Page furniture: headers, panels, readouts and tables. */

export function PageHeader({ title, children, actions }) {
  return (
    <header className="reveal flex flex-col gap-4 pb-6 md:flex-row md:items-end md:justify-between">
      <div>
        <h1 className="display text-4xl font-extrabold leading-tight sm:text-5xl">{title}</h1>
        {children ? <p className="mt-2 max-w-2xl text-sm text-paint-2 sm:text-base">{children}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  )
}

/** One choice out of a few, shown side by side. options: [[value, label, icon?]] */
export function Segmented({ value, onChange, options, label }) {
  return (
    <div className="grid auto-cols-fr grid-flow-col gap-1 rounded-[10px] border border-seam bg-night p-1" role="group" aria-label={label}>
      {options.map(([v, text, icon]) => (
        <button
          key={v}
          type="button"
          aria-pressed={value === v}
          onClick={() => onChange(v)}
          className={`inline-flex items-center justify-center gap-2 rounded-[8px] px-3 py-2 text-sm font-semibold transition ${
            value === v ? 'bg-paint text-night' : 'text-paint-2 hover:text-paint'
          }`}
        >
          {icon ? <Icon name={icon} size={16} /> : null} {text}
        </button>
      ))}
    </div>
  )
}

export function Panel({ eyebrow, title, action, children, className = '', bodyClass = 'p-5', delay = 0, as: Tag = 'section' }) {
  return (
    <Tag className={`panel reveal ${className}`} style={{ '--d': `${delay}ms` }}>
      {(eyebrow || title || action) && (
        <div className="flex items-start justify-between gap-3 px-5 pt-5">
          <div>
            {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
            {title ? <h2 className="display mt-1 text-2xl font-bold leading-none">{title}</h2> : null}
          </div>
          {action}
        </div>
      )}
      <div className={bodyClass}>{children}</div>
    </Tag>
  )
}

/** A labelled metric in an instrument-cluster style readout. */
export function Readout({ label, value, unit, hint, className = '', big = false }) {
  return (
    <div className={className}>
      <p className="eyebrow">{label}</p>
      <p className={`mt-1 flex items-baseline gap-1 font-semibold ${big ? 'text-3xl' : 'text-xl'}`}>
        <span>{value}</span>
        {unit ? <span className="text-sm font-normal text-paint-2">{unit}</span> : null}
      </p>
      {hint ? <p className="mt-0.5 text-xs text-paint-3">{hint}</p> : null}
    </div>
  )
}

/** Chart / table switch so every chart has a readable table twin. */
export function ViewToggle({ value, onChange }) {
  return (
    <div className="inline-flex rounded-[8px] border border-seam p-0.5" role="group" aria-label="Display as">
      {['chart', 'table'].map((v) => (
        <button
          key={v}
          type="button"
          onClick={() => onChange(v)}
          aria-pressed={value === v}
          className={`rounded-[6px] px-2.5 py-1 text-xs capitalize transition ${
            value === v ? 'bg-seam text-paint' : 'text-paint-3 hover:text-paint'
          }`}
        >
          {v}
        </button>
      ))}
    </div>
  )
}

export function DataTable({ columns, rows, caption }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead>
          <tr className="border-b border-seam">
            {columns.map((c) => (
              <th key={c.key} scope="col" className={`eyebrow py-2 pr-3 font-normal ${c.align === 'right' ? 'text-right' : ''}`}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.key ?? i} className="border-b border-seam/60 last:border-0">
              {columns.map((c) => (
                <td key={c.key} className={`num py-2 pr-3 ${c.align === 'right' ? 'text-right' : ''}`}>
                  {c.render ? c.render(r) : r[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
