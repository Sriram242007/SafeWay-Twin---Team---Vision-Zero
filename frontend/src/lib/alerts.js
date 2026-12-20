import { HAZARD_LABEL, reportLabel } from './risk.js'

/**
 * Turns one speed check (backend `DriverSpeedResponse`) into short driver alerts, most urgent first,
 * and decides which of them to say out loud. Nothing here invents a hazard: every alert comes from a
 * warning, a curve, a school flag or a driver report in the response.
 */

const LEVEL = { INFO: 'info', CAUTION: 'caution', WARNING: 'warning', CRITICAL: 'critical' }
const CURVES = new Set(['HAIRPIN_CURVE', 'SHARP_CURVE', 'MODERATE_CURVE'])
/** A curve closer than this is already underfoot: too late to warn about. */
const TOO_LATE_M = 15
/** Curves taken at a fitting speed are still mentioned from here. */
const HEADS_UP_M = 250

/** Distances are said the way people say them: to 50 m when far, 10 m when near. */
export function spokenDistance(m) {
  const step = m >= 100 ? 50 : 10
  return Math.max(step, Math.round(m / step) * step)
}

/** Weather and surface lower the whole road's advisory; lower a single curve's by the same share. */
function curveTarget(target, comparison) {
  const base = comparison?.compared_advisory_speed_kmph
  const adjusted = comparison?.weather_adjusted_advisory_speed_kmph
  const factor = base > 0 && adjusted < base ? adjusted / base : 1
  return Math.max(10, Math.floor((target * factor) / 5) * 5)
}

export function alertsFor(result) {
  if (!result) return []
  const road = result.matched_er_id
  const comparison = result.speed_comparison
  const curves = (result.upcoming_hazards || []).filter((h) => CURVES.has(h.hazard_type) && h.distance_m > TOO_LATE_M)
  const alerts = []

  const fast = (result.warnings || [])
    .filter((w) => w.warning_type === 'HIGH_RISK_CURVE_APPROACH' && w.distance_to_hazard_m > TOO_LATE_M)
    .sort((a, b) => a.distance_to_hazard_m - b.distance_to_hazard_m)[0]
  if (fast) {
    const curve = curves.find((h) => h.distance_m === fast.distance_to_hazard_m)
    const name = HAZARD_LABEL[curve?.hazard_type] || 'Curve'
    const target = curveTarget(fast.reference_speed_kmph, comparison)
    alerts.push({
      kind: 'curve',
      key: `curve:${curve?.hazard_id ?? road}:${fast.stage}`,
      level: LEVEL[fast.severity] || 'warning',
      title: `${name} in ${spokenDistance(fast.distance_to_hazard_m)} m`,
      action: `Slow to ${target} km/h`,
      speech: `${name} in ${spokenDistance(fast.distance_to_hazard_m)} metres. Slow to ${target}.`,
    })
  }

  // The next curve may be fine at this speed while a later one is not, so both can be worth saying.
  const ahead = curves.find((h) => h.hazard_type !== 'MODERATE_CURVE' && h.distance_m <= HEADS_UP_M)
  if (ahead && !ahead.is_high_risk_approach) {
    const name = HAZARD_LABEL[ahead.hazard_type]
    alerts.push({
      kind: 'curve',
      key: `curve:${ahead.hazard_id}:ahead`,
      level: 'caution',
      title: `${name} in ${spokenDistance(ahead.distance_m)} m`,
      action: 'Your speed fits it',
      speech: `${name} in ${spokenDistance(ahead.distance_m)} metres.`,
    })
  }

  for (const h of result.reported_hazards || []) {
    const name = reportLabel(h.hazard_type)
    const where = spokenDistance(h.distance_m)
    alerts.push({
      kind: 'report',
      key: `report:${road}:${h.hazard_type}:${h.latest_reported_at}`,
      level: 'caution',
      title: `${name} reported in ${where} m`,
      action: `By ${h.report_count} driver${h.report_count === 1 ? '' : 's'}, not yet checked`,
      speech: `Drivers reported: ${name.toLowerCase()}, in ${where} metres.`,
    })
  }

  const school = (result.warnings || []).some((w) => w.warning_type === 'SCHOOL_ZONE_APPROACH')
  if (school) {
    alerts.push({
      kind: 'school',
      key: `school:${road}`,
      level: 'caution',
      title: 'School zone on this road',
      action: 'Watch for children',
      speech: 'School zone on this road. Watch for children.',
    })
  }

  if (!fast && ['UNSAFE_MODERATE', 'UNSAFE_CRITICAL'].includes(result.compatibility_status)) {
    const target = Math.round(comparison.weather_adjusted_advisory_speed_kmph)
    alerts.push({
      kind: 'speed',
      key: `speed:${road}:${result.compatibility_status}`,
      level: result.compatibility_status === 'UNSAFE_CRITICAL' ? 'critical' : 'warning',
      title: 'Too fast for this road',
      action: `Slow to ${target} km/h`,
      speech: `Slow down. The advised speed here is ${target}.`,
    })
  }

  const rank = { critical: 0, warning: 1, caution: 2, info: 3 }
  return alerts.sort((a, b) => rank[a.level] - rank[b.level])
}

/** Each alert is said once, then again only after a while; speeding is repeated sooner. */
const REPEAT_MS = { speed: 20000, default: 120000 }
/** Leave room to finish one sentence before starting the next, unless the next one is critical. */
const GAP_MS = 5000

export function createAnnouncer() {
  const said = new Map()
  let last = { at: -Infinity, level: null }
  return {
    /** The alert to say now, or null. `kinds` holds the alert types the driver turned on. */
    next(alerts, { now = Date.now(), kinds } = {}) {
      const due = alerts.find((a) => {
        if (kinds && !kinds[a.kind]) return false
        return now - (said.get(a.key) ?? -Infinity) >= (REPEAT_MS[a.kind] || REPEAT_MS.default)
      })
      if (!due) return null
      const interrupts = due.level === 'critical' && last.level !== 'critical'
      if (now - last.at < GAP_MS && !interrupts) return null
      said.set(due.key, now)
      last = { at: now, level: due.level }
      return due
    },
    reset() {
      said.clear()
      last = { at: -Infinity, level: null }
    },
  }
}

/** Direction along the road from how the matched position moves, so "ahead" is right both ways. */
export function travelDirection(previous, result, current = 'forward') {
  if (!previous || previous.er_id !== result.matched_er_id) return current
  const moved = result.chainage_m - previous.chainage_m
  return Math.abs(moved) < 8 ? current : moved > 0 ? 'forward' : 'reverse'
}
