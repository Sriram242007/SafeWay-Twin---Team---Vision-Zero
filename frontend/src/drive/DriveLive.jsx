import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { api } from '../api/client.js'
import Gauge from '../components/Gauge.jsx'
import Icon from '../components/Icon.jsx'
import { Panel, Segmented } from '../components/Layout.jsx'
import { TierGlyph } from '../components/Risk.jsx'
import { SegmentMap } from '../components/RoadMap.jsx'
import { Empty, ErrorState } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { fmtDistance, fmtInt, fmtNum } from '../lib/format.js'
import { compatMeta, HAZARD_LABEL, reportLabel, tierMeta, WEATHER_OPTIONS } from '../lib/risk.js'
import AlertBanner from './AlertBanner.jsx'
import { GPS_MIN_INTERVAL_MS } from './DriveProvider.jsx'
import { useDrive } from './useDrive.js'

function SpeedPanel() {
  const { result, speed, road, voice } = useDrive()
  const sc = result?.speed_comparison
  const advisory = sc?.compared_advisory_speed_kmph
  const adjusted = sc?.weather_adjusted_advisory_speed_kmph
  const color = result ? tierMeta(compatMeta(result.compatibility_status).tier).color : '#3ddc97'
  const max = Math.max(80, Math.ceil((Math.max(speed || 0, advisory || 0) + 20) / 20) * 20)
  return (
    <Panel bodyClass="p-4 sm:p-6">
      <AlertBanner />
      <div className="mt-4">
        <Gauge value={speed} max={max} marker={advisory} color={color} size={320} unit="km/h" label="Vehicle speed"
          band={adjusted && advisory && adjusted < advisory ? [adjusted, advisory] : undefined} />
      </div>
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-[12px] border border-seam bg-seam">
        <div className="bg-deck p-4">
          <p className="eyebrow">Advised speed</p>
          <p className="num mt-1 text-3xl font-semibold">{adjusted != null ? Math.round(adjusted) : '—'}</p>
          <p className="text-xs text-paint-3">
            {!sc ? 'km/h' : adjusted < advisory ? `${Math.round(advisory)} before weather and surface` : sc.is_advisory_officially_certified ? 'Engineer approved' : 'Estimate, not a legal limit'}
          </p>
        </div>
        <div className="bg-deck p-4">
          <p className="eyebrow">Over advised</p>
          <p className="num mt-1 text-3xl font-semibold">{sc ? Math.max(0, Math.round(sc.weather_adjusted_excess_kmph)) : '—'}</p>
          <p className="text-xs text-paint-3">km/h</p>
        </div>
      </div>
      <p className="sign-plate mt-4 max-w-full">
        <Icon name="route" size={15} />
        <span className="truncate">{result?.road_name || road?.road_name || (road ? `Road ${road.er_id}` : 'No road matched yet')}</span>
      </p>
      {result ? (
        <p className="num mt-2 font-mono text-xs text-paint-3">ER {result.matched_er_id} · {fmtNum(result.chainage_m, 0)} m along the road</p>
      ) : null}
      {voice.lastSpoken ? <p className="mt-2 text-xs text-paint-2">Last spoken: “{voice.lastSpoken}”</p> : null}
    </Panel>
  )
}

