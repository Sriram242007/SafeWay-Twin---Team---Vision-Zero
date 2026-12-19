import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client.js'
import { useAuth } from '../auth/useAuth.js'
import Gauge from '../components/Gauge.jsx'
import Icon from '../components/Icon.jsx'
import { Panel } from '../components/Layout.jsx'
import { TierGlyph } from '../components/Risk.jsx'
import { SegmentMap } from '../components/RoadMap.jsx'
import { ErrorState } from '../components/States.jsx'
import { fmtDistance, fmtInt, fmtNum } from '../lib/format.js'
import { buildSimulatedRoute, haversineM } from '../lib/geo.js'
import { compatMeta, HAZARD_LABEL, tierMeta, WEATHER_OPTIONS } from '../lib/risk.js'

const SIM_TICK_MS = 1000
const GPS_MIN_INTERVAL_MS = 3000
const VOICE_COOLDOWN_MS = 20000

/* ---------------------------------------------------------------- voice */

function useVoice() {
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window
  const [enabled, setEnabled] = useState(false)
  const last = useRef({ code: null, at: 0 })

  const speak = useCallback(
    (text, { force = false } = {}) => {
      if (!supported || (!enabled && !force) || !text) return
      const synth = window.speechSynthesis
      synth.cancel()
      const u = new SpeechSynthesisUtterance(text)
      const voice = synth.getVoices().find((v) => v.lang === 'en-IN') || synth.getVoices().find((v) => v.lang?.startsWith('en'))
      if (voice) u.voice = voice
      u.lang = voice?.lang || 'en-IN'
      u.rate = 1.02
      synth.speak(u)
    },
    [enabled, supported],
  )

  /** Speak an evaluation's message when the alert changes, or repeats after a cooldown. */
  const announce = useCallback(
    (result) => {
      if (!enabled || !result) return
      const code = result.voice_alert_code
      if (!code || result.compatibility_status === 'SAFE') {
        last.current = { code, at: Date.now() }
        return
      }
      const now = Date.now()
      if (code !== last.current.code || now - last.current.at > VOICE_COOLDOWN_MS) {
        speak(result.recommended_speed_message)
        last.current = { code, at: now }
      }
    },
    [enabled, speak],
  )

  const toggle = () => {
    const next = !enabled
    setEnabled(next)
    if (next) speak('Voice alerts on.', { force: true })
    else if (supported) window.speechSynthesis.cancel()
  }

  return { supported, enabled, toggle, announce }
}

/* ---------------------------------------------------------------- road strip */

function RoadStrip({ speed, running, tier }) {
  const duration = speed > 1 ? Math.max(0.12, 5 / speed) : 0
  const m = tierMeta(tier)
  return (
    <div className="relative h-28 overflow-hidden rounded-[12px] border border-seam bg-night" aria-hidden="true">
      <div
        className="absolute inset-x-0 bottom-0 top-0 mx-auto"
        style={{ width: '100%', clipPath: 'polygon(42% 0, 58% 0, 100% 100%, 0 100%)', background: 'linear-gradient(#14171c, #1e232a)' }}
      />
      <div
        className="absolute bottom-0 top-0 left-1/2 w-[6px] -translate-x-1/2"
        style={{
          background: 'repeating-linear-gradient(180deg, #eef0ea 0 26px, transparent 26px 64px)',
          animation: running && duration ? `lane-scroll ${duration}s linear infinite` : 'none',
          maskImage: 'linear-gradient(transparent, #000 60%)',
          transform: 'translateX(-50%) perspective(160px) rotateX(38deg)',
          transformOrigin: 'bottom',
        }}
      />
      <div className="absolute inset-x-0 bottom-0 h-1" style={{ background: tier ? m.color : 'transparent', boxShadow: tier ? `0 0 24px 4px ${m.color}` : 'none' }} />
    </div>
  )
}

/* ---------------------------------------------------------------- cockpit */

