import { humanize } from './format.js'
import { compatMeta } from './risk.js'

/**
 * Plain-language readings of the Risk Intelligence Engine's answer
 * (src/risk_engine/risk_models.py `CentralRiskAssessment`).
 *
 * Two rules from the backend carry through everything here: a missing input is "unknown", never
 * "safe", and a model's guess is never shown as a confirmed fact.
 */

const isNum = (v) => typeof v === 'number' && Number.isFinite(v)

/* ------------------------------------------------------------------ photos */

export const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']
export const PHOTO_MAX_BYTES = 10 * 1024 * 1024

/** Why a file can't be sent, or null when it can. */
export function photoProblem(file) {
  if (!file) return 'Choose an image first.'
  if (!PHOTO_TYPES.includes(file.type)) return 'Use a JPEG, PNG or WebP image.'
  if (file.size > PHOTO_MAX_BYTES) return 'That image is over 10 MB.'
  return null
}

/** Detection groups from src/vision/nighttime_hazard_detector.py. Every box also carries a text label. */
export const HAZARD_GROUP = {
  road_user: { label: 'Road user', color: '#d4ff3a' },
  animal_obstacle: { label: 'Animal or obstacle', color: '#e0b43a' },
  traffic_control: { label: 'Signal or sign', color: '#4aa3df' },
  surface_defect: { label: 'Road surface', color: '#e5701c' },
}
export const hazardGroup = (h) =>
  HAZARD_GROUP[h?.hazard_group] || (h?.label === 'pothole' ? HAZARD_GROUP.surface_defect : HAZARD_GROUP.road_user)

const IRREGULAR = { person: 'people', bus: 'buses' }

/** { car: 2, person: 1 } -> "2 cars, 1 person" */
export function countList(counts) {
  return Object.entries(counts || {})
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([label, n]) => {
      const word = label.replace(/_/g, ' ')
      return `${n} ${n === 1 ? word : IRREGULAR[word] || `${word}s`}`
    })
    .join(', ')
}

/** [{ label: 'car' }, { label: 'car' }] -> "2 cars" */
export const detectionList = (hazards) =>
  countList((hazards || []).reduce((acc, h) => ({ ...acc, [h.label]: (acc[h.label] || 0) + 1 }), {}))

/** Every box from a photo check, whichever model drew it. */
export const checkHazards = (check) => [...(check?.potholes?.detections || []), ...(check?.road_users?.detections || [])]

const VEHICLE = new Set(['car', 'bus', 'truck', 'train'])
const overlaps = (a, b) => a.left < b.left + b.width && b.left < a.left + a.width && a.top < b.top + b.height && b.top < a.top + a.height

/**
 * Pick a label for each box: the name and confidence, just the confidence, or none when it would cover
 * another label or sit on someone else's box. People and other exposed road users choose before vehicles.
 * Sizes are fractions of the photo, worked out for a 320 px wide one so phones stay readable.
 */
export function boxLabels(hazards) {
  const LINE = 0.09
  const boxes = (hazards || [])
    .filter((h) => Array.isArray(h?.bbox_norm) && h.bbox_norm.length === 4)
    .sort((a, b) => VEHICLE.has(a.label) - VEHICLE.has(b.label) || (b.confidence ?? 0) - (a.confidence ?? 0))
    .map((hazard) => {
      const [xc, yc, width, height] = hazard.bbox_norm
      return { hazard, left: xc - width / 2, top: yc - height / 2, width, height }
    })
  const placed = []
  return boxes.map((box) => {
    const percent = `${Math.round((box.hazard.confidence ?? 0) * 100)}%`
    const name = `${humanize(box.hazard.label)} ${percent}`
    const inside = box.top < LINE
    const options = [name, percent].flatMap((text) => ['left', 'right'].map((align) => ({ text, align })))
    const label = options.find(({ text, align }) => {
      const width = (text.length * 6.2 + 14) / 320
      const left = align === 'left' ? box.left : box.left + box.width - width
      // Reach below the box's top edge, so a label never hangs just above a neighbour and seems to name it.
      const rect = { left, width, top: inside ? box.top : box.top - LINE, height: LINE + 0.1 }
      if (left < 0 || left + width > 1 || placed.some((p) => overlaps(rect, p)) || boxes.some((o) => o !== box && overlaps(rect, o))) return false
      placed.push(rect)
      return true
    })
    return { hazard: box.hazard, name, inside, label: label || null }
  })
}

