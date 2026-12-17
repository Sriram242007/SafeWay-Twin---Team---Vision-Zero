/** Geometry helpers. API coordinates are EPSG:4326 and GeoJSON order is [lon, lat]. */

const R = 6371008.8

export function haversineM([lon1, lat1], [lon2, lat2]) {
  const toRad = Math.PI / 180
  const dLat = (lat2 - lat1) * toRad
  const dLon = (lon2 - lon1) * toRad
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)))
}

/** Pull [lon, lat] pairs out of a GeoJSON LineString / MultiLineString, or a coordinates array. */
export function lineCoords(geometry) {
  if (!geometry) return []
  if (Array.isArray(geometry)) return geometry
  if (geometry.type === 'LineString') return geometry.coordinates || []
  if (geometry.type === 'MultiLineString') return (geometry.coordinates || []).flat()
  if (geometry.type === 'Feature') return lineCoords(geometry.geometry)
  return []
}

/** Leaflet wants [lat, lon]. */
export const toLatLngs = (coords) => coords.map(([lon, lat]) => [lat, lon])

export function cumulativeDistances(coords) {
  const out = [0]
  for (let i = 1; i < coords.length; i++) out.push(out[i - 1] + haversineM(coords[i - 1], coords[i]))
  return out
}

/** Point at distance `d` metres along the line. */
export function pointAt(coords, cum, d) {
  if (coords.length === 0) return null
  if (d <= 0) return coords[0]
  const total = cum[cum.length - 1]
  if (d >= total) return coords[coords.length - 1]
  let i = 1
  while (i < cum.length && cum[i] < d) i++
  const seg = cum[i] - cum[i - 1] || 1
  const t = (d - cum[i - 1]) / seg
  const [x1, y1] = coords[i - 1]
  const [x2, y2] = coords[i]
  return [x1 + (x2 - x1) * t, y1 + (y2 - y1) * t]
}

/**
 * Deterministic simulated drive along one road segment.
 * The same geometry and options always give the same waypoints and speeds, so a demo
 * or a test run can be replayed exactly. Speeds follow a fixed, smooth profile around
 * `cruiseKmph`; nothing is random.
 */
export function buildSimulatedRoute(geometry, { stepM = 25, cruiseKmph = 55, swingKmph = 12 } = {}) {
  const coords = lineCoords(geometry)
  if (coords.length < 2) return []
  const cum = cumulativeDistances(coords)
  const total = cum[cum.length - 1]
  if (total <= 0) return []
  const steps = Math.max(2, Math.floor(total / stepM) + 1)
  const points = []
  for (let i = 0; i < steps; i++) {
    const chainage = Math.min(total, i * stepM)
    const [lon, lat] = pointAt(coords, cum, chainage)
    // Accelerate in for the first 4 waypoints, then a slow, fixed swing around cruise speed.
    const rampIn = Math.min(1, (i + 1) / 4)
    const speed = rampIn * (cruiseKmph + swingKmph * Math.sin(i / 5))
    points.push({
      index: i,
      lat: round(lat, 6),
      lon: round(lon, 6),
      chainage_m: round(chainage, 1),
      observed_speed_kmph: round(Math.max(5, speed), 1),
    })
  }
  return points
}

export function boundsOf(coordsList) {
  let minLat = Infinity, minLon = Infinity, maxLat = -Infinity, maxLon = -Infinity
  for (const [lon, lat] of coordsList) {
    if (lat < minLat) minLat = lat
    if (lat > maxLat) maxLat = lat
    if (lon < minLon) minLon = lon
    if (lon > maxLon) maxLon = lon
  }
  if (!Number.isFinite(minLat)) return null
  return [[minLat, minLon], [maxLat, maxLon]]
}

const round = (v, d) => Math.round(v * 10 ** d) / 10 ** d

/** Tamil Nadu extent used for the initial map view. */
export const TN_CENTER = [11.0, 78.6]
export const TN_BOUNDS = [[8.0, 76.15], [13.7, 80.45]]
