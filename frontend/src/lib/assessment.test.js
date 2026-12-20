import { existsSync, readFileSync } from 'node:fs'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { assessPhoto } from '../api/photoAssessment.js'
import {
  boxLabels,
  cleanDistrict,
  conditionFields,
  conditionProblem,
  confidenceStreams,
  countList,
  detectionList,
  districtLabel,
  EMPTY_CONDITIONS,
  hazardGroup,
  hazardTile,
  isDistrict,
  lightingView,
  parseRoadId,
  photoProblem,
  scoreTiles,
  tidyDetail,
  visibilityTile,
  weatherView,
} from './assessment.js'
import { modelEvidence } from './modelEvidence.js'
import { nightOf, reportLabel } from './risk.js'

const vis = (lighting, extra = {}) => ({ lighting, low_light_screening: { screening_status: 'likely_nighttime_or_low_light' }, ...extra })

describe('day or night', () => {
  it('shows an ACDC prediction as a model estimate, never as fact', () => {
    const v = lightingView(vis({ lighting_class: 'night', status: 'ml_predicted_unverified', source_type: 'day_night_classifier', confidence: 0.97 }), { hadPhoto: true })
    expect(v).toMatchObject({ state: 'predicted', title: 'Night', confidence: 0.97 })
  })
  it('says the model did not run instead of guessing from a dark photo', () => {
    const v = lightingView(vis({ lighting_class: 'unknown', status: 'unavailable', source_type: 'none' }), { hadPhoto: true })
    expect(v).toMatchObject({ state: 'offline', title: 'Not classified', screening: 'The frame is dark' })
  })
  it('separates an official entry from no data', () => {
    expect(lightingView(vis({ lighting_class: 'day', status: 'verified' })).state).toBe('entered')
    expect(lightingView(undefined).state).toBe('none')
  })
})

describe('the five scores', () => {
  it('never turns missing data into a zero', () => {
    const tiles = scoreTiles({
      road_risk_score: { score: null, status: 'insufficient_data' },
      speed_risk_score: { score: null, compatibility_status: 'UNKNOWN_NO_TELEMETRY', active_advisory_speed_kmph: 20 },
      current_hazard_assessment: { status: 'no_hazards_detected_in_observation', hazard_risk_score: 0, pothole_detector_status: 'not_provided', field_hazard_reports_count: 0 },
      visibility_assessment: { visibility_risk_score: null },
      weather_assessment: { weather_risk_score: null, status: 'unavailable' },
    })
    expect(tiles.map((t) => t.score)).toEqual([null, null, null, null, null])
    expect(tiles[1].note).toBe('Estimated advisory 20 km/h')
    expect(tiles[2].headline).toBe('Not checked')
  })
  it('keeps a real zero when a photo was checked', () => {
    expect(hazardTile({ status: 'no_hazards_detected_in_observation', hazard_risk_score: 0, pothole_detector_status: 'evaluated' })).toMatchObject({ score: 0, headline: 'None seen' })
  })
  it('names what was seen and adds driver reports', () => {
    const t = hazardTile({ status: 'hazards_detected', hazard_risk_score: 40, pothole_detector_status: 'evaluated', pothole_count: 1, nighttime_road_users: { class_counts: { person: 2 } }, field_hazard_reports_count: 1 })
    expect(t).toMatchObject({ score: 40, headline: '2 people, 1 pothole', note: 'Plus 1 driver report' })
  })
  it('does not claim a photo was checked when only a driver reported', () => {
    expect(hazardTile({ status: 'hazards_detected', hazard_risk_score: 12, pothole_detector_status: 'not_provided', field_hazard_reports_count: 1 })).toMatchObject({ score: 12, headline: '1 driver report', note: 'No photo yet' })
  })
  it('does not call a dark road a clear view', () => {
    const t = visibilityTile({ visibility_risk_score: 12, visibility_tier: 'good', opencv_indicators: {}, lighting: {}, low_light_screening: { screening_status: 'likely_nighttime_or_low_light' } })
    expect(t.headline).toBe('Sharp but dark')
  })
  it('reads weather from the model or an entry', () => {
    expect(weatherView({ status: 'ml_predicted_unverified', weather_class: 'foggy', confidence: 0.6 })).toMatchObject({ title: 'Fog', state: 'predicted' })
    expect(weatherView({ status: 'unavailable', weather_class: 'unknown' }).title).toBe('Unknown')
  })
})