/* ------------------------------------------------------------------ day or night */

const SCREENING = {
  likely_nighttime_or_low_light: 'The frame is dark',
  borderline_low_light: 'The frame is dim',
  likely_daytime: 'The frame is bright',
}

/**
 * Day or night, and who says so. `hadPhoto` separates "no photo was sent" from
 * "a photo was sent and the ACDC classifier gave no answer".
 */
export function lightingView(visibility, { hadPhoto = false } = {}) {
  const light = visibility?.lighting || {}
  const screening = SCREENING[visibility?.low_light_screening?.screening_status] || null
  const label = light.lighting_class === 'night' ? 'Night' : light.lighting_class === 'day' ? 'Day' : null

  if (light.status === 'verified' && label) {
    return { state: 'entered', title: label, source: 'Entered by an official', confidence: null, screening }
  }
  if (light.status === 'ml_predicted_unverified' && label) {
    return {
      state: 'predicted',
      title: label,
      source: 'ACDC day/night model',
      confidence: isNum(light.confidence) ? light.confidence : null,
      screening,
    }
  }
  if (hadPhoto && light.source_type === 'day_night_classifier') {
    return { state: 'unsure', title: 'Not sure', source: 'ACDC day/night model', confidence: light.confidence ?? null, screening }
  }
  if (hadPhoto) return { state: 'offline', title: 'Not classified', source: 'ACDC day/night model did not run', confidence: null, screening }
  return { state: 'none', title: 'Unknown', source: 'No photo or entry yet', confidence: null, screening }
}

/* ------------------------------------------------------------------ weather */

const WEATHER_LABEL = { clear: 'Clear', day_clear: 'Clear', foggy: 'Fog', rainy: 'Rain' }
export const weatherLabel = (w) => WEATHER_LABEL[w] || (w && w !== 'unknown' ? humanize(w) : 'Unknown')

export function weatherView(weather) {
  const title = weatherLabel(weather?.weather_class)
  if (weather?.status === 'verified') return { state: 'entered', title, source: 'Entered by an official', confidence: null }
  if (weather?.status === 'ml_predicted_unverified') {
    return { state: 'predicted', title, source: 'Weather model', confidence: isNum(weather.confidence) ? weather.confidence : null }
  }
  return { state: 'none', title: 'Unknown', source: 'No photo or entry yet', confidence: null }
}

/* ------------------------------------------------------------------ the five scores */

function roadTile(road) {
  return {
    key: 'road',
    label: 'Road design',
    score: road?.score ?? null,
    tier: road?.risk_tier || null,
    headline: road?.risk_tier ? `${humanize(road.risk_tier)} risk` : 'Not enough data',
    note: road?.status === 'partial' ? 'Some inputs are missing' : 'Curves, speed gap, surface and people nearby',
  }
}

function speedTile(speed) {
  const status = speed?.compatibility_status
  if (!isNum(speed?.score)) {
    return {
      key: 'speed',
      label: 'Speed',
      score: null,
      tier: null,
      headline: 'No speed entered',
      note: isNum(speed?.active_advisory_speed_kmph) ? `Estimated advisory ${Math.round(speed.active_advisory_speed_kmph)} km/h` : 'Add a speed to check it',
    }
  }
  const meta = compatMeta(status)
  const advisory = speed.weather_surface_adjusted_advisory_kmph ?? speed.active_advisory_speed_kmph
  const known = !!meta.tier
  return {
    key: 'speed',
    label: 'Speed',
    score: speed.score,
    tier: meta.tier,
    headline: known ? meta.headline : 'Not enough data',
    note: isNum(advisory) ? `${Math.round(speed.observed_speed_kmph)} km/h against an advisory of ${Math.round(advisory)}` : `${Math.round(speed.observed_speed_kmph)} km/h entered`,
  }
}

