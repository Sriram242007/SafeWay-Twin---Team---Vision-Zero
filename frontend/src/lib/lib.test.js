import { describe, expect, it } from 'vitest'
import { ApiError, buildUrl, toApiError } from '../api/client.js'
import { fmtDistance, fmtINR, fmtInt, humanize } from './format.js'
import { buildSimulatedRoute, haversineM, lineCoords } from './geo.js'
import { tierMeta, TIERS } from './risk.js'

describe('api client', () => {
  it('treats a missing road as an answer, not a missing feature', () => {
    const missing = toApiError(404, { error: { code: 'SEGMENT_NOT_FOUND', message: 'No road segment found near you.' } })
    expect(missing.isUnavailable).toBe(false)
    expect(toApiError(404, null).isUnavailable).toBe(true)
  })

  it('drops empty query values', () => {
    expect(buildUrl('/api/roads', { limit: 10, risk_tier: '', district_id: undefined, bbox: null, x: false })).toBe('/api/roads?limit=10&x=false')
  })

  it('reads the standard error envelope', () => {
    const e = toApiError(404, { error: { code: 'SEGMENT_NOT_FOUND', message: 'Road segment ER_ID 9 was not found.', details: { er_id: 9 } } })
    expect(e).toBeInstanceOf(ApiError)
    expect(e.code).toBe('SEGMENT_NOT_FOUND')
    expect(e.message).toMatch(/not found/)
    expect(e.details).toEqual({ er_id: 9 })
  })

  it('reads FastAPI validation errors', () => {
    const e = toApiError(422, { detail: [{ loc: ['body', 'observed_speed_kmph'], msg: 'Input should be less than or equal to 300' }] })
    expect(e.code).toBe('VALIDATION_ERROR')
    expect(e.message).toBe('observed_speed_kmph: Input should be less than or equal to 300')
  })

  it('treats missing services as unavailable, bad requests as not', () => {
    expect(toApiError(503, null).isUnavailable).toBe(true)
    expect(toApiError(501, null).isUnavailable).toBe(true)
    expect(new ApiError({ code: 'NETWORK_ERROR' }).isUnavailable).toBe(true)
    expect(toApiError(422, { detail: [] }).isUnavailable).toBe(false)
  })
})

describe('format', () => {
  it('uses Indian digit grouping and lakh/crore', () => {
    expect(fmtInt(71049)).toBe('71,049')
    expect(fmtInt(2500000)).toBe('25,00,000')
    expect(fmtINR(2500000)).toBe('₹25 L')
    expect(fmtINR(34000000)).toBe('₹3.4 Cr')
    expect(fmtINR(85000)).toBe('₹85,000')
    expect(fmtInt(null)).toBe('—')
  })
  it('formats distances and keys', () => {
    expect(fmtDistance(420.4)).toBe('420 m')
    expect(fmtDistance(1420.5)).toBe('1.4 km')
    expect(humanize('school_zone_flag')).toBe('School zone flag')
  })
})

describe('risk tiers', () => {
  it('maps every tier and falls back safely', () => {
    for (const t of TIERS) expect(tierMeta(t).label).toBeTruthy()
    expect(tierMeta('CRITICAL').label).toBe('Critical')
    expect(tierMeta('nonsense').label).toBe('Unrated')
  })
})

describe('simulated route', () => {
  const geometry = { type: 'LineString', coordinates: [[79.1, 12.1], [79.1, 12.105], [79.105, 12.11]] }

  it('is deterministic', () => {
    const a = buildSimulatedRoute(geometry, { cruiseKmph: 40 })
    const b = buildSimulatedRoute(geometry, { cruiseKmph: 40 })
    expect(a).toEqual(b)
    expect(a.length).toBeGreaterThan(20)
  })

  it('walks the line in 25 m steps from the start to the end', () => {
    const pts = buildSimulatedRoute(geometry)
    const total = haversineM([79.1, 12.1], [79.1, 12.105]) + haversineM([79.1, 12.105], [79.105, 12.11])
    expect(pts[0]).toMatchObject({ lat: 12.1, lon: 79.1, chainage_m: 0 })
    expect(pts[1].chainage_m).toBe(25)
    expect(pts.at(-1).chainage_m).toBeLessThanOrEqual(total)
    for (const p of pts) expect(p.observed_speed_kmph).toBeGreaterThanOrEqual(5)
  })

  it('handles missing or degenerate geometry', () => {
    expect(buildSimulatedRoute(null)).toEqual([])
    expect(buildSimulatedRoute({ type: 'LineString', coordinates: [[79, 12]] })).toEqual([])
    expect(lineCoords({ type: 'MultiLineString', coordinates: [[[1, 2], [3, 4]], [[5, 6]]] })).toEqual([[1, 2], [3, 4], [5, 6]])
  })
})
