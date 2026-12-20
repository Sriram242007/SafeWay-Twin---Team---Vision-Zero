import L from 'leaflet'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { CircleMarker, MapContainer, Polyline, Tooltip, useMapEvents } from 'react-leaflet'
import { api } from '../api/client.js'
import Icon from '../components/Icon.jsx'
import { RiskBadge, TierGlyph } from '../components/Risk.jsx'
import { BaseTiles } from '../components/RoadMap.jsx'
import { ErrorState } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { cleanDistrict, districtLabel } from '../lib/assessment.js'
import { fmtDistance, fmtInt, fmtNum } from '../lib/format.js'
import { lineCoords, toLatLngs, TN_BOUNDS } from '../lib/geo.js'
import { interventionMeta } from '../lib/interventions.js'
import { TIER_META, TIERS, tierMeta } from '../lib/risk.js'

const PAGE_LIMIT = 1000
// Canvas draws 1,000 lines smoothly; the tolerance widens the click target around thin roads.
const canvasRenderer = L.canvas({ tolerance: 8 })

function ViewportWatcher({ onChange }) {
  const timer = useRef()
  const map = useMapEvents({
    moveend: () => {
      clearTimeout(timer.current)
      timer.current = setTimeout(() => onChange(map.getBounds(), map.getZoom()), 300)
    },
  })
  useEffect(() => {
    onChange(map.getBounds(), map.getZoom())
    return () => clearTimeout(timer.current)
  }, [map, onChange])
  return null
}

