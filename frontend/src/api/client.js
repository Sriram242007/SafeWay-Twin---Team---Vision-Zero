/**
 * Blackspot Zero API client.
 *
 * Every call goes through `request`, which turns any failure into an ApiError with a
 * stable `code`, so pages can show one consistent error state. The backend's error
 * envelope is `{ "error": { "code", "message", "details" } }` (docs/api_contract.md §1);
 * FastAPI's default 422 body `{ "detail": [...] }` is also understood.
 *
 * Endpoint shapes the UI relies on are listed in frontend/API.md.
 */

import { session } from '../auth/session.js'

const BASE_URL = (import.meta.env?.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')
const DEFAULT_TIMEOUT_MS = 20000

export class ApiError extends Error {
  constructor({ status = 0, code = 'UNKNOWN_ERROR', message = 'Something went wrong.', details = {} } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }

  /** True when the service or feature is not there, as opposed to a bad request. */
  get isUnavailable() {
    // "No road near you" or "no such segment" is an answer, not a missing feature.
    if (this.code.endsWith('_NOT_FOUND')) return false
    return this.code === 'NETWORK_ERROR' || this.code === 'TIMEOUT' || [404, 501, 502, 503, 504].includes(this.status)
  }
}

export function buildUrl(path, query) {
  const url = `${BASE_URL}${path}`
  if (!query) return url
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    params.append(key, String(value))
  }
  const qs = params.toString()
  return qs ? `${url}?${qs}` : url
}

/** Convert a non-2xx response body into an ApiError. Exported for tests. */
export function toApiError(status, body) {
  if (body && typeof body === 'object') {
    if (body.error && typeof body.error === 'object') {
      return new ApiError({
        status,
        code: body.error.code || `HTTP_${status}`,
        message: body.error.message || `Request failed with status ${status}.`,
        details: body.error.details || {},
      })
    }
    if (Array.isArray(body.detail)) {
      const first = body.detail[0] || {}
      const where = Array.isArray(first.loc) ? first.loc.filter((p) => p !== 'body' && p !== 'query').join('.') : ''
      return new ApiError({
        status,
        code: 'VALIDATION_ERROR',
        message: where ? `${where}: ${first.msg}` : first.msg || 'The request was not valid.',
        details: { errors: body.detail },
      })
    }
    if (typeof body.detail === 'string') {
      return new ApiError({ status, code: `HTTP_${status}`, message: body.detail })
    }
  }
  const fallback = {
    404: 'This endpoint is not available on the API yet.',
    501: 'This feature is not implemented on the API yet.',
    503: 'This service is temporarily unavailable.',
  }
  return new ApiError({ status, code: `HTTP_${status}`, message: fallback[status] || `Request failed with status ${status}.` })
}

async function request(path, { method = 'GET', query, json, form, signal, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  const controller = new AbortController()
  const onAbort = () => controller.abort(signal.reason)
  if (signal) {
    if (signal.aborted) controller.abort(signal.reason)
    else signal.addEventListener('abort', onAbort, { once: true })
  }
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)

  const headers = { Accept: 'application/json' }
  const token = session.token()
  if (token) headers.Authorization = `Bearer ${token}`

  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (form) {
    body = form
  }

  let res
  try {
    res = await fetch(buildUrl(path, query), { method, headers, body, signal: controller.signal })
  } catch (err) {
    if (timedOut) throw new ApiError({ code: 'TIMEOUT', message: 'The server took too long to answer.' })
    if (err?.name === 'AbortError') throw err
    throw new ApiError({ code: 'NETWORK_ERROR', message: "Can't reach the server. Check your connection and that the backend is running." })
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }

  if (res.status === 204) return null
  const text = await res.text()
  let data = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }
  if (!res.ok) {
    // A gateway error with no API body means the dev server or proxy could not reach the backend.
    const error =
      [502, 504].includes(res.status) && !data?.error
        ? new ApiError({ status: res.status, code: 'NETWORK_ERROR', message: "Can't reach the server. Check your connection and that the backend is running." })
        : toApiError(res.status, data)
    if (error.code === 'INVALID_TOKEN' || error.code === 'AUTH_REQUIRED') session.clear()
    throw error
  }
  if (data === null && text) {
    throw new ApiError({ status: res.status, code: 'BAD_RESPONSE', message: 'The API answered with something that is not JSON.' })
  }
  return data
}

/** Multipart body for a photo plus its optional fields; empty fields are left out. */
export function imageForm(file, fields = {}) {
  const form = new FormData()
  form.append('file', file)
  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== null && value !== '') form.append(key, String(value))
  }
  return form
}

