import { humanize } from './format.js'

/**
 * Risk tiers as produced by the Road Safety Passport pipeline (low / medium / high / critical).
 * Green, amber, orange and red, checked for separation on the panel colour for all pairs (CVD and normal vision).
 * Each tier also carries a road-sign shape and a line weight, so colour is never the only cue.
 */
export const TIERS = ['low', 'medium', 'high', 'critical']

export const TIER_META = {
  low: { label: 'Low', color: '#2fb48c', weight: 2, shape: 'circle', order: 0 },
  medium: { label: 'Medium', color: '#ffcf5c', weight: 3, shape: 'triangle', order: 1 },
  high: { label: 'High', color: '#f07c2a', weight: 4, shape: 'diamond', order: 2 },
  critical: { label: 'Critical', color: '#cf1f3f', weight: 6, shape: 'octagon', order: 3 },
}

export const UNKNOWN_TIER = { label: 'Unrated', color: '#8a9ab3', weight: 2, shape: 'circle', order: -1 }

export const tierMeta = (tier) => TIER_META[String(tier || '').toLowerCase()] || UNKNOWN_TIER

/** Speed compatibility statuses from src/speed/schemas.py CompatibilityStatus. */
export const COMPAT_META = {
  SAFE: { label: 'Safe speed', tier: 'low', headline: 'Speed fits the road' },
  CAUTION: { label: 'Caution', tier: 'medium', headline: 'Ease off' },
  UNSAFE_MODERATE: { label: 'Unsafe', tier: 'high', headline: 'Slow down' },
  UNSAFE_CRITICAL: { label: 'Critical', tier: 'critical', headline: 'Slow down now' },
}

export const compatMeta = (status) => COMPAT_META[status] || { label: status || 'Unknown', tier: null, headline: '—' }

/** Hazard types from src/speed/schemas.py HazardType. */
export const HAZARD_LABEL = {
  HAIRPIN_CURVE: 'Hairpin curve',
  SHARP_CURVE: 'Sharp curve',
  MODERATE_CURVE: 'Curve',
  SPEED_GEOMETRY_MISMATCH: 'Speed–geometry mismatch',
  SCHOOL_ZONE: 'School zone',
  LEGAL_SPEED_ZONE: 'Speed limit zone',
}

/** What a driver can report (Driver page) and what officials see. */
export const REPORT_TYPES = [
  ['pothole', 'Pothole'],
  ['animal', 'Animals on road'],
  ['pedestrian_crossing', 'Pedestrians crossing'],
  ['faded_marking', 'Faded road marking'],
  ['missing_sign', 'Missing or hidden sign'],
  ['poor_lighting', 'Poor lighting'],
  ['near_miss', 'Near miss / harsh braking'],
  ['other', 'Other'],
]
export const reportLabel = (type) => REPORT_TYPES.find(([t]) => t === type)?.[1] || humanize(type)

/** The same weather, after dark. */
export const nightOf = (weather) =>
  ({ day_clear: 'night', rainy: 'night_rainy', foggy: 'night_foggy' })[weather] || weather

export const WEATHER_OPTIONS = [
  { value: 'day_clear', label: 'Clear day' },
  { value: 'rainy', label: 'Rain' },
  { value: 'foggy', label: 'Fog' },
  { value: 'night', label: 'Night' },
  { value: 'night_rainy', label: 'Night · rain' },
  { value: 'night_foggy', label: 'Night · fog' },
]
