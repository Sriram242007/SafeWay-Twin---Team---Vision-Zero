import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client.js'
import { assessPhoto } from '../api/photoAssessment.js'
import { DayNightReading, PassportLink, ScoreStrip, WeatherReading } from '../components/Assessment.jsx'
import Icon from '../components/Icon.jsx'
import { DataTable, PageHeader, Panel } from '../components/Layout.jsx'
import { AnnotatedPhoto, Dropzone, GroupKey, PhotoCaption } from '../components/Photo.jsx'
import { Empty, ErrorState } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { usePhoto } from '../hooks/usePhoto.js'
import { hazardGroup, visibilityTier, weatherLabel } from '../lib/assessment.js'
import { fmtNum, fmtPct, humanize } from '../lib/format.js'
import { MODELS } from '../lib/modelEvidence.js'

const IDLE = { loading: false, error: null, result: null }

const MODES = {
  full: { label: 'Full road check', text: 'Every model on one photo: day or night, weather, potholes and road users. Needs a road ID.' },
  night: { label: 'Night hazards', text: 'People, vehicles, animals and potholes in a night photo.' },
  pothole: { label: 'Potholes & visibility', text: 'Potholes, weather and haze in a daytime photo.' },
}

/** Run the models for a mode and return one shape: { hazards, assessment?, condition?, vision? }. */
async function inspect(mode, file, meta, opts) {
  if (mode === 'full') return assessPhoto(Number(meta.er_id), file, {}, opts)
  if (mode === 'night') {
    const r = await api.analyzeNightHazards(file, meta, opts)
    return { hazards: r.detections || [], condition: r.image_condition }
  }
  const r = await api.analyzeImage(file, meta, opts)
  return { hazards: r.hazards || [], vision: r }
}

function Detections({ hazards, threshold, setThreshold }) {
  const shown = hazards.filter((h) => (h.confidence ?? 0) >= threshold).sort((a, b) => b.confidence - a.confidence)
  return (
    <Panel eyebrow="In this photo" title="Detections" delay={60}>
      {!hazards.length ? (
        <Empty title="Nothing found" icon="info">The models saw no hazards here. They miss some, so this doesn't prove the road is clear.</Empty>
      ) : (
        <>
          <label className="block">
            <span className="flex items-center justify-between">
              <span className="eyebrow">Show confidence above</span>
              <span className="num font-mono text-sm">{Math.round(threshold * 100)}%</span>
            </span>
            <input type="range" min="0" max="0.95" step="0.05" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="mt-2 w-full accent-[#d4ff3a]" />
          </label>
          {!shown.length ? (
            <Empty title="Nothing above this level" icon="info">Lower it to see {hazards.length} weaker detection{hazards.length === 1 ? '' : 's'}.</Empty>
          ) : (
            <ol className="mt-4 space-y-2.5">
              {shown.map((h, i) => {
                const g = hazardGroup(h)
                return (
                  <li key={i} className="rounded-[10px] border border-seam bg-night/40 p-3">
                    <div className="flex items-center justify-between gap-3">
                      <span className="flex items-center gap-2.5">
                        <span className="h-3 w-3 shrink-0 rounded-[2px]" style={{ background: g.color }} />
                        <span>
                          <span className="block font-semibold leading-tight">{humanize(h.label)}</span>
                          <span className="text-xs text-paint-3">{g.label}</span>
                        </span>
                      </span>
                      <span className="num font-mono text-lg font-semibold">{fmtNum((h.confidence ?? 0) * 100, 0)}%</span>
                    </div>
                  </li>
                )
              })}
            </ol>
          )}
        </>
      )}
    </Panel>
  )
}

const METRICS = [
  ['mean_luminance', 'Brightness', (v) => `${fmtNum(v, 0)} / 255`],
  ['michelson_contrast', 'Contrast', (v) => fmtNum(v, 2)],
  ['laplacian_var', 'Sharpness', (v) => fmtNum(v, 0)],
  ['dark_channel_mean', 'Haze', (v) => fmtNum(v, 2)],
  ['sobel_edge_density', 'Edge detail', (v) => fmtNum(v, 2)],
]

