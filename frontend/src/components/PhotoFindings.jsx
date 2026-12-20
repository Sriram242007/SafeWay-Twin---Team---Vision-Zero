import { detectionList, visibilityTier, weatherLabel } from '../lib/assessment.js'
import { fmtNum, fmtPct } from '../lib/format.js'

const LIGHT = {
  likely_nighttime_or_low_light: 'Dark',
  borderline_low_light: 'Dim',
  likely_daytime: 'Bright',
}

function Card({ title, value, note, off }) {
  return (
    <li className="rounded-[12px] border border-seam bg-night/40 p-4">
      <p className="eyebrow">{title}</p>
      <p className={`display mt-1 text-2xl font-extrabold ${off ? 'text-paint-2' : ''}`}>{value}</p>
      <p className="mt-1 text-sm text-paint-2">{note}</p>
    </li>
  )
}

/** A model that did not run says so. It is never shown as "nothing found". */
function detection(title, finding, noneNote) {
  if (finding.status !== 'checked') return <Card title={title} off value="Not checked" note={finding.reason || 'This model did not run.'} />
  const found = finding.detections || []
  return <Card title={title} value={found.length ? detectionList(found) : 'None found'} note={found.length ? 'Model estimate. It can miss others.' : noneNote} />
}

/** Every model's share of one photo check (backend `PhotoCheckResponse`). */
export default function PhotoFindings({ check }) {
  const { potholes, road_users: users, weather, day_night: dayNight, low_light: light } = check
  return (
    <ul className="grid gap-3 sm:grid-cols-2" aria-label="Photo results">
      {detection('Potholes', potholes, 'The pothole model misses most potholes, so look for yourself.')}
      {detection('People, vehicles and animals', users, 'This does not prove the road is clear.')}
      {weather.status === 'checked' ? (
        <Card title="Weather" value={weatherLabel(weather.weather_class)} note={`Model estimate, ${fmtPct(weather.confidence, 1)} confidence`} />
      ) : (
        <Card title="Weather" off value="Not checked" note={weather.reason || 'This model did not run.'} />
      )}
      {dayNight.status === 'checked' && dayNight.label !== 'unknown' ? (
        <Card title="Day or night" value={dayNight.label === 'night' ? 'Night' : 'Day'} note={`Model estimate, ${fmtPct(dayNight.confidence, 1)} confidence`} />
      ) : (
        <Card title="Day or night" off value={dayNight.status === 'checked' ? 'Not sure' : 'Not checked'} note={dayNight.reason || 'The model gave no answer for this photo.'} />
      )}
      <Card title="Brightness (OpenCV)" value={LIGHT[light.screening_status]} note={`Average ${fmtNum(light.mean_luminance, 0)} of 255. Brightness alone does not decide day or night.`} />
      <Card title="Visibility (OpenCV)" value={visibilityTier(light.visibility_tier).label} note={`Low-visibility index ${fmtNum(light.low_visibility_index, 2)} (0 clear, 1 very poor), from haze, contrast and blur.`} />
    </ul>
  )
}