function StatusBanner({ result, running }) {
  if (!result) {
    return (
      <div className="rounded-[12px] border border-seam bg-night/60 px-5 py-4">
        <p className="eyebrow">Status</p>
        <p className="display mt-1 text-3xl font-black text-paint-2">{running ? 'Matching road…' : 'Ready to drive'}</p>
      </div>
    )
  }
  const c = compatMeta(result.compatibility_status)
  const m = tierMeta(c.tier)
  const critical = result.compatibility_status === 'UNSAFE_CRITICAL'
  return (
    <div
      className="rounded-[12px] border px-5 py-4 transition-colors"
      role="status"
      aria-live="assertive"
      style={{ borderColor: `${m.color}aa`, background: `${m.color}1f`, '--alert': m.color, animation: critical ? 'alert-pulse 1.2s infinite' : 'none' }}
    >
      <div className="flex items-center gap-2">
        <TierGlyph tier={c.tier} size={12} />
        <p className="eyebrow text-paint">{c.label}</p>
        <code className="ml-auto font-mono text-[10px] text-paint-3">{result.voice_alert_code}</code>
      </div>
      <p className="display mt-1 text-3xl font-black leading-none sm:text-4xl">{c.headline}</p>
      <p className="mt-1.5 text-sm text-paint">{result.recommended_speed_message}</p>
    </div>
  )
}

function Cockpit({ result, speed, running, roadName }) {
  const sc = result?.speed_comparison
  const c = compatMeta(result?.compatibility_status)
  const m = tierMeta(c.tier)
  const advisory = sc?.compared_advisory_speed_kmph
  const adjusted = sc?.weather_adjusted_advisory_speed_kmph
  const next = result?.next_hazard
  const max = Math.max(80, Math.ceil(((Math.max(speed || 0, advisory || 0) + 20) / 20)) * 20)

  return (
    <Panel className="lg:col-span-7" bodyClass="p-4 sm:p-6">
      <StatusBanner result={result} running={running} />
      <div className="mt-4">
        <Gauge
          value={speed}
          max={max}
          marker={advisory}
          band={adjusted && advisory && adjusted < advisory ? [adjusted, advisory] : undefined}
          color={result ? m.color : '#d4ff3a'}
          size={340}
          unit="km/h"
          label="Vehicle speed"
        />
      </div>
      <div className="grid grid-cols-3 gap-px overflow-hidden rounded-[12px] border border-seam bg-seam">
        <div className="bg-deck p-3 sm:p-4">
          <p className="eyebrow text-[10px]">Advisory</p>
          <p className="mt-1 text-2xl font-semibold sm:text-3xl">{adjusted != null ? Math.round(adjusted) : '—'}</p>
          <p className="text-[11px] text-paint-3">{adjusted != null && advisory != null && adjusted < advisory ? `${Math.round(advisory)} before weather/surface` : sc?.is_advisory_officially_certified ? 'Engineer approved' : sc ? 'Estimate, uncertified' : 'km/h'}</p>
        </div>
        <div className="bg-deck p-3 sm:p-4">
          <p className="eyebrow text-[10px]">Next hazard</p>
          <p className="mt-1 text-2xl font-semibold sm:text-3xl">{next ? fmtDistance(next.distance_m) : '—'}</p>
          <p className="truncate text-[11px] text-paint-3">{next ? HAZARD_LABEL[next.hazard_type] || next.hazard_type : result ? 'None in 350 m' : 'Lookahead 350 m'}</p>
        </div>
        <div className="bg-deck p-3 sm:p-4">
          <p className="eyebrow text-[10px]">Over advisory</p>
          <p className="mt-1 text-2xl font-semibold sm:text-3xl">{sc ? `${sc.weather_adjusted_excess_kmph > 0 ? '+' : ''}${Math.round(sc.weather_adjusted_excess_kmph)}` : '—'}</p>
          <p className="text-[11px] text-paint-3">km/h</p>
        </div>
      </div>
      <div className="mt-4">
        <RoadStrip speed={speed || 0} running={running} tier={result ? c.tier : null} />
      </div>
      <div className="mt-4 flex items-center gap-3">
        <span className="sign-plate max-w-full truncate">
          <Icon name="route" size={15} />
          <span className="truncate">{result?.road_name || roadName || 'No road matched yet'}</span>
        </span>
        {result ? (
          <span className="num truncate font-mono text-[11px] text-paint-3">
            ER {result.matched_er_id} · {fmtNum(result.chainage_m, 0)} m along
            {result.snap_distance_m > 0 ? ` · ${fmtNum(result.snap_distance_m, 0)} m off-line` : ''}
          </span>
        ) : null}
      </div>
    </Panel>
  )
}

