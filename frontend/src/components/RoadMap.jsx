import { useEffect, useMemo } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer, useMap } from 'react-leaflet'
import { boundsOf, lineCoords, toLatLngs, TN_BOUNDS } from '../lib/geo.js'
import { tierMeta } from '../lib/risk.js'

// Default: standard OpenStreetMap tiles, darkened in CSS (.tiles-night). Set VITE_MAP_TILE_URL to use
// a dark tile service instead (then the CSS filter is skipped). Heavy production use needs your own tile provider.
const CUSTOM_TILES = import.meta.env.VITE_MAP_TILE_URL
const TILE_URL = CUSTOM_TILES || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const TILE_ATTRIBUTION =
  import.meta.env.VITE_MAP_TILE_ATTRIBUTION ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'

export function BaseTiles() {
  return <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} maxZoom={19} className={CUSTOM_TILES ? '' : 'tiles-night'} />
}

function FitTo({ bounds, padding = 32 }) {
  const map = useMap()
  useEffect(() => {
    if (bounds) map.fitBounds(bounds, { padding: [padding, padding], maxZoom: 17 })
  }, [map, bounds, padding])
  return null
}

/** Small map that frames one road segment, coloured by tier; optional vehicle marker. */
export function SegmentMap({ geometry, tier, vehicle, trail, className = 'h-64', interactive = true }) {
  const coords = useMemo(() => lineCoords(geometry), [geometry])
  const latlngs = useMemo(() => toLatLngs(coords), [coords])
  // Only re-frame when the road changes (or, with no road, when the vehicle moves ~100 m).
  const vehicleKey = !coords.length && vehicle ? `${vehicle[0].toFixed(3)},${vehicle[1].toFixed(3)}` : ''
  const bounds = useMemo(() => {
    if (coords.length) return boundsOf(coords)
    if (vehicleKey) {
      const [lat, lon] = vehicleKey.split(',').map(Number)
      return [[lat - 0.004, lon - 0.004], [lat + 0.004, lon + 0.004]]
    }
    return TN_BOUNDS
  }, [coords, vehicleKey])
  const m = tierMeta(tier)
  return (
    <div className={`overflow-hidden rounded-[12px] border border-seam ${className}`}>
      <MapContainer
        bounds={bounds}
        className="h-full w-full"
        zoomControl={interactive}
        scrollWheelZoom={false}
        dragging={interactive}
        attributionControl
      >
        <BaseTiles />
        <FitTo bounds={bounds} />
        {latlngs.length ? (
          <>
            <Polyline positions={latlngs} pathOptions={{ color: '#0a1322', weight: m.weight + 6, opacity: 0.9 }} />
            <Polyline positions={latlngs} pathOptions={{ color: m.color, weight: m.weight + 1, opacity: 1 }} />
          </>
        ) : null}
        {trail?.length > 1 ? (
          <Polyline positions={trail} pathOptions={{ color: '#3ddc97', weight: 3, opacity: 0.9, dashArray: '2 7', lineCap: 'round' }} />
        ) : null}
        {vehicle ? (
          <CircleMarker
            center={vehicle}
            radius={8}
            pathOptions={{ color: '#0a1322', weight: 3, fillColor: '#3ddc97', fillOpacity: 1 }}
          />
        ) : null}
      </MapContainer>
    </div>
  )
}