describe('confidence', () => {
  it('marks each input as present, estimated or missing', () => {
    const rows = confidenceStreams({ stream_scores: { road_safety_passport: 1, speed_telemetry: null, weather_classification: 0.5 }, unverified_or_proxy_streams: ['weather_classification'] })
    expect(rows.map((r) => r.state)).toEqual(['present', 'missing', 'estimate'])
  })
  it('turns engine detail into words', () => {
    expect(tidyDetail('Derived from hairpins=10, sharp_curves=163, min_R=14.0m, sinuosity=1.52.')).toBe('Hairpins 10, sharp curves 163, min R 14.0 m, sinuosity 1.52')
    expect(tidyDetail('habitations_250m=14, nearest_habitation_m=1.1.')).toBe('Habitations within 250 m 14, nearest habitation in metres 1.1')
  })
})

describe('conditions form', () => {
  it('sends only what was entered, with a source for weather and light', () => {
    expect(Object.values(conditionFields(EMPTY_CONDITIONS)).every((v) => v === undefined)).toBe(true)
    const f = conditionFields({ ...EMPTY_CONDITIONS, speed: '0', weather: 'rainy', lighting: 'night', budget: '500000' })
    expect(f).toMatchObject({ observed_speed_kmph: 0, direction: 'forward', weather_class: 'rainy', lighting_class: 'night', budget_inr: 500000 })
    expect(f.weather_source).toBeTruthy()
    expect(f.lighting_source).toBeTruthy()
  })
  it('explains bad input', () => {
    expect(conditionProblem(EMPTY_CONDITIONS, 500)).toBeNull()
    expect(conditionProblem({ ...EMPTY_CONDITIONS, speed: '301' }, 500)).toMatch(/300/)
    expect(conditionProblem({ ...EMPTY_CONDITIONS, speed: '1.2.3' }, 500)).toMatch(/Speed/)
    expect(conditionProblem({ ...EMPTY_CONDITIONS, speed: '40', chainage: '900' }, 500)).toMatch(/500 m/)
  })
})

describe('photos and detections', () => {
  it('refuses files the API would refuse', () => {
    expect(photoProblem({ type: 'image/gif', size: 10 })).toMatch(/JPEG/)
    expect(photoProblem({ type: 'image/png', size: 11 * 1024 * 1024 })).toMatch(/10 MB/)
    expect(photoProblem({ type: 'image/jpeg', size: 1000 })).toBeNull()
  })
  it('counts in plain words', () => {
    expect(countList({ person: 2, car: 1, bus: 0 })).toBe('2 people, 1 car')
    expect(detectionList([{ label: 'traffic light' }, { label: 'traffic light' }])).toBe('2 traffic lights')
    expect(hazardGroup({ label: 'pothole' }).label).toBe('Road surface')
  })
  it('labels every box that has room', () => {
    const out = boxLabels([{ label: 'car', confidence: 0.7, bbox_norm: [0.2, 0.5, 0.2, 0.1] }, { label: 'bus', confidence: 0.9, bbox_norm: [0.6, 0.5, 0.2, 0.1] }, { label: 'car' }])
    expect(out.map((l) => l.label.text)).toEqual(['Bus 90%', 'Car 70%'])
  })
  it('never puts a label over another box, and lets people go before vehicles', () => {
    const car = { label: 'car', confidence: 0.95, bbox_norm: [0.69, 0.57, 0.09, 0.11] }
    const person = { label: 'person', confidence: 0.7, bbox_norm: [0.861, 0.59, 0.03, 0.12] }
    const [first] = boxLabels([car, person])
    expect(first.hazard).toBe(person)
    expect(first.label).toEqual({ text: '70%', align: 'left' })
    const twin = { ...person, confidence: 0.3, bbox_norm: [0.865, 0.6, 0.03, 0.12] }
    expect(boxLabels([person, twin]).map((l) => l.label)).toContain(null)
  })
  it('maps weather to its night version', () => {
    expect(['day_clear', 'rainy', 'foggy', 'night_rainy'].map(nightOf)).toEqual(['night', 'night_rainy', 'night_foggy', 'night_rainy'])
    expect(reportLabel('near_miss')).toBe('Near miss / harsh braking')
  })
})

