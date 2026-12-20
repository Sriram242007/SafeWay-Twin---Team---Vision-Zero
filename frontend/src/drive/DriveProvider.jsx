import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client.js'
import { useVoice } from '../hooks/useVoice.js'
import { alertsFor, travelDirection } from '../lib/alerts.js'
import { buildSimulatedRoute, haversineM } from '../lib/geo.js'
import { DriveContext } from './useDrive.js'

const SIM_TICK_MS = 1000
export const GPS_MIN_INTERVAL_MS = 3000

/**
 * The drive itself: GPS or a simulated route, speed checks, alerts and voice. It sits above the
 * driver pages, so warnings keep coming while the driver reports a hazard or changes a setting.
 */
export default function DriveProvider({ children }) {
  const voice = useVoice()
  const [mode, setMode] = useState('gps')
  const [weather, setWeather] = useState('day_clear')
  const [share, setShare] = useState(false)

  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [position, setPosition] = useState(null) // { lat, lon }
  const [speed, setSpeed] = useState(null)
  const [trail, setTrail] = useState([])

  // Simulated route
  const [simRoad, setSimRoad] = useState(null)
  const [route, setRoute] = useState([])
  const [routeState, setRouteState] = useState({ loading: false, error: null })
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [rate, setRate] = useState(1)

  // Live GPS
  const [gps, setGps] = useState({ status: 'idle', error: null, accuracy: null })
  const [matchedRoad, setMatchedRoad] = useState(null)
  const watchId = useRef(null)
  const gpsState = useRef({ sentAt: 0, fix: null, along: null, direction: 'forward' })
  const inFlight = useRef(false)
  const session = useRef(0)

  // The GPS callback outlives a render, so it reads the latest settings from here.
  const live = useRef({})
  useEffect(() => {
    live.current = { weather, share, announce: voice.announce }
  })

  const evaluate = useCallback(async (telemetry) => {
    const mine = session.current
    inFlight.current = true
    try {
      const res = await api.observeSpeed({ ...telemetry, weather_condition: live.current.weather })
      if (mine !== session.current) return null
      setResult(res)
      setError(null)
      live.current.announce(alertsFor(res))
      return res
    } catch (err) {
      if (mine === session.current) setError(err)
      return null
    } finally {
      inFlight.current = false
    }
  }, [])

  const resetVoice = voice.reset
  const reset = useCallback(() => {
    session.current += 1
    gpsState.current = { sentAt: 0, fix: null, along: null, direction: 'forward' }
    resetVoice()
    setPlaying(false)
    setIndex(0)
    setResult(null)
    setError(null)
    setTrail([])
    setSpeed(null)
    setPosition(null)
    setMatchedRoad(null)
  }, [resetVoice])

  const stopGps = useCallback(() => {
    if (watchId.current != null) navigator.geolocation.clearWatch(watchId.current)
    watchId.current = null
    setGps({ status: 'idle', error: null, accuracy: null })
  }, [])

  const loadRoute = useCallback(
    async (id) => {
      stopGps()
      reset()
      setMode('sim')
      setRouteState({ loading: true, error: null })
      try {
        const road = await api.driverRoad(id)
        const points = buildSimulatedRoute(road.geometry, { cruiseKmph: road.design_speed_kmph || 50 })
        if (!points.length) throw Object.assign(new Error('This road has no shape to drive along.'), { code: 'NO_GEOMETRY' })
        setSimRoad(road)
        setRoute(points)
        setPosition({ lat: points[0].lat, lon: points[0].lon })
        setRouteState({ loading: false, error: null })
      } catch (err) {
        setSimRoad(null)
        setRoute([])
        setRouteState({ loading: false, error: err })
      }
    },
    [reset, stopGps],
  )

  // One waypoint per tick, waiting for each answer before moving on, so every run is the same.
  useEffect(() => {
    if (mode !== 'sim' || !playing || !simRoad) return undefined
    if (index >= route.length) {
      setPlaying(false)
      return undefined
    }
    const t = setTimeout(
      async () => {
        const p = route[index]
        setPosition({ lat: p.lat, lon: p.lon })
        setSpeed(p.observed_speed_kmph)
        setTrail((tr) => [...tr, [p.lat, p.lon]])
        const res = await evaluate({
          lat: p.lat,
          lon: p.lon,
          observed_speed_kmph: p.observed_speed_kmph,
          er_id: simRoad.er_id,
          chainage_m: p.chainage_m,
          direction: 'forward',
          timestamp_utc: new Date().toISOString(),
          source: 'simulated',
        })
        if (res === null) setPlaying(false)
        else setIndex((i) => i + 1)
      },
      index === 0 ? 150 : SIM_TICK_MS / rate,
    )
    return () => clearTimeout(t)
  }, [mode, playing, index, route, simRoad, evaluate, rate])

  const toggleSim = () => {
    if (index >= route.length && !playing) {
      reset()
      setPosition({ lat: route[0].lat, lon: route[0].lon })
    }
    setPlaying((p) => !p)
  }
  const restartSim = () => {
    reset()
    setPosition({ lat: route[0].lat, lon: route[0].lon })
  }

  const onFix = async (pos) => {
    const { latitude: lat, longitude: lon, speed: mps, accuracy } = pos.coords
    const state = gpsState.current
    let kmph = typeof mps === 'number' && mps >= 0 ? mps * 3.6 : null
    if (kmph === null && state.fix) {
      const dt = (pos.timestamp - state.fix.t) / 1000
      kmph = dt > 0 ? (haversineM([state.fix.lon, state.fix.lat], [lon, lat]) / dt) * 3.6 : 0
    }
    state.fix = { lat, lon, t: pos.timestamp }
    setGps({ status: 'live', error: null, accuracy })
    setPosition({ lat, lon })
    setSpeed(kmph ?? 0)
    setTrail((tr) => [...tr.slice(-200), [lat, lon]])
    const now = Date.now()
    if (inFlight.current || now - state.sentAt < GPS_MIN_INTERVAL_MS) return
    state.sentAt = now
    const res = await evaluate({
      lat,
      lon,
      observed_speed_kmph: Math.min(300, Math.max(0, kmph ?? 0)),
      direction: state.direction,
      timestamp_utc: new Date(pos.timestamp).toISOString(),
      source: live.current.share ? 'gps' : undefined,
    })
    if (res) {
      state.direction = travelDirection(state.along, res, state.direction)
      state.along = { er_id: res.matched_er_id, chainage_m: res.chainage_m }
    }
  }

  const startGps = () => {
    reset()
    setMode('gps')
    const problem = !('geolocation' in navigator)
      ? 'This browser has no location access.'
      : !window.isSecureContext
        ? 'Location needs a secure (HTTPS) address.'
        : null
    if (problem) {
      setGps({ status: 'error', error: problem, accuracy: null })
      return
    }
    setGps({ status: 'waiting', error: null, accuracy: null })
    watchId.current = navigator.geolocation.watchPosition(
      onFix,
      (err) => {
        const timedOut = err.code === 3
        if (!timedOut) {
          navigator.geolocation.clearWatch(watchId.current)
          watchId.current = null
        }
        setGps({
          status: timedOut ? 'waiting' : 'error',
          error: err.code === 1 ? 'Location permission was denied. Allow it in your browser to drive with GPS.' : timedOut ? null : 'Your location is unavailable right now.',
          accuracy: null,
        })
      },
      { enableHighAccuracy: true, maximumAge: 1000, timeout: 15000 },
    )
  }
  useEffect(() => () => watchId.current != null && navigator.geolocation.clearWatch(watchId.current), [])

  const switchMode = (m) => {
    if (m === mode) return
    stopGps()
    reset()
    setMode(m)
    if (m === 'sim' && route.length) setPosition({ lat: route[0].lat, lon: route[0].lon })
  }

  // With GPS the road is only known once a reading matches, so its shape is fetched then.
  const matchedId = mode === 'gps' ? result?.matched_er_id : null
  useEffect(() => {
    if (!matchedId) return undefined
    const c = new AbortController()
    api.driverRoad(matchedId, { signal: c.signal }).then(setMatchedRoad).catch(() => {})
    return () => c.abort()
  }, [matchedId])

  const road = mode === 'sim' ? simRoad : matchedRoad
  const alerts = useMemo(() => alertsFor(result), [result])

  const value = {
    voice, mode, switchMode, weather, setWeather, share, setShare,
    result, error, alerts, position, speed, trail, road,
    erId: result?.matched_er_id ?? road?.er_id ?? null,
    running: mode === 'sim' ? playing : gps.status === 'live',
    sim: { route, index, playing, rate, setRate, toggle: toggleSim, restart: restartSim, load: loadRoute, ...routeState },
    gps: { ...gps, start: startGps, stop: stopGps },
  }
  return <DriveContext.Provider value={value}>{children}</DriveContext.Provider>
}