const bboxParam = (b) =>
  [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((v) => v.toFixed(5)).join(',')

function Segment({ road, selected, onSelect }) {
  const m = tierMeta(road.risk_tier)
  const coords = lineCoords(road.geometry)
  const handlers = { click: () => onSelect(road) }
  const tip = (
    <Tooltip className="road-tip" sticky direction="top" offset={[0, -6]}>
      <b>{road.road_name || `Segment ${road.er_id}`}</b>
      <br />
      {m.label} · score {fmtNum(road.passport_risk_score)}
    </Tooltip>
  )
  if (coords.length >= 2) {
    return (
      <>
        {selected ? <Polyline positions={toLatLngs(coords)} pathOptions={{ color: '#d4ff3a', weight: m.weight + 8, opacity: 0.45 }} /> : null}
        <Polyline positions={toLatLngs(coords)} pathOptions={{ color: m.color, weight: m.weight, opacity: 0.95 }} eventHandlers={handlers}>
          {tip}
        </Polyline>
      </>
    )
  }
  if (road.centroid) {
    return (
      <CircleMarker
        center={[road.centroid.lat, road.centroid.lon]}
        radius={2 + m.weight}
        pathOptions={{ color: selected ? '#d4ff3a' : '#08090b', weight: 2, fillColor: m.color, fillOpacity: 0.95 }}
        eventHandlers={handlers}
      >
        {tip}
      </CircleMarker>
    )
  }
  return null
}

function FilterBar({ params, setParam, options }) {
  const tier = params.get('tier') || ''
  return (
    <div className="panel pointer-events-auto flex flex-col gap-3 p-3 shadow-2xl shadow-black/50 sm:p-4">
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Risk tier">
        <button
          type="button"
          onClick={() => setParam('tier', '')}
          aria-pressed={!tier}
          className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${
            !tier ? 'border-hivis bg-hivis text-hivis-ink' : 'border-seam-2 text-paint-2 hover:text-paint'
          }`}
        >
          All tiers
        </button>
        {TIERS.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setParam('tier', tier === t ? '' : t)}
            aria-pressed={tier === t}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition ${
              tier === t ? 'border-paint bg-paint text-night' : 'border-seam-2 text-paint-2 hover:text-paint'
            }`}
          >
            <TierGlyph tier={t} size={9} />
            {TIER_META[t].label}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2 sm:flex sm:items-center">
        <label className="sr-only" htmlFor="f-district">District</label>
        {options.districts?.length ? (
          <select id="f-district" className="field py-1.5 text-xs sm:w-40" value={params.get('district') || ''} onChange={(e) => setParam('district', e.target.value)}>
            <option value="">All districts</option>
            {options.districts.map((d) => {
              const id = typeof d === 'object' ? d.district_id : d
              const name = typeof d === 'object' && d.name ? d.name : Number(id) < 0 ? `Unassigned (${id})` : `District ${id}`
              return <option key={id} value={id}>{name}</option>
            })}
          </select>
        ) : (
          <input
            id="f-district"
            className="field py-1.5 text-xs sm:w-36"
            inputMode="numeric"
            placeholder="District ID"
            defaultValue={params.get('district') || ''}
            onBlur={(e) => setParam('district', cleanDistrict(e.target.value))}
            onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
          />
        )}
        <label className="sr-only" htmlFor="f-cat">Road category</label>
        {options.road_categories?.length ? (
          <select id="f-cat" className="field py-1.5 text-xs sm:w-40" value={params.get('category') || ''} onChange={(e) => setParam('category', e.target.value)}>
            <option value="">All categories</option>
            {options.road_categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        ) : (
          <input
            id="f-cat"
            className="field py-1.5 text-xs sm:w-36"
            placeholder="Category e.g. RR(VR)"
            defaultValue={params.get('category') || ''}
            onBlur={(e) => setParam('category', e.target.value.trim())}
            onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
          />
        )}
        <label className="col-span-2 inline-flex cursor-pointer items-center gap-2 text-xs text-paint-2 sm:ml-1">
          <input
            type="checkbox"
            className="h-4 w-4 accent-[#d4ff3a]"
            checked={params.get('school') === '1'}
            onChange={(e) => setParam('school', e.target.checked ? '1' : '')}
          />
          School zones only
        </label>
      </div>
    </div>
  )
}

function Legend() {
  return (
    <div className="panel pointer-events-auto hidden p-4 sm:block">
      <p className="eyebrow mb-2">Passport risk</p>
      <ul className="space-y-1.5">
        {[...TIERS].reverse().map((t) => (
          <li key={t} className="flex items-center gap-2.5 text-xs">
            <span className="w-8 rounded-full" style={{ height: TIER_META[t].weight, background: TIER_META[t].color }} />
            <TierGlyph tier={t} size={9} />
            <span className="text-paint-2">{TIER_META[t].label}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function SegmentDrawer({ road, onClose }) {
  const iv = interventionMeta(road.recommended_intervention)
  return (
    <aside
      className="panel pointer-events-auto reveal max-h-[60dvh] overflow-y-auto p-5 shadow-2xl shadow-black/60 lg:max-h-none"
      aria-label="Selected road segment"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="eyebrow">ER {road.er_id} · {districtLabel(road.district_id)}</p>
          <h2 className="display mt-1 text-2xl font-extrabold leading-none">{road.road_name || `Segment ${road.er_id}`}</h2>
        </div>
        <button type="button" onClick={onClose} className="btn-quiet -mr-2 -mt-1 p-2" aria-label="Close details">
          <Icon name="close" size={18} />
        </button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <RiskBadge tier={road.risk_tier} score={road.passport_risk_score} />
        {road.road_category ? <span className="rounded-full border border-seam-2 px-2.5 py-1 font-mono text-[11px] text-paint-2">{road.road_category}</span> : null}
        {road.school_zone_flag ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-seam-2 px-2.5 py-1 text-[11px] text-paint-2">
            <Icon name="school" size={13} /> School zone
          </span>
        ) : null}
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
        <div><dt className="eyebrow">Length</dt><dd className="mt-0.5 font-semibold">{fmtDistance(road.length_m)}</dd></div>
        <div><dt className="eyebrow">Tightest curve</dt><dd className="mt-0.5 font-semibold">{road.min_curve_radius_m != null ? `R ${fmtNum(road.min_curve_radius_m, 0)} m` : '—'}</dd></div>
        <div><dt className="eyebrow">Design speed</dt><dd className="mt-0.5 font-semibold">{fmtNum(road.design_speed_kmph, 0)} km/h</dd></div>
        <div><dt className="eyebrow">Curve advisory</dt><dd className="mt-0.5 font-semibold">{fmtNum(road.advisory_speed_kmph, 0)} km/h</dd></div>
      </dl>
      <div className="mt-4 rounded-[10px] border border-seam bg-night/60 p-3">
        <p className="eyebrow">Recommended</p>
        <p className="mt-1 font-semibold">{iv.label}</p>
      </div>
      <div className="mt-4 grid grid-cols-2 gap-2">
        <Link to={`/passport/${road.er_id}`} className="btn-primary text-xs">
          <Icon name="passport" size={16} /> Passport
        </Link>
        <Link to={`/drive/live?er_id=${road.er_id}`} className="btn-ghost text-xs">
          <Icon name="drive" size={16} /> Drive it
        </Link>
      </div>
    </aside>
  )
}

export default function RiskMap() {
  const [params, setParams] = useSearchParams()
  const [viewport, setViewport] = useState(null)
  const [selected, setSelected] = useState(null)
  const summary = useApi((signal) => api.roadsSummary({ signal }), [])

  const setParam = useCallback(
    (key, value) => {
      setParams((p) => {
        const next = new URLSearchParams(p)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      }, { replace: true })
    },
    [setParams],
  )

  const onViewport = useCallback((bounds, zoom) => setViewport({ bbox: bboxParam(bounds), zoom }), [])

  const query = useMemo(
    () => ({
      bbox: viewport?.bbox,
      risk_tier: params.get('tier') || undefined,
      district_id: params.get('district') || undefined,
      road_category: params.get('category') || undefined,
      school_zone_only: params.get('school') === '1' ? true : undefined,
      include_geometry: true,
      limit: PAGE_LIMIT,
    }),
    [viewport?.bbox, params],
  )

  const roads = useApi((signal) => api.roads(query, { signal }), [JSON.stringify(query)], { enabled: !!viewport })

  const items = useMemo(
    () => [...(roads.data?.items || [])].sort((a, b) => tierMeta(a.risk_tier).order - tierMeta(b.risk_tier).order),
    [roads.data],
  )

  const shown = items.length
  const total = roads.data?.total

  return (
    <div className="relative h-[calc(100dvh-58px-62px)] lg:h-dvh">
      <MapContainer bounds={TN_BOUNDS} className="h-full w-full" zoomControl={false} renderer={canvasRenderer} minZoom={6}>
        <BaseTiles />
        <ViewportWatcher onChange={onViewport} />
        {items.map((r) => (
          <Segment key={r.er_id} road={r} selected={selected?.er_id === r.er_id} onSelect={setSelected} />
        ))}
      </MapContainer>

      {/* Overlay layer */}
      <div className="pointer-events-none absolute inset-0 z-[500] flex flex-col p-3 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="pointer-events-auto reveal">
            <p className="eyebrow">KM 02 · Interactive</p>
            <h1 className="display text-4xl font-black leading-none drop-shadow-[0_2px_12px_rgba(0,0,0,.9)] sm:text-5xl">Risk Map</h1>
          </div>
          <div className="w-full lg:w-auto lg:max-w-[640px]">
            <FilterBar params={params} setParam={setParam} options={summary.data || {}} />
          </div>
        </div>

        <div className="mt-3 flex items-center gap-2">
          <span className="panel pointer-events-auto inline-flex items-center gap-2 px-3 py-1.5 text-xs" role="status" aria-live="polite">
            {roads.loading ? (
              <span className="h-2 w-2 rounded-full bg-hivis" style={{ animation: 'blink 1s infinite' }} />
            ) : (
              <Icon name="layers" size={14} className="text-paint-2" />
            )}
            {roads.loading && !roads.data
              ? 'Loading segments in view…'
              : roads.data
                ? <>Showing <b className="num font-mono">{fmtInt(shown)}</b>{typeof total === 'number' && total > shown ? <> of <b className="num font-mono">{fmtInt(total)}</b> in view · zoom in for all</> : ' in view'}</>
                : 'No segments loaded'}
          </span>
        </div>

        <div className="mt-auto flex flex-col-reverse gap-3 lg:flex-row lg:items-end lg:justify-between">
          <Legend />
          {selected ? (
            <div className="w-full lg:w-[360px]">
              <SegmentDrawer road={selected} onClose={() => setSelected(null)} />
            </div>
          ) : roads.data && !items.length && !roads.loading ? (
            <div className="panel pointer-events-auto p-4 text-sm text-paint-2 lg:w-[360px]">
              No segments match these filters in this view. Pan, zoom out or clear a filter.
            </div>
          ) : null}
        </div>
      </div>

      {roads.error && !roads.data ? (
        <div className="absolute inset-0 z-[600] grid place-items-center bg-night/70 p-4 backdrop-blur-sm">
          <div className="panel w-full max-w-md">
            <ErrorState error={roads.error} onRetry={roads.reload} />
          </div>
        </div>
      ) : null}
    </div>
  )
}
