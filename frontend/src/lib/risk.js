/**
 * Risk tiers as produced by the Road Safety Passport pipeline (low / medium / high / critical).
 * Colours passed the dataviz validator on the dark surface for all pairs (CVD and normal vision).
 * Each tier also carries a road-sign shape and a line weight, so colour is never the only cue.
 */
export const TIERS = ['low', 'medium', 'high', 'critical']

export const TIER_META = {
  low: { label: 'Low', color: '#4aa3df', weight: 2, shape: 'circle', order: 0 },
  medium: { label: 'Medium', color: '#e0b43a', weight: 3, shape: 'triangle', order: 1 },
  high: { label: 'High', color: '#e5701c', weight: 4, shape: 'diamond', order: 2 },
  critical: { label: 'Critical', color: '#d8287a', weight: 6, shape: 'octagon', order: 3 },
}

export const UNKNOWN_TIER = { label: 'Unrated', color: '#767c73', weight: 2, shape: 'circle', order: -1 }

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

export const WEATHER_OPTIONS = [
  { value: 'day_clear', label: 'Clear day' },
  { value: 'rainy', label: 'Rain' },
  { value: 'foggy', label: 'Fog' },
  { value: 'night', label: 'Night' },
  { value: 'night_rainy', label: 'Night · rain' },
  { value: 'night_foggy', label: 'Night · fog' },
]
