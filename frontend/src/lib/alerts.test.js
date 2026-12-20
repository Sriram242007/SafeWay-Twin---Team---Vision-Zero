import { describe, expect, it } from 'vitest'
import { alertsFor, createAnnouncer, spokenDistance, travelDirection } from './alerts.js'

const comparison = { compared_advisory_speed_kmph: 30, weather_adjusted_advisory_speed_kmph: 30 }
const curve = { hazard_id: 'curve-1-2', hazard_type: 'SHARP_CURVE', distance_m: 212, is_high_risk_approach: true }
const warning = { warning_type: 'HIGH_RISK_CURVE_APPROACH', distance_to_hazard_m: 212, reference_speed_kmph: 30, severity: 'WARNING', stage: 'ADVANCE' }
const base = { matched_er_id: 1, speed_comparison: comparison, compatibility_status: 'SAFE', upcoming_hazards: [], warnings: [], reported_hazards: [] }

describe('alertsFor', () => {
  it('warns before a sharp curve with the distance and the speed to slow to', () => {
    const [a] = alertsFor({ ...base, upcoming_hazards: [curve], warnings: [warning], compatibility_status: 'UNSAFE_CRITICAL' })
    expect(a.speech).toBe('Sharp curve in 200 metres. Slow to 30.')
  })

  it('lowers the curve speed in bad weather', () => {
    const wet = { ...comparison, weather_adjusted_advisory_speed_kmph: 20 }
    const [a] = alertsFor({ ...base, speed_comparison: wet, upcoming_hazards: [curve], warnings: [warning] })
    expect(a.action).toBe('Slow to 20 km/h')
  })

  it('mentions a curve at a fitting speed without telling the driver to slow down', () => {
    const [a] = alertsFor({ ...base, upcoming_hazards: [{ ...curve, is_high_risk_approach: false }] })
    expect(a.speech).toBe('Sharp curve in 200 metres.')
  })

  it('stays quiet about a curve the car is already on', () => {
    expect(alertsFor({ ...base, upcoming_hazards: [{ ...curve, distance_m: 5 }], warnings: [{ ...warning, distance_to_hazard_m: 5 }] })).toEqual([])
  })

  it('says a driver report is a report, and a school zone has no distance', () => {
    const result = {
      ...base,
      warnings: [{ warning_type: 'SCHOOL_ZONE_APPROACH', distance_to_hazard_m: 90 }],
      reported_hazards: [{ hazard_type: 'pothole', distance_m: 140, report_count: 2, latest_reported_at: 't' }],
    }
    const said = alertsFor(result).map((a) => a.speech)
    expect(said).toContain('Drivers reported: pothole, in 150 metres.')
    expect(said).toContain('School zone on this road. Watch for children.')
  })

  it('has nothing to say without a result', () => expect(alertsFor(null)).toEqual([]))
})

describe('createAnnouncer', () => {
  const caution = { key: 'a', kind: 'school', level: 'caution' }
  const critical = { key: 'b', kind: 'curve', level: 'critical' }

  it('does not repeat itself or talk over itself', () => {
    const an = createAnnouncer()
    expect(an.next([caution], { now: 0 })).toBe(caution)
    expect(an.next([caution], { now: 10000 })).toBeNull()
    expect(an.next([{ ...caution, key: 'c' }], { now: 2000 })).toBeNull()
  })

  it('lets a critical alert interrupt', () => {
    const an = createAnnouncer()
    an.next([caution], { now: 0 })
    expect(an.next([critical, caution], { now: 1000 })).toBe(critical)
  })

  it('leaves out alert types the driver turned off', () => {
    expect(createAnnouncer().next([critical, caution], { now: 0, kinds: { curve: false, school: true } })).toBe(caution)
  })
})

describe('travelDirection', () => {
  const at = (m, id = 1) => ({ matched_er_id: id, chainage_m: m })
  it('follows the movement along the road', () => {
    expect(travelDirection({ er_id: 1, chainage_m: 100 }, at(60))).toBe('reverse')
    expect(travelDirection({ er_id: 1, chainage_m: 100 }, at(103), 'reverse')).toBe('reverse')
    expect(travelDirection({ er_id: 1, chainage_m: 100 }, at(140), 'reverse')).toBe('forward')
    expect(travelDirection({ er_id: 2, chainage_m: 100 }, at(60))).toBe('forward')
  })
})

describe('spokenDistance', () => {
  it('rounds like a person would', () => expect([212, 130, 64, 3].map(spokenDistance)).toEqual([200, 150, 60, 10]))
})