function Source() {
  const { mode, switchMode, weather, setWeather, share, setShare, sim, gps, road, voice } = useDrive()
  const [params, setParams] = useSearchParams()
  const [erInput, setErInput] = useState(params.get('er_id') || String(sim.route.length ? road?.er_id ?? '' : ''))
  const picks = useApi((signal) => api.driverRoads({ limit: 4 }, { signal }), [])
  const load = (id) => {
    setErInput(String(id))
    setParams({ er_id: id }, { replace: true })
    sim.load(id)
  }

  // A road passed in the link is loaded once.
  const linked = useRef(params.get('er_id'))
  const loadLinked = useRef(sim.load)
  useEffect(() => {
    if (linked.current) loadLinked.current(linked.current)
    linked.current = null
  }, [])

  const done = sim.route.length > 0 && sim.index >= sim.route.length
  return (
    <Panel bodyClass="p-4 sm:p-5">
      <Segmented label="Where the drive comes from" value={mode} onChange={switchMode} options={[['gps', 'My location', 'gps'], ['sim', 'Simulated route', 'route']]} />
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <label className="min-w-40 flex-1">
          <span className="eyebrow mb-1 block">Conditions</span>
          <select className="field" value={weather} onChange={(e) => setWeather(e.target.value)}>
            {WEATHER_OPTIONS.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
          </select>
        </label>
        <button type="button" className={voice.settings.enabled ? 'btn-primary' : 'btn-ghost'} aria-pressed={voice.settings.enabled} disabled={!voice.supported} onClick={voice.toggle}>
          <Icon name={voice.settings.enabled ? 'volume' : 'mute'} size={18} /> Voice {voice.settings.enabled ? 'on' : 'off'}
        </button>
      </div>

      {mode === 'gps' ? (
        <div className="mt-4 space-y-3">
          {gps.status === 'idle' || gps.status === 'error' ? (
            <button type="button" className="btn-primary w-full" onClick={gps.start}><Icon name="gps" size={16} /> Start driving</button>
          ) : (
            <button type="button" className="btn-ghost w-full" onClick={gps.stop}><Icon name="stop" size={16} /> Stop tracking</button>
          )}
          <p className="text-sm text-paint-2" role="status">
            {gps.status === 'live' ? `Live, accurate to ${fmtNum(gps.accuracy, 0)} m` : gps.status === 'waiting' ? 'Waiting for a GPS fix…' : gps.error || 'Location is off.'}
          </p>
          <label className="flex items-start gap-2 text-sm text-paint-2">
            <input type="checkbox" className="mt-1 accent-[#3ddc97]" checked={share} onChange={(e) => setShare(e.target.checked)} />
            <span>Share my speed with road officials, with no name and no location trail.</span>
          </label>
          <p className="text-xs text-paint-3">Your position is sent every {GPS_MIN_INTERVAL_MS / 1000} s to find the road. Roads more than 150 m away don't match.</p>
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (erInput) load(erInput) }}>
            <label htmlFor="sim-er" className="sr-only">Road ID</label>
            <input id="sim-er" className="field font-mono" inputMode="numeric" placeholder="Road ID (ER_ID)" value={erInput} onChange={(e) => setErInput(e.target.value.replace(/\D/g, ''))} />
            <button type="submit" className="btn-ghost shrink-0" disabled={!erInput || sim.loading}>{sim.loading ? 'Loading…' : 'Load'}</button>
          </form>
          {picks.data?.items?.length ? (
            <div>
              <p className="eyebrow mb-1.5">Or drive a critical road</p>
              <div className="flex flex-wrap gap-1.5">
                {picks.data.items.map((r) => (
                  <button key={r.er_id} type="button" onClick={() => load(r.er_id)} className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-seam-2 px-3 py-1.5 text-xs text-paint-2 transition hover:border-paint-3 hover:text-paint">
                    <TierGlyph tier={r.risk_tier} size={8} /> <span className="truncate">{r.road_name || r.er_id}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : null}
          {sim.error ? <ErrorState error={sim.error} compact /> : null}
          {sim.route.length ? (
            <div className="rounded-[10px] border border-seam bg-night/50 p-3">
              <p className="num text-right font-mono text-xs text-paint-3">{fmtInt(Math.min(sim.index, sim.route.length))} of {fmtInt(sim.route.length)} points</p>
              <div className="mt-2 h-1.5 rounded-full bg-deck-2">
                <div className="h-full rounded-full bg-hivis transition-[width] duration-700" style={{ width: `${Math.min(100, (sim.index / sim.route.length) * 100)}%` }} />
              </div>
              <div className="mt-3 flex gap-2">
                <button type="button" className="btn-primary flex-1" onClick={sim.toggle}>
                  <Icon name={sim.playing ? 'pause' : 'play'} size={16} /> {sim.playing ? 'Pause' : done ? 'Replay' : sim.index ? 'Resume' : 'Start drive'}
                </button>
                <button type="button" className="btn-ghost" aria-pressed={sim.rate === 4} onClick={() => sim.setRate(sim.rate === 4 ? 1 : 4)}>{sim.rate}×</button>
                <button type="button" className="btn-ghost" onClick={sim.restart} aria-label="Back to the start"><Icon name="stop" size={16} /></button>
              </div>
              <p className="mt-2 text-xs text-paint-3">Simulated: the road shape is real, the speeds follow a fixed pattern.</p>
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  )
}

function Ahead() {
  const { result } = useDrive()
  const list = [
    ...(result?.upcoming_hazards || []).map((h) => ({
      key: h.hazard_id,
      label: HAZARD_LABEL[h.hazard_type] || h.hazard_type,
      note: h.hazard_type === 'SCHOOL_ZONE' ? 'On this road; exact position not recorded' : h.target_advisory_speed_kmph ? `Take at ${Math.round(h.target_advisory_speed_kmph)} km/h` : 'Slow and watch',
      distance: h.hazard_type === 'SCHOOL_ZONE' ? null : h.distance_m,
      icon: h.hazard_type === 'SCHOOL_ZONE' ? 'school' : 'curve',
    })),
    ...(result?.reported_hazards || []).map((h) => ({
      key: `${h.hazard_type}-${h.latest_reported_at}`,
      label: reportLabel(h.hazard_type),
      note: `Driver report, not yet checked (${h.report_count})`,
      distance: h.distance_m,
      icon: 'flag',
    })),
  ].sort((a, b) => (a.distance ?? Infinity) - (b.distance ?? Infinity))

  return (
    <Panel title="Ahead of you" bodyClass="p-4">
      {!result ? (
        <p className="text-sm text-paint-2">Hazards show here once your road is found.</p>
      ) : !list.length ? (
        <p className="flex items-center gap-2 text-sm text-paint-2"><Icon name="check" size={16} className="text-hivis" /> Nothing flagged in the next 350 m.</p>
      ) : (
        <ol className="space-y-2">
          {list.slice(0, 6).map((h) => (
            <li key={h.key} className="flex items-center gap-3 rounded-[10px] border border-seam bg-night/40 p-3">
              <Icon name={h.icon} size={20} />
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">{h.label}</span>
                <span className="block text-xs text-paint-3">{h.note}</span>
              </span>
              {h.distance != null ? <span className="num font-mono text-lg font-semibold">{fmtDistance(h.distance)}</span> : null}
            </li>
          ))}
        </ol>
      )}
    </Panel>
  )
}

export default function DriveLive() {
  const { error, road, position, trail, result } = useDrive()
  const sc = result?.speed_comparison
  const vehicle = position ? [position.lat, position.lon] : null
  return (
    <>
      <h1 className="sr-only">Drive</h1>
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <SpeedPanel />
          <Panel title="Map" bodyClass="p-4">
            {road?.geometry || vehicle ? (
              <SegmentMap geometry={road?.geometry} tier={road?.risk_tier} vehicle={vehicle} trail={trail} className="h-72 sm:h-96" />
            ) : (
              <Empty title="No position yet" icon="map">Start driving, or load a road to simulate.</Empty>
            )}
          </Panel>
        </div>
        <div className="space-y-4 lg:col-span-5">
          <Source />
          {error ? <div className="panel"><ErrorState error={error} compact title={error.code === 'NETWORK_ERROR' ? undefined : 'Speed check failed'} /></div> : null}
          <Ahead />
          {sc ? (
            <Panel title="About these numbers" bodyClass="p-4 text-sm text-paint-2">
              <p>{sc.advisory_provenance_note}</p>
              <p className="mt-2">{sc.legal_limit_note}</p>
            </Panel>
          ) : null}
        </div>
      </div>
    </>
  )
}