function Hazards({ result }) {
  const list = result?.upcoming_hazards || []
  return (
    <Panel eyebrow="Lookahead" title="Approaching hazards" bodyClass="p-4 pt-3" delay={120}>
      {!result ? (
        <p className="px-1 py-4 text-sm text-paint-2">Hazards ahead appear here once a road is matched.</p>
      ) : !list.length ? (
        <p className="flex items-center gap-2 px-1 py-4 text-sm text-paint-2">
          <Icon name="check" size={16} className="text-hivis" /> Nothing flagged in the next 350 m.
        </p>
      ) : (
        <ol className="space-y-2">
          {list.slice(0, 5).map((h) => {
            const near = Math.max(0, Math.min(1, 1 - h.distance_m / 350))
            return (
              <li key={h.hazard_id} className={`rounded-[10px] border p-3 ${h.is_high_risk_approach ? 'border-risk-critical/70 bg-risk-critical/10' : 'border-seam bg-night/40'}`}>
                <div className="flex items-center gap-3">
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-seam-2">
                    <Icon name={h.hazard_type === 'SCHOOL_ZONE' ? 'school' : h.hazard_type === 'LEGAL_SPEED_ZONE' ? 'flag' : 'curve'} size={18} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">
                      {HAZARD_LABEL[h.hazard_type] || h.hazard_type}
                      {h.is_high_risk_approach ? <span className="ml-2 font-mono text-[10px] uppercase tracking-widest text-risk-critical">high-risk approach</span> : null}
                    </p>
                    <p className="num font-mono text-[11px] text-paint-3">
                      {h.target_advisory_speed_kmph ? `Target ${Math.round(h.target_advisory_speed_kmph)} km/h` : 'Slow and watch'}
                      {h.curve_radius_m ? ` · R ${Math.round(h.curve_radius_m)} m` : ''}
                      {h.time_to_hazard_s != null ? ` · ${fmtNum(h.time_to_hazard_s, 0)} s` : ''}
                    </p>
                  </div>
                  <span className="num text-right font-mono text-xl font-semibold">{fmtDistance(h.distance_m)}</span>
                </div>
                <div className="mt-2 h-1 rounded-full bg-deck-2">
                  <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${near * 100}%`, background: h.is_high_risk_approach ? '#d8287a' : '#d4ff3a' }} />
                </div>
              </li>
            )
          })}
        </ol>
      )}
    </Panel>
  )
}

function SpeedNotes({ result }) {
  const sc = result?.speed_comparison
  if (!sc) return null
  return (
    <Panel eyebrow="Provenance" title="Where the numbers come from" delay={160}>
      <ul className="space-y-3 text-sm text-paint-2">
        <li><b className="text-paint">Legal limit:</b> {sc.legal_limit_note}</li>
        <li><b className="text-paint">Advisory:</b> {sc.advisory_provenance_note}</li>
        {result.mismatch?.reasons?.length ? (
          <li><b className="text-paint">Assessment:</b> {result.mismatch.reasons.join(' ')}</li>
        ) : null}
      </ul>
    </Panel>
  )
}

/* ---------------------------------------------------------------- hazard report */

const REPORT_TYPES = [
  ['pothole', 'Pothole'],
  ['animal', 'Animals on road'],
  ['pedestrian_crossing', 'Pedestrians crossing'],
  ['faded_marking', 'Faded road marking'],
  ['missing_sign', 'Missing or hidden sign'],
  ['poor_lighting', 'Poor lighting'],
  ['near_miss', 'Near miss / harsh braking'],
  ['other', 'Other'],
]

function ReportHazard({ position, erId }) {
  const [open, setOpen] = useState(false)
  const [type, setType] = useState('pothole')
  const [note, setNote] = useState('')
  const [state, setState] = useState({ sending: false, error: null, done: null })

  const submit = async (e) => {
    e.preventDefault()
    if (!position) return
    setState({ sending: true, error: null, done: null })
    try {
      const res = await api.reportHazard({
        hazard_type: type,
        lat: position.lat,
        lon: position.lon,
        er_id: erId ?? undefined,
        description: note.trim() || undefined,
        source: 'driver_app',
        reported_at: new Date().toISOString(),
      })
      setState({ sending: false, error: null, done: res })
      setNote('')
    } catch (error) {
      setState({ sending: false, error, done: null })
    }
  }

  return (
    <Panel eyebrow="Community evidence" title="Report a hazard" delay={200}>
      {!open ? (
        <button type="button" className="btn-ghost w-full" onClick={() => setOpen(true)} disabled={!position}>
          <Icon name="flag" size={16} /> {position ? 'Report at current position' : 'Start driving to report'}
        </button>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <label className="block">
            <span className="eyebrow mb-1 block">What did you see?</span>
            <select className="field" value={type} onChange={(e) => setType(e.target.value)}>
              {REPORT_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="eyebrow mb-1 block">Note (optional)</span>
            <input className="field" maxLength={280} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. deep pothole on the left lane" />
          </label>
          <p className="num font-mono text-[11px] text-paint-3">
            {position ? `${position.lat.toFixed(5)}, ${position.lon.toFixed(5)}` : '—'}
            {erId ? ` · ER ${erId}` : ''}
          </p>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary flex-1" disabled={state.sending || !position}>
              {state.sending ? 'Sending…' : 'Send report'}
            </button>
            <button type="button" className="btn-quiet" onClick={() => setOpen(false)}>Cancel</button>
          </div>
          {state.done ? (
            <p className="flex items-center gap-2 text-sm text-hivis" role="status">
              <Icon name="check" size={16} /> Report received{state.done?.report_id || state.done?.hazard_id || state.done?.id ? ` (#${state.done.report_id || state.done.hazard_id || state.done.id})` : ''}.
            </p>
          ) : null}
          {state.error ? <ErrorState error={state.error} compact /> : null}
        </form>
      )}
    </Panel>
  )
}

/* ---------------------------------------------------------------- page */

function NightHazardCheck({ position, erId }) {
  const inputRef = useRef(null)
  const [state, setState] = useState({ loading: false, error: null, result: null })
  const onFile = async (file) => {
    if (!file) return
    setState({ loading: true, error: null, result: null })
    try {
      const result = await api.driverNightHazards(file, {
        lat: position?.lat,
        lon: position?.lon,
        er_id: erId,
      })
      setState({ loading: false, error: null, result })
    } catch (error) {
      setState({ loading: false, error, result: null })
    }
  }
  const res = state.result
  return (
    <Panel eyebrow="Nighttime camera check" title="Detect hazards ahead" delay={180}>
      <p className="text-xs text-paint-2">
        Upload a nighttime dashcam frame to screen low-light conditions and detect road users (pretrained COCO baseline; not trained on ACDC).
      </p>
      <div className="mt-3 flex items-center gap-2">
        <button type="button" className="btn-ghost text-xs" disabled={state.loading} onClick={() => inputRef.current?.click()}>
          <Icon name="inspect" size={15} /> {state.loading ? 'Checking…' : 'Check night frame'}
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          onChange={(e) => {
            onFile(e.target.files?.[0])
            e.target.value = ''
          }}
        />
      </div>
      {state.error ? <div className="mt-3"><ErrorState error={state.error} compact /></div> : null}
      {res ? (
        <div className="mt-3 space-y-2 rounded-[10px] border border-seam bg-night/50 p-3 text-xs">
          <p className="font-semibold text-paint">{res.driver_alert_summary}</p>
          <p className="num font-mono text-paint-3">
            Visibility: {res.image_condition?.visibility_tier} (LVI {fmtNum(res.image_condition?.low_visibility_score, 2)}, lum {fmtNum(res.image_condition?.mean_luminance, 0)}) · {fmtNum(res.processing_time_ms?.total_ms, 0)} ms
          </p>
          {res.detected_classes?.length ? (
            <p className="text-paint-2">
              Classes: {Object.entries(res.class_counts || {}).map(([k, v]) => `${k} (${v})`).join(', ')}
            </p>
          ) : null}
        </div>
      ) : null}
    </Panel>
  )
}

export default function Driver() {
  const [params, setParams] = useSearchParams()
  const [mode, setMode] = useState('sim')
  const [weather, setWeather] = useState('day_clear')
  const voice = useVoice()

  const [result, setResult] = useState(null)
  const [evalError, setEvalError] = useState(null)
  const [position, setPosition] = useState(null) // { lat, lon }
  const [speed, setSpeed] = useState(null)
  const [trail, setTrail] = useState([])

  // Simulation state
  const [erInput, setErInput] = useState(params.get('er_id') || '')
  const [simRoad, setSimRoad] = useState(null)
  const { status } = useAuth()
  const [route, setRoute] = useState([])
  const [routeError, setRouteError] = useState(null)
  const [routeLoading, setRouteLoading] = useState(false)
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [rate, setRate] = useState(1)
  const [critical, setCritical] = useState([])

  // GPS state
  const [gps, setGps] = useState({ status: 'idle', error: null, accuracy: null })
  const watchId = useRef(null)
  const lastGps = useRef({ at: 0, fix: null })
  const inFlight = useRef(false)
  const [matchedRoad, setMatchedRoad] = useState(null)

  const weatherRef = useRef(weather)
  const announceRef = useRef(voice.announce)
  useEffect(() => {
    weatherRef.current = weather
    announceRef.current = voice.announce
  })

  const evaluate = useCallback(async (telemetry) => {
    inFlight.current = true
    try {
      const res = await api.observeSpeed({ ...telemetry, weather_condition: weatherRef.current })
      setResult(res)
      setEvalError(null)
      announceRef.current(res)
      return res
    } catch (error) {
      setEvalError(error)
      return null
    } finally {
      inFlight.current = false
    }
  }, [])

  // Quick picks for the simulator
  useEffect(() => {
    const c = new AbortController()
    api.driverRoads({ limit: 4 }, { signal: c.signal }).then((d) => setCritical(d?.items || [])).catch(() => {})
    return () => c.abort()
  }, [])

  const resetDrive = () => {
    setPlaying(false)
    setIndex(0)
    setResult(null)
    setEvalError(null)
    setTrail([])
    setSpeed(null)
    setPosition(null)
    setMatchedRoad(null)
  }

  const loadRoute = useCallback(async (id) => {
    const erId = String(id || '').trim()
    if (!/^\d+$/.test(erId)) {
      setRouteError({ message: 'Enter a numeric road ID (ER_ID).', code: 'INVALID_ID' })
      return
    }
    setRouteLoading(true)
    setRouteError(null)
    setPlaying(false)
    try {
      const road = await api.driverRoad(erId)
      const pts = buildSimulatedRoute(road.geometry, { cruiseKmph: road.design_speed_kmph || 50 })
      if (!pts.length) throw Object.assign(new Error('This segment has no usable line geometry to drive along.'), { code: 'NO_GEOMETRY' })
      setSimRoad(road)
      setRoute(pts)
      setIndex(0)
      setResult(null)
      setEvalError(null)
      setTrail([])
      setSpeed(null)
      setPosition({ lat: pts[0].lat, lon: pts[0].lon })
      setParams({ er_id: erId }, { replace: true })
    } catch (error) {
      setRouteError(error)
      setSimRoad(null)
      setRoute([])
    } finally {
      setRouteLoading(false)
    }
  }, [setParams])

  // Load a route passed in the URL once.
  const initial = useRef(params.get('er_id'))
  useEffect(() => {
    if (initial.current) loadRoute(initial.current)
  }, [loadRoute])

  // Deterministic simulation loop: one waypoint per tick, waits for each answer before moving on.
  useEffect(() => {
    if (mode !== 'sim' || !playing || !route.length || !simRoad) return undefined
    if (index >= route.length) {
      setPlaying(false)
      return undefined
    }
    const t = setTimeout(async () => {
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
      })
      if (res === null) setPlaying(false)
      else setIndex((i) => i + 1)
    }, index === 0 ? 150 : SIM_TICK_MS / rate)
    return () => clearTimeout(t)
  }, [mode, playing, index, route, simRoad, evaluate, rate])

  // GPS
  const stopGps = useCallback(() => {
    if (watchId.current != null) navigator.geolocation.clearWatch(watchId.current)
    watchId.current = null
    setGps((g) => ({ ...g, status: 'idle' }))
  }, [])

  const startGps = () => {
    if (!('geolocation' in navigator)) {
      setGps({ status: 'error', error: 'This browser has no location access.', accuracy: null })
      return
    }
    if (!window.isSecureContext) {
      setGps({ status: 'error', error: 'Location needs HTTPS (or localhost).', accuracy: null })
      return
    }
    resetDrive()
    setGps({ status: 'waiting', error: null, accuracy: null })
    watchId.current = navigator.geolocation.watchPosition(
      (pos) => {
        const { latitude: lat, longitude: lon, speed: mps, accuracy } = pos.coords
        const prev = lastGps.current.fix
        let kmph = typeof mps === 'number' && mps >= 0 ? mps * 3.6 : null
        if (kmph === null && prev) {
          const dt = (pos.timestamp - prev.t) / 1000
          kmph = dt > 0 ? (haversineM([prev.lon, prev.lat], [lon, lat]) / dt) * 3.6 : 0
        }
        lastGps.current.fix = { lat, lon, t: pos.timestamp }
        setGps({ status: 'live', error: null, accuracy })
        setPosition({ lat, lon })
        setSpeed(kmph ?? 0)
        setTrail((tr) => [...tr.slice(-200), [lat, lon]])
        const now = Date.now()
        if (!inFlight.current && now - lastGps.current.at >= GPS_MIN_INTERVAL_MS) {
          lastGps.current.at = now
          evaluate({
            lat,
            lon,
            observed_speed_kmph: Math.min(300, Math.max(0, kmph ?? 0)),
            direction: 'forward',
            timestamp_utc: new Date(pos.timestamp).toISOString(),
          })
        }
      },
      (err) => {
        const msg = err.code === 1 ? 'Location permission was denied.' : err.code === 3 ? 'Waiting for a GPS fix timed out.' : 'Location is unavailable.'
        setGps((g) => ({ ...g, status: err.code === 3 ? 'waiting' : 'error', error: msg }))
      },
      { enableHighAccuracy: true, maximumAge: 1000, timeout: 15000 },
    )
  }

  useEffect(() => () => watchId.current != null && navigator.geolocation.clearWatch(watchId.current), [])

  // In GPS mode, fetch the matched segment's geometry for the map.
  const matchedId = mode === 'gps' ? result?.matched_er_id : null
  useEffect(() => {
    if (!matchedId) return undefined
    const c = new AbortController()
    api.driverRoad(matchedId, { signal: c.signal }).then(setMatchedRoad).catch(() => {})
    return () => c.abort()
  }, [matchedId])

  const switchMode = (m) => {
    if (m === mode) return
    stopGps()
    resetDrive()
    setMode(m)
  }

  const running = mode === 'sim' ? playing : gps.status === 'live'
  const mapRoad = mode === 'sim' ? simRoad : matchedRoad
  const vehicle = position ? [position.lat, position.lon] : null
  const progress = route.length ? Math.min(1, index / route.length) : 0
  const done = mode === 'sim' && route.length > 0 && index >= route.length

  const roadName = useMemo(() => mapRoad?.road_name || (mapRoad ? `Segment ${mapRoad.er_id}` : null), [mapRoad])

  return (
    <>
      <header className="reveal mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">KM 04 · Driver safety interface</p>
          <h1 className="display mt-1 text-5xl font-black leading-[0.88] sm:text-6xl">Eyes on the road.</h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={voice.toggle}
            disabled={!voice.supported}
            aria-pressed={voice.enabled}
            className={voice.enabled ? 'btn-primary' : 'btn-ghost'}
            title={voice.supported ? 'Spoken alerts' : 'This browser has no speech synthesis'}
          >
            <Icon name={voice.enabled ? 'volume' : 'mute'} size={18} />
            Voice {voice.enabled ? 'on' : 'off'}
          </button>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-12">
        <Cockpit result={result} speed={speed} running={running} roadName={roadName} />

        <div className="flex flex-col gap-4 lg:col-span-5">
          <Panel bodyClass="p-4 sm:p-5" delay={60}>
            <div className="grid grid-cols-2 gap-1 rounded-[10px] border border-seam bg-night p-1" role="tablist" aria-label="Input source">
              {[
                ['sim', 'route', 'Simulated route'],
                ['gps', 'gps', 'Live GPS'],
              ].map(([m, icon, label]) => (
                <button
                  key={m}
                  role="tab"
                  type="button"
                  aria-selected={mode === m}
                  onClick={() => switchMode(m)}
                  className={`inline-flex items-center justify-center gap-2 rounded-[8px] px-3 py-2 text-sm font-semibold transition ${
                    mode === m ? 'bg-paint text-night' : 'text-paint-2 hover:text-paint'
                  }`}
                >
                  <Icon name={icon} size={16} /> {label}
                </button>
              ))}
            </div>

            <label className="mt-4 block">
              <span className="eyebrow mb-1 block">Conditions</span>
              <select className="field" value={weather} onChange={(e) => setWeather(e.target.value)}>
                {WEATHER_OPTIONS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
              </select>
            </label>

            {mode === 'sim' ? (
              <div className="mt-4 space-y-3">
                <form
                  className="flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault()
                    resetDrive()
                    loadRoute(erInput)
                  }}
                >
                  <label htmlFor="sim-er" className="sr-only">Road ID (ER_ID)</label>
                  <input
                    id="sim-er"
                    className="field font-mono"
                    inputMode="numeric"
                    placeholder="Road ID (ER_ID)"
                    value={erInput}
                    onChange={(e) => setErInput(e.target.value.replace(/\D/g, ''))}
                  />
                  <button type="submit" className="btn-ghost shrink-0" disabled={!erInput || routeLoading}>
                    {routeLoading ? 'Loading…' : 'Load'}
                  </button>
                </form>
                {critical.length ? (
                  <div>
                    <p className="eyebrow mb-1.5 text-[10px]">Or drive a critical road</p>
                    <div className="flex flex-wrap gap-1.5">
                      {critical.map((r) => (
                        <button
                          key={r.er_id}
                          type="button"
                          onClick={() => {
                            setErInput(String(r.er_id))
                            resetDrive()
                            loadRoute(r.er_id)
                          }}
                          className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-seam-2 px-2.5 py-1 text-xs text-paint-2 transition hover:border-paint-3 hover:text-paint"
                        >
                          <TierGlyph tier={r.risk_tier} size={8} />
                          <span className="truncate">{r.road_name || r.er_id}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}
                {routeError ? <ErrorState error={routeError} compact /> : null}

                {route.length ? (
                  <div className="rounded-[10px] border border-seam bg-night/50 p-3">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate font-semibold">{roadName}</span>
                      <span className="num shrink-0 font-mono text-paint-3">
                        {fmtInt(Math.min(index, route.length))}/{fmtInt(route.length)} pts
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 rounded-full bg-deck-2">
                      <div className="h-full rounded-full bg-hivis transition-[width] duration-700" style={{ width: `${progress * 100}%` }} />
                    </div>
                    <div className="mt-3 flex gap-2">
                      <button type="button" className="btn-primary flex-1" onClick={() => { if (done) { resetDrive(); setPosition({ lat: route[0].lat, lon: route[0].lon }) } setPlaying((p) => !p) }}>
                        <Icon name={playing ? 'pause' : 'play'} size={16} />
                        {playing ? 'Pause' : done ? 'Replay' : index ? 'Resume' : 'Start drive'}
                      </button>
                      <div className="inline-flex rounded-[10px] border border-seam-2 p-0.5" role="group" aria-label="Playback speed">
                        {[1, 4].map((r) => (
                          <button
                            key={r}
                            type="button"
                            aria-pressed={rate === r}
                            onClick={() => setRate(r)}
                            className={`rounded-[8px] px-2.5 font-mono text-xs ${rate === r ? 'bg-paint text-night' : 'text-paint-2 hover:text-paint'}`}
                          >
                            {r}×
                          </button>
                        ))}
                      </div>
                      <button type="button" className="btn-ghost" onClick={() => { resetDrive(); setPosition({ lat: route[0].lat, lon: route[0].lon }) }} aria-label="Reset drive">
                        <Icon name="stop" size={16} />
                      </button>
                    </div>
                    <p className="mt-2 text-[11px] text-paint-3">
                      Deterministic: a waypoint every 25 m, with speed on a fixed profile of the road's design speed ±12 km/h. Every run sends the same readings in the same order; 4× only shortens the wait between them.
                    </p>
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                {gps.status === 'idle' || gps.status === 'error' ? (
                  <button type="button" className="btn-primary w-full" onClick={startGps}>
                    <Icon name="gps" size={16} /> Use my location
                  </button>
                ) : (
                  <button type="button" className="btn-ghost w-full" onClick={stopGps}>
                    <Icon name="stop" size={16} /> Stop tracking
                  </button>
                )}
                <p className="flex items-center gap-2 text-sm text-paint-2" role="status">
                  <span className={`h-2 w-2 rounded-full ${gps.status === 'live' ? 'bg-hivis' : gps.status === 'error' ? 'bg-risk-critical' : 'bg-paint-3'}`} style={gps.status === 'waiting' ? { animation: 'blink 1s infinite' } : undefined} />
                  {gps.status === 'live'
                    ? `Live · accuracy ±${fmtNum(gps.accuracy, 0)} m`
                    : gps.status === 'waiting'
                      ? 'Waiting for a GPS fix…'
                      : gps.error || 'Location is off.'}
                </p>
                <p className="text-[11px] text-paint-3">
                  Your position is sent to the SafeWay API every {GPS_MIN_INTERVAL_MS / 1000} s to match the road. Roads more than 150 m away won't match.
                </p>
              </div>
            )}
          </Panel>

          {evalError ? (
            <div className="panel">
              <ErrorState error={evalError} compact title={evalError.code === 'NETWORK_ERROR' ? undefined : 'Speed check failed'} />
            </div>
          ) : null}

          <Hazards result={result} />
        </div>

        <Panel className="lg:col-span-7" eyebrow="Position" title="On the road" delay={100}>
          {mapRoad?.geometry || vehicle ? (
            <SegmentMap geometry={mapRoad?.geometry} tier={mapRoad?.risk_tier} vehicle={vehicle} trail={trail} className="h-72 sm:h-96" />
          ) : (
            <div className="grid h-72 place-items-center rounded-[12px] border border-dashed border-seam-2 text-center text-sm text-paint-2">
              <p className="max-w-xs">Load a road to simulate, or switch to Live GPS.<br />
                {status === 'official' ? <Link to="/map" className="text-hivis hover:underline">Pick a road on the map</Link> : null}
              </p>
            </div>
          )}
        </Panel>
        <div className="flex flex-col gap-4 lg:col-span-5">
          <SpeedNotes result={result} />
          <ReportHazard position={position} erId={result?.matched_er_id ?? simRoad?.er_id} />
          <NightHazardCheck position={position} erId={result?.matched_er_id ?? simRoad?.er_id} />
        </div>
      </div>
    </>
  )
}