/** A zero from "no reports and no photo" is not evidence of a clear road, so it is not shown as a score. */
export function hazardTile(hazard) {
  const checkedPhoto = hazard?.pothole_detector_status === 'evaluated' || !!hazard?.nighttime_road_users
  const reports = hazard?.field_hazard_reports_count || 0
  const base = { key: 'hazard', label: 'Hazards now', tier: null }
  const reportText = `${reports} driver report${reports === 1 ? '' : 's'}`

  if (!checkedPhoto && !reports) {
    return { ...base, score: null, headline: 'Not checked', note: 'No driver reports and no photo yet' }
  }
  const seen = { ...(hazard.nighttime_road_users?.class_counts || {}) }
  if (hazard.pothole_count) seen.pothole = hazard.pothole_count
  const found = countList(seen)
  if (hazard.status === 'hazards_detected') {
    return {
      ...base,
      score: hazard.hazard_risk_score ?? null,
      headline: found ? `${found.charAt(0).toUpperCase()}${found.slice(1)}` : reportText,
      note: found && reports ? `Plus ${reportText}` : found ? 'Seen in this photo' : checkedPhoto ? 'Nothing seen in this photo' : 'No photo yet',
    }
  }
  return { ...base, score: hazard.hazard_risk_score ?? null, headline: 'None seen', note: 'In this one photo only; the models miss many hazards' }
}

const VIS_TIER = {
  good: { label: 'Clear view', tier: 'low' },
  moderate: { label: 'Reduced', tier: 'medium' },
  poor: { label: 'Poor', tier: 'high' },
  severe: { label: 'Very poor', tier: 'critical' },
}
export const visibilityTier = (t) => VIS_TIER[t] || { label: 'Unknown', tier: null }

/**
 * The visibility index measures haze, contrast and blur. A sharp photo of a dark road scores "good",
 * so darkness is always said next to it.
 */
export function visibilityTile(vis) {
  const base = { key: 'visibility', label: 'Visibility' }
  if (!isNum(vis?.visibility_risk_score)) return { ...base, score: null, tier: null, headline: 'Unknown', note: 'Add a photo to measure it' }
  const night = vis.lighting?.lighting_class === 'night'
  const dark = vis.low_light_screening?.screening_status === 'likely_nighttime_or_low_light'
  const m = visibilityTier(vis.visibility_tier)
  if (!vis.opencv_indicators) {
    return { ...base, score: vis.visibility_risk_score, tier: m.tier, headline: m.label, note: 'Set by night alone; no photo measured' }
  }
  return {
    ...base,
    score: vis.visibility_risk_score,
    tier: m.tier,
    headline: (night || dark) && m.tier === 'low' ? 'Sharp but dark' : m.label,
    note: night || dark ? 'Measures haze, contrast and blur, not darkness' : 'From haze, contrast and blur in the photo',
  }
}

function weatherTile(weather) {
  const v = weatherView(weather)
  return {
    key: 'weather',
    label: 'Weather',
    score: weather?.weather_risk_score ?? null,
    tier: null,
    headline: v.title,
    note: v.confidence !== null ? `${v.source}, ${Math.round(v.confidence * 100)}% sure` : v.source,
  }
}

/** The engine's five scores, in reading order. They are separate on purpose and never averaged. */
export function scoreTiles(a) {
  return [
    roadTile(a?.road_risk_score),
    speedTile(a?.speed_risk_score),
    hazardTile(a?.current_hazard_assessment),
    visibilityTile(a?.visibility_assessment),
    weatherTile(a?.weather_assessment),
  ]
}

/* ------------------------------------------------------------------ confidence and gaps */

const STREAM_LABEL = {
  road_safety_passport: 'Road passport',
  speed_telemetry: 'Observed speed',
  pothole_detection: 'Pothole check',
  weather_classification: 'Weather',
  lighting_classification: 'Day or night',
  opencv_visibility_screening: 'Visibility from a photo',
  legal_speed_limit: 'Legal speed limit',
  advisory_speed_estimate: 'Advisory speed estimate',
}
export const streamLabel = (key) => STREAM_LABEL[key] || humanize(key)