describe('road and district IDs', () => {
  it('accepts ER_IDs and DRRP codes', () => {
    expect(parseRoadId(' 1017234 ')).toEqual({ id: '1017234', kind: 'er_id' })
    expect(parseRoadId('RR(VR)D-0144')).toEqual({ id: 'RR(VR)D-0144', kind: 'drrp' })
    expect([parseRoadId('0'), parseRoadId('-5'), parseRoadId(''), parseRoadId('<b>')]).toEqual([null, null, null, null])
  })
  it('keeps the minus sign for unassigned roads', () => {
    expect([cleanDistrict('-1'), cleanDistrict('5a4-2'), cleanDistrict('-')]).toEqual(['-1', '542', '-'])
    expect([isDistrict('-1'), isDistrict('-'), isDistrict('')]).toEqual([true, false, false])
    expect(districtLabel(-1)).toBe('Unassigned district')
  })
})

describe('full photo check', () => {
  afterEach(() => vi.unstubAllGlobals())
  const reply = (status, body) => new Response(JSON.stringify(body), { status })
  const file = new Blob(['x'], { type: 'image/jpeg' })

  const check = (roadUsers) => ({
    potholes: { status: 'checked', detections: [{ label: 'pothole' }] },
    road_users: roadUsers,
  })

  it('runs the photo check first, then asks the assessment for road users', async () => {
    const calls = []
    vi.stubGlobal('fetch', async (url, init) => {
      calls.push([url, init.body])
      return url.includes('photo-check') ? reply(200, check({ status: 'checked', detections: [{ label: 'car' }] })) : reply(200, { ok: true })
    })
    const r = await assessPhoto(7, file, { weather_class: undefined })
    expect(calls.map(([u]) => u)).toEqual(['/api/vision/photo-check', '/api/roads/7/assessment/image'])
    expect(calls[1][1].get('include_nighttime')).toBe('true')
    expect(calls[1][1].has('weather_class')).toBe(false)
    expect(r.hazards.map((h) => h.label)).toEqual(['pothole', 'car'])
  })
  it('still assesses the road when only the road-user model is missing', async () => {
    const calls = []
    vi.stubGlobal('fetch', async (url, init) => {
      calls.push(init.body)
      return url.includes('photo-check') ? reply(200, check({ status: 'unavailable' })) : reply(200, { ok: true })
    })
    const r = await assessPhoto(7, file)
    expect(calls[1].get('include_nighttime')).toBe('false')
    expect(r.hazards).toEqual([{ label: 'pothole' }])
  })
  it('passes on every other error', async () => {
    vi.stubGlobal('fetch', async () => reply(400, { error: { code: 'INVALID_IMAGE', message: 'x' } }))
    await expect(assessPhoto(7, file)).rejects.toMatchObject({ code: 'INVALID_IMAGE' })
  })
})

describe('published model results', () => {
  const read = (key) => {
    const url = new URL(`../../../${modelEvidence(key).source}`, import.meta.url)
    return existsSync(url) ? JSON.parse(readFileSync(url, 'utf8')) : null
  }
  it.runIf(read('day_night'))('matches the ACDC day/night report', () => {
    const r = read('day_night')
    expect(modelEvidence('day_night').metric).toBe(r.test_metrics.accuracy)
    expect(r.split_sizes.test).toBe(2496)
    expect(r.test_metrics.night_recall).toBeCloseTo(0.96, 2)
  })
  it.runIf(read('weather'))('matches the weather report', () => {
    expect(modelEvidence('weather').metric).toBe(read('weather').test_split_evaluation.accuracy)
    expect(JSON.stringify(read('weather'))).toContain('0.5556')
  })
  it.runIf(read('night_hazards'))('matches the night hazard report', () => {
    const r = read('night_hazards').semantic_mask_audit_per_class
    expect(modelEvidence('night_hazards').metric).toBe(r.car.image_level_presence_recall)
    expect([r.person, r.bicycle].map((c) => Math.round(c.image_level_presence_recall * 100))).toEqual([34, 8])
  })
  it.runIf(read('pothole'))('matches the report for the pothole model that is live', () => {
    expect(JSON.stringify(read('pothole'))).toContain(`"recall":${modelEvidence('pothole').metric}`)
  })
})
