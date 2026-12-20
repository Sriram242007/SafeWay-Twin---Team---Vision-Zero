const intIN = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })
const oneIN = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 })

const isNum = (v) => typeof v === 'number' && Number.isFinite(v)

/** 71049 -> "71,049"; 2500000 -> "25,00,000" (Indian grouping). */
export const fmtInt = (v) => (isNum(v) ? intIN.format(v) : '—')
export const fmtNum = (v, digits = 1) =>
  isNum(v) ? new Intl.NumberFormat('en-IN', { maximumFractionDigits: digits }).format(v) : '—'
export const fmtPct = (part, whole) => (isNum(part) && isNum(whole) && whole > 0 ? `${oneIN.format((part / whole) * 100)}%` : '—')

/** Rupees with lakh / crore compaction: 2500000 -> "₹25 L", 34000000 -> "₹3.4 Cr". */
export function fmtINR(v, { compact = true } = {}) {
  if (!isNum(v)) return '—'
  if (!compact || Math.abs(v) < 100000) return `₹${intIN.format(v)}`
  if (Math.abs(v) >= 1e7) return `₹${oneIN.format(v / 1e7)} Cr`
  return `₹${oneIN.format(v / 1e5)} L`
}

export function fmtDistance(m) {
  if (!isNum(m)) return '—'
  if (m >= 1000) return `${oneIN.format(m / 1000)} km`
  return `${intIN.format(Math.round(m))} m`
}

export const fmtSpeed = (v) => (isNum(v) ? `${intIN.format(Math.round(v))}` : '—')

/** "school_zone_rumble_strips" -> "School zone rumble strips" */
export function humanize(key) {
  if (!key) return '—'
  const s = String(key).replace(/[_-]+/g, ' ').trim().toLowerCase()
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/** "20 Dec, 09:15" in Indian time; empty for a value that is not a date. */
export function fmtWhen(iso) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' }).format(d)
}

export function fmtTime(date, opts = {}) {
  return new Intl.DateTimeFormat('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
    second: opts.seconds ? '2-digit' : undefined,
    hour12: false,
    timeZone: 'Asia/Kolkata',
  }).format(date)
}