/** One row per input the engine weighs: present, estimated or missing. */
export function confidenceStreams(conf) {
  const unverified = new Set(conf?.unverified_or_proxy_streams || [])
  return Object.entries(conf?.stream_scores || {}).map(([key, score]) => ({
    key,
    label: streamLabel(key),
    score,
    state: score === null || score === undefined ? 'missing' : unverified.has(key) ? 'estimate' : 'present',
  }))
}

const COMPONENT_LABEL = {
  horizontal_alignment: 'Curves and bends',
  speed_design_gap: 'Speed against geometry',
  surface_condition: 'Road surface',
  vru_exposure: 'People and schools nearby',
}
export const componentLabel = (name) => COMPONENT_LABEL[name] || humanize(name)

/** "Derived from hairpins=10, min_R=14.0m." -> "Hairpins 10, min R 14.0 m" */
export function tidyDetail(text) {
  if (!text) return ''
  const s = String(text)
    .replace(/^Derived from\s+/i, '')
    .replace(/(\w)=(?=[\d.-])/g, '$1 ')
    .replace(/_(\d+)m\b/g, ' within $1 m')
    .replace(/_m(?= [\d.-])/g, ' in metres')
    .replace(/_/g, ' ')
    .replace(/(\d)m\b/g, '$1 m')
    .replace(/\.$/, '')
    .trim()
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/* ------------------------------------------------------------------ conditions form */

export const EMPTY_CONDITIONS = { speed: '', weather: '', lighting: '', chainage: '', direction: 'forward', budget: '' }
const ENTERED = 'Entered by an official in Blackspot Zero'

/** Form values -> API fields. Weather and lighting only count with a source, so one goes with each. */
export function conditionFields(form) {
  const hasSpeed = form.speed !== ''
  return {
    observed_speed_kmph: hasSpeed ? Number(form.speed) : undefined,
    direction: hasSpeed ? form.direction : undefined,
    chainage_m: hasSpeed && form.chainage !== '' ? Number(form.chainage) : undefined,
    weather_class: form.weather || undefined,
    weather_source: form.weather ? ENTERED : undefined,
    lighting_class: form.lighting || undefined,
    lighting_source: form.lighting ? ENTERED : undefined,
    budget_inr: form.budget !== '' ? Number(form.budget) : undefined,
  }
}

export function conditionProblem(form, lengthM) {
  const bad = (v) => v !== '' && !Number.isFinite(Number(v))
  if (bad(form.speed) || Number(form.speed) > 300) return 'Speed must be between 0 and 300 km/h.'
  if (bad(form.chainage)) return 'The position must be a number of metres.'
  if (form.chainage !== '' && isNum(lengthM) && Number(form.chainage) > lengthM) return `This road is only ${Math.round(lengthM)} m long.`
  if (form.chainage !== '' && form.speed === '') return 'Add a speed to check a position on the road.'
  if (bad(form.budget)) return 'The budget must be a number.'
  return null
}

/* ------------------------------------------------------------------ road IDs */

/** ER_ID (a whole number) or a DRRP road code such as "RR(VR)D-0144". */
export function parseRoadId(raw) {
  const id = String(raw ?? '').trim()
  if (/^\d+$/.test(id) && Number(id) > 0) return { id, kind: 'er_id' }
  if (id.length <= 40 && /^[A-Za-z][\w(). -]*$/.test(id)) return { id, kind: 'drrp' }
  return null
}

/** District filter text: digits with an optional leading minus, since -1 means "unassigned". */
export const cleanDistrict = (raw) => {
  const s = String(raw ?? '')
  return (s.trim().startsWith('-') ? '-' : '') + s.replace(/\D/g, '')
}
export const isDistrict = (v) => /^-?\d+$/.test(String(v ?? ''))
export const districtLabel = (id) => (Number(id) < 0 ? 'Unassigned district' : `District ${id}`)