/** Measured image quality, shared by every mode. `index` runs from 0 (clear) to 1 (very poor). */
function Visibility({ index, tier, dark, metrics, weather, notes }) {
  const rows = METRICS.filter(([k]) => typeof metrics?.[k] === 'number').map(([key, label, show]) => ({ key, label, value: show(metrics[key]) }))
  return (
    <Panel eyebrow="Measured from the pixels" title="Visibility" delay={120}>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <p className="eyebrow">{weather ? 'Weather' : 'View'}</p>
          <p className="display mt-1 text-3xl font-black leading-none">{weather ? weatherLabel(weather) : dark && tier === 'good' ? 'Sharp but dark' : visibilityTier(tier).label}</p>
        </div>
        <div>
          <p className="eyebrow">Low-visibility index</p>
          <p className="num mt-1 text-3xl font-semibold leading-none">{typeof index === 'number' ? fmtNum(index, 2) : '—'}</p>
          <p className="mt-1.5 text-xs text-paint-3">0 is clear, 1 is very poor</p>
        </div>
      </div>
      {notes?.length ? <ul className="mt-4 space-y-1 text-sm text-paint-2">{notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
      {rows.length ? (
        <div className="mt-4">
          <DataTable caption="Image measurements" columns={[{ key: 'label', label: 'Measure' }, { key: 'value', label: 'Value', align: 'right' }]} rows={rows} />
        </div>
      ) : null}
      <p className="mt-3 text-xs text-paint-3">These measure the photo, not how far a driver can see. They don't count darkness as poor visibility.</p>
    </Panel>
  )
}

/** "Weather classified by random_forest (confidence=0.99, lighting=unknown)." is for logs, not people. */
const readableNotes = (notes) =>
  (notes || []).map((n) => {
    const m = /^Weather classified by .*confidence=([\d.]+)/.exec(n)
    return m ? `The weather model is ${fmtPct(Number(m[1]), 1)} sure.` : n
  })

function Results({ mode, result, threshold, setThreshold, onFullCheck }) {
  const { assessment, condition, vision, hazards } = result
  const vis = assessment?.visibility_assessment
  return (
    <>
      {assessment ? <DayNightReading visibility={vis} hadPhoto /> : null}
      <Detections hazards={hazards} threshold={threshold} setThreshold={setThreshold} />
      {result.check?.road_users.status === 'unavailable' ? (
        <p className="panel p-4 text-sm text-paint-2">The night road-user model isn't installed on this server, so only potholes were checked.</p>
      ) : null}
      {assessment ? (
        <>
          <WeatherReading weather={assessment.weather_assessment} />
          {vis?.opencv_indicators ? (
            <Visibility
              index={typeof vis.visibility_risk_score === 'number' ? vis.visibility_risk_score / 100 : null}
              tier={vis.visibility_tier}
              dark={vis.lighting?.lighting_class === 'night' || vis.low_light_screening?.screening_status === 'likely_nighttime_or_low_light'}
              metrics={vis.opencv_indicators}
            />
          ) : null}
        </>
      ) : (
        <>
          {condition ? <Visibility index={condition.low_visibility_score} tier={condition.visibility_tier} dark={condition.is_low_light_proxy} metrics={condition} /> : null}
          {vision ? <Visibility index={vision.low_visibility_index} metrics={vision.visibility_metrics} weather={vision.weather_class} notes={readableNotes(vision.assessment_notes)} /> : null}
          <div className="panel p-4">
            <p className="font-semibold">Is it day or night?</p>
            <p className="mt-1 text-sm text-paint-2">The ACDC day/night model runs in the full road check{mode === 'night' ? ', with these same hazards' : ''}.</p>
            <button type="button" className="btn-ghost mt-3 text-xs" onClick={onFullCheck}>Switch to the full check</button>
          </div>
        </>
      )}
    </>
  )
}

/** What each model was trained on and how it tested, so a result can be weighed. */
function ModelNotes() {
  return (
    <Panel eyebrow="Before you rely on it" title="How good are the models?" delay={160}>
      <ul className="divide-y divide-seam/70">
        {MODELS.map((m) => (
          <li key={m.key} className="flex items-baseline gap-4 py-3 first:pt-0 last:pb-0">
            <span className="num w-14 shrink-0 text-2xl font-semibold">{Math.round(m.metric * 100)}%</span>
            <span>
              <span className="block font-semibold">{m.name}</span>
              <span className="block text-sm text-paint-2">{m.metricLabel}</span>
              <span className="block text-xs text-paint-3">{m.caution}</span>
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

export default function Inspection() {
  const [mode, setMode] = useState('full')
  const photo = usePhoto()
  const [meta, setMeta] = useState({ lat: '', lon: '', er_id: '' })
  const [state, setState] = useState(IDLE)
  const [threshold, setThreshold] = useState(0.25)
  const controller = useRef(null)
  useEffect(() => () => controller.current?.abort(), [])
  const picks = useApi((signal) => api.roads({ risk_tier: 'critical', limit: 4 }, { signal }), [])

  const resetResult = () => {
    controller.current?.abort()
    setState(IDLE)
  }
  const switchMode = (m) => {
    if (m === mode) return
    resetResult()
    setMode(m)
  }
  const needsRoad = mode === 'full' && !meta.er_id

  const analyze = async () => {
    if (!photo.file || needsRoad) return
    controller.current?.abort()
    const c = new AbortController()
    controller.current = c
    setState({ loading: true, error: null, result: null })
    try {
      const result = await inspect(mode, photo.file, meta, { signal: c.signal })
      if (!c.signal.aborted) setState({ loading: false, error: null, result })
    } catch (error) {
      if (!c.signal.aborted) setState({ loading: false, error, result: null })
    }
  }

  const { result, error, loading } = state
  const hazards = result?.hazards || []
  const visible = hazards.filter((h) => (h.confidence ?? 0) >= threshold)
  // Without pothole weights the API still measures visibility and returns it with the error.
  const partial = error?.details?.visibility_analysis
  const fields = mode === 'full'
    ? [['er_id', 'Road ID (ER_ID)', 'e.g. 1845258']]
    : [['er_id', 'Road ID (ER_ID)', 'e.g. 1845258'], ['lat', 'Latitude', 'e.g. 12.1452'], ['lon', 'Longitude', 'e.g. 79.1234']]

  return (
    <>
      <PageHeader km="05" eyebrow="Camera evidence" title="AI Road Inspection">
        Check a road photo for potholes, road users, weather and whether it was taken by day or night.
      </PageHeader>

      <div className="mb-4">
        <div className="flex flex-wrap gap-2" role="group" aria-label="What to check">
          {Object.entries(MODES).map(([k, m]) => (
            <button
              key={k}
              type="button"
              aria-pressed={mode === k}
              onClick={() => switchMode(k)}
              className={`rounded-full border px-3.5 py-1.5 text-sm font-semibold transition ${mode === k ? 'border-hivis bg-hivis text-hivis-ink' : 'border-seam-2 text-paint-2 hover:text-paint'}`}
            >
              {m.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-sm text-paint-2">{MODES[mode].text}</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          {photo.url ? (
            <Panel bodyClass="p-3 sm:p-4">
              <AnnotatedPhoto src={photo.url} hazards={visible} loading={loading} />
              <PhotoCaption file={photo.file} onRemove={() => { photo.clear(); resetResult() }} />
              <GroupKey hazards={visible} />
            </Panel>
          ) : (
            <Dropzone onFile={(f) => { if (photo.pick(f)) resetResult() }} />
          )}
          {photo.problem ? <p className="text-sm text-danger" role="alert">{photo.problem}</p> : null}

          <Panel eyebrow={mode === 'full' ? 'Needed' : 'Optional'} title="Where was it taken?" delay={60}>
            <div className="grid gap-3 sm:grid-cols-3">
              {fields.map(([k, label, ph]) => (
                <label key={k} className="block">
                  <span className="eyebrow mb-1 block">{label}</span>
                  <input
                    className="field font-mono"
                    inputMode={k === 'er_id' ? 'numeric' : 'decimal'}
                    placeholder={ph}
                    value={meta[k]}
                    onChange={(e) => {
                      const value = e.target.value.replace(k === 'er_id' ? /\D/g : /[^\d.-]/g, '')
                      setMeta((m) => ({ ...m, [k]: value }))
                      if (k === 'er_id') resetResult()
                    }}
                  />
                </label>
              ))}
            </div>
            {mode === 'full' && picks.data?.items?.length ? (
              <div className="mt-3">
                <p className="mb-1.5 text-xs text-paint-2">Or pick a critical road</p>
                <div className="flex flex-wrap gap-1.5">
                  {picks.data.items.map((r) => (
                    <button
                      key={r.er_id}
                      type="button"
                      aria-pressed={meta.er_id === String(r.er_id)}
                      onClick={() => { setMeta((m) => ({ ...m, er_id: String(r.er_id) })); resetResult() }}
                      className={`max-w-full truncate rounded-full border px-2.5 py-1 text-xs transition ${meta.er_id === String(r.er_id) ? 'border-hivis text-hivis' : 'border-seam-2 text-paint-2 hover:border-paint-3 hover:text-paint'}`}
                    >
                      {r.road_name || `ER ${r.er_id}`}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
            <button type="button" className="btn-primary mt-4 w-full sm:w-auto" onClick={analyze} disabled={!photo.file || loading || needsRoad}>
              <Icon name="inspect" size={16} /> {loading ? 'Checking…' : 'Check this photo'}
            </button>
            {photo.file && needsRoad ? <p className="mt-2 text-sm text-paint-2">Add a road ID first, or choose another check above.</p> : null}
          </Panel>

          {result?.assessment ? (
            <Panel eyebrow="With this photo" title="What it means for the road" delay={80}>
              <ScoreStrip assessment={result.assessment} />
              <p className="mt-3 text-xs text-paint-2">The road design score comes from the passport. One photo never changes it.</p>
              <div className="mt-4"><PassportLink erId={result.assessment.road_segment.ER_ID} name={result.assessment.road_segment.RoadName} /></div>
            </Panel>
          ) : null}
        </div>

        <div className="space-y-4 lg:col-span-5" aria-live="polite">
          {error ? (
            <>
              <div className="panel">
                <ErrorState error={error} onRetry={analyze} title={error.code?.endsWith('_MODEL_UNAVAILABLE') ? 'This model is not installed' : undefined} />
              </div>
              {partial ? <Visibility index={partial.low_visibility_index} metrics={partial.visibility_metrics} weather={partial.weather_class} notes={readableNotes(partial.assessment_notes)} /> : null}
            </>
          ) : result ? (
            <Results mode={mode} result={result} threshold={threshold} setThreshold={setThreshold} onFullCheck={() => switchMode('full')} />
          ) : (
            <ModelNotes />
          )}
        </div>
      </div>
    </>
  )
}