export const api = {
  health: (opts) => request('/api/health', opts),

  login: (body, opts) => request('/api/auth/login', { method: 'POST', json: body, ...opts }),
  me: (opts) => request('/api/auth/me', opts),

  /** Public, minimal road data for the driver screen. */
  driverRoads: (params, opts) => request('/api/driver/roads', { query: params, ...opts }),
  driverRoad: (id, opts) => request(`/api/driver/roads/${encodeURIComponent(id)}`, opts),

  /** Network-wide counts: tiers, surfaces, interventions, districts. */
  roadsSummary: (opts) => request('/api/roads/summary', opts),

  /** Paged segments. params: bbox, district_id, road_category, risk_tier, school_zone_only, include_geometry, limit, offset */
  roads: (params, opts) => request('/api/roads', { query: params, ...opts }),
  road: (id, opts) => request(`/api/roads/${encodeURIComponent(id)}`, opts),
  roadRisk: (id, opts) => request(`/api/roads/${encodeURIComponent(id)}/risk`, opts),

  /** Body: TelemetryPoint (src/speed/schemas.py). Returns SegmentEvaluationResult. */
  observeSpeed: (telemetry, opts) => request('/api/speed/observe', { method: 'POST', json: telemetry, ...opts }),
  reportHazard: (report, opts) => request('/api/hazards', { method: 'POST', json: report, ...opts }),

  /** Reports from drivers, newest first. params: er_id, limit */
  hazardReports: (params, opts) => request('/api/hazards', { query: params, ...opts }),

  /**
   * Risk Intelligence Engine: separate road, speed, hazard, visibility and weather scores.
   * params: observed_speed_kmph, direction, chainage_m, weather_class, weather_source,
   * lighting_class, lighting_source, budget_inr. Weather and lighting count only with a source.
   */
  roadAssessment: (id, params, opts) => request(`/api/roads/${encodeURIComponent(id)}/assessment`, { query: params, ...opts }),

  /** The same assessment plus one photo. Road, speed, hazard, visibility and weather stay separate. */
  assessRoadImage: (id, file, fields, opts) =>
    request(`/api/roads/${encodeURIComponent(id)}/assessment/image`, { method: 'POST', form: imageForm(file, fields), timeoutMs: 60000, ...opts }),

  /** Every vision model on one photo, each with its own status. `who` is 'driver' (no sign-in) or 'vision' (officials). */
  photoCheck: (who, file, meta, opts) =>
    request(`/api/${who}/photo-check`, { method: 'POST', form: imageForm(file, meta), timeoutMs: 60000, ...opts }),

  /** Potholes, weather and haze in one photo. Nothing is stored. */
  analyzeImage: (file, meta, opts) =>
    request('/api/vision/analyze', { method: 'POST', form: imageForm(file, meta), timeoutMs: 60000, ...opts }),
  /** People, vehicles, animals and potholes in one night photo. */
  analyzeNightHazards: (file, meta, opts) =>
    request('/api/vision/night-hazards', { method: 'POST', form: imageForm(file, { ...meta, include_pothole: true }), timeoutMs: 60000, ...opts }),

  /** Officials: what has been observed. speedAnalytics params: source (gps | simulated), limit */
  speedAnalytics: (params, opts) => request('/api/analytics/speed', { query: params, ...opts }),
  visibilityAnalytics: (params, opts) => request('/api/analytics/visibility', { query: params, ...opts }),

  /** Officials: planned work, its before/after evidence and the on-site verdict. */
  improvements: (params, opts) => request('/api/improvements', { query: params, ...opts }),
  createImprovement: (body, opts) => request('/api/improvements', { method: 'POST', json: body, ...opts }),
  setImprovementStatus: (id, status, opts) => request(`/api/improvements/${id}/status`, { method: 'PATCH', json: { status }, ...opts }),
  addImprovementPhoto: (id, stage, file, opts) =>
    request(`/api/improvements/${id}/photos`, { method: 'POST', form: imageForm(file, { stage }), timeoutMs: 60000, ...opts }),
  verifyImprovement: (id, body, opts) => request(`/api/improvements/${id}/verify`, { method: 'POST', json: body, ...opts }),
  deleteImprovement: (id, opts) => request(`/api/improvements/${id}`, { method: 'DELETE', ...opts }),

  interventions: (params, opts) => request('/api/interventions', { query: params, ...opts }),
  optimizeInterventions: (body, opts) => request('/api/interventions/optimize', { method: 'POST', json: body, ...opts }),
}
