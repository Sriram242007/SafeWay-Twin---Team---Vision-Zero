import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client.js'
import Icon from '../components/Icon.jsx'
import { DataTable, PageHeader, Panel } from '../components/Layout.jsx'
import { Empty, ErrorState, Loading } from '../components/States.jsx'
import { fmtNum, humanize } from '../lib/format.js'

const MAX_BYTES = 10 * 1024 * 1024
const ACCEPT = ['image/jpeg', 'image/png', 'image/webp']

/** bbox_norm is YOLO order: [x_center, y_center, width, height], each 0–1. */
function boxStyle([xc, yc, w, h]) {
  return {
    left: `${(xc - w / 2) * 100}%`,
    top: `${(yc - h / 2) * 100}%`,
    width: `${w * 100}%`,
    height: `${h * 100}%`,
  }
}

function Dropzone({ onFile, disabled }) {
  const input = useRef(null)
  const [over, setOver] = useState(false)
  const take = (files) => {
    const f = files?.[0]
    if (f) onFile(f)
  }
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        take(e.dataTransfer.files)
      }}
      className={`relative grid min-h-64 place-items-center rounded-[14px] border-2 border-dashed p-8 text-center transition ${
        over ? 'border-hivis bg-hivis/5' : 'border-seam-2 bg-night/40'
      }`}
    >
      <div>
        <span className="mx-auto grid h-14 w-14 place-items-center rounded-full border border-seam-2 text-paint-2">
          <Icon name="upload" size={24} />
        </span>
        <p className="display mt-4 text-2xl font-bold">Drop a dashcam or survey photo</p>
        <p className="mt-1 text-sm text-paint-2">JPEG, PNG or WebP, up to 10 MB</p>
        <button type="button" className="btn-primary mt-5" onClick={() => input.current?.click()} disabled={disabled}>
          Choose image
        </button>
        <input
          ref={input}
          type="file"
          accept={ACCEPT.join(',')}
          className="sr-only"
          onChange={(e) => {
            take(e.target.files)
            e.target.value = ''
          }}
        />
      </div>
    </div>
  )
}

function Detections({ hazards, threshold, setThreshold }) {
  const shown = hazards.filter((h) => (h.confidence ?? 0) >= threshold).sort((a, b) => b.confidence - a.confidence)
  return (
    <Panel eyebrow="Model output" title="Detections" delay={60}>
      <label className="block">
        <span className="flex items-center justify-between">
          <span className="eyebrow">Show confidence ≥</span>
          <span className="num font-mono text-sm">{Math.round(threshold * 100)}%</span>
        </span>
        <input type="range" min="0" max="0.95" step="0.05" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="mt-2 w-full accent-[#d4ff3a]" />
      </label>
      {!hazards.length ? (
        <Empty title="No hazards detected" icon="check">The model returned no detections for this image.</Empty>
      ) : !shown.length ? (
        <Empty title="Nothing above this threshold" icon="info">Lower the threshold to see {hazards.length} weaker detection{hazards.length === 1 ? '' : 's'}.</Empty>
      ) : (
        <ol className="mt-4 space-y-2.5">
          {shown.map((h, i) => (
            <li key={i} className="rounded-[10px] border border-seam bg-night/40 p-3">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-semibold">
                  <span className="num mr-2 font-mono text-xs text-paint-3">{String(i + 1).padStart(2, '0')}</span>
                  {humanize(h.label)}
                </span>
                <span className="num font-mono text-lg font-semibold">{fmtNum((h.confidence ?? 0) * 100, 0)}%</span>
              </div>
              <div className="mt-2 h-1.5 rounded-full bg-deck-2">
                <div className="h-full rounded-full bg-hivis" style={{ width: `${(h.confidence ?? 0) * 100}%` }} />
              </div>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  )
}

function Visibility({ result }) {
  const lvi = result.low_visibility_index
  const metrics = result.visibility_metrics || {}
  const rows = Object.entries(metrics).map(([k, v]) => ({ key: k, label: humanize(k), value: typeof v === 'number' ? fmtNum(v, 3) : String(v) }))
  if (lvi == null && !result.weather_class && !rows.length) return null
  return (
    <Panel eyebrow="OpenCV" title="Visibility" delay={120}>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <p className="eyebrow">Condition</p>
          <p className="display mt-1 text-3xl font-black">{result.weather_class ? humanize(result.weather_class) : '—'}</p>
        </div>
        <div>
          <p className="eyebrow">Low-visibility index</p>
          <p className="mt-1 text-3xl font-semibold">{lvi != null ? fmtNum(lvi, 2) : '—'}</p>
          {lvi != null ? (
            <div className="mt-2 h-1.5 rounded-full bg-deck-2">
              <div className="h-full rounded-full bg-paint" style={{ width: `${Math.min(1, lvi) * 100}%` }} />
            </div>
          ) : null}
          <p className="mt-1 text-[11px] text-paint-3">0 clear · 1 very poor</p>
        </div>
      </div>
      {rows.length ? (
        <div className="mt-5">
          <DataTable caption="Visibility metrics" columns={[{ key: 'label', label: 'Metric' }, { key: 'value', label: 'Value', align: 'right' }]} rows={rows} />
        </div>
      ) : null}
    </Panel>
  )
}

export default function Inspection() {
  const [mode, setMode] = useState('pothole')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [meta, setMeta] = useState({ lat: '', lon: '', er_id: '' })
  const [state, setState] = useState({ loading: false, error: null, result: null })
  const [threshold, setThreshold] = useState(0.25)
  const [fileError, setFileError] = useState(null)

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  const pick = (f) => {
    setFileError(null)
    if (!ACCEPT.includes(f.type)) return setFileError('Use a JPEG, PNG or WebP image.')
    if (f.size > MAX_BYTES) return setFileError('That image is over 10 MB.')
    setFile(f)
    setPreview(URL.createObjectURL(f))
    setState({ loading: false, error: null, result: null })
  }

  const analyze = async () => {
    if (!file) return
    setState({ loading: true, error: null, result: null })
    try {
      const result =
        mode === 'night'
          ? await api.analyzeNightHazards(file, meta)
          : await api.analyzeImage(file, meta)
      setState({ loading: false, error: null, result })
    } catch (error) {
      setState({ loading: false, error, result: null })
    }
  }

  const hazards = state.result?.hazards || state.result?.detections || []
  // Without pothole weights the API still measures visibility and returns it with the error.
  const partialVisibility = state.error?.details?.visibility_analysis
  const visible = hazards.filter((h) => (h.confidence ?? 0) >= threshold && Array.isArray(h.bbox_norm) && h.bbox_norm.length === 4)
  const imgCond = state.result?.image_condition
  const procTime = state.result?.processing_time_ms
  const prov = state.result?.model_provenance

  return (
    <>
      <PageHeader km="05" eyebrow="Camera evidence" title="AI Road Inspection">
        Upload a road photo for pothole inspection or nighttime road-user &amp; hazard detection with OpenCV visibility screening.
      </PageHeader>

      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Inspection mode">
        {[
          ['pothole', 'Pothole & Visibility'],
          ['night', 'Nighttime Hazard Detection'],
        ].map(([k, label]) => (
          <button
            key={k}
            type="button"
            aria-pressed={mode === k}
            onClick={() => {
              setMode(k)
              setState({ loading: false, error: null, result: null })
            }}
            className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
              mode === k ? 'border-hivis bg-hivis text-hivis-ink' : 'border-seam-2 text-paint-2 hover:text-paint'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          {!preview ? (
            <Dropzone onFile={pick} />
          ) : (
            <Panel bodyClass="p-3 sm:p-4">
              <div className="relative overflow-hidden rounded-[10px] bg-night">
                <img src={preview} alt="Uploaded road" className="block h-auto w-full" />
                {visible.map((h, i) => (
                  <div key={i} className="absolute rounded-[3px] border-2 border-hivis shadow-[0_0_0_1px_#08090b]" style={boxStyle(h.bbox_norm)}>
                    <span className="absolute -top-6 left-[-2px] whitespace-nowrap rounded-[3px] bg-hivis px-1.5 py-0.5 font-mono text-[10px] font-semibold text-hivis-ink">
                      {humanize(h.label)} {Math.round((h.confidence ?? 0) * 100)}%
                    </span>
                  </div>
                ))}
                {state.loading ? (
                  <div className="absolute inset-0 grid place-items-center bg-night/60 backdrop-blur-[2px]">
                    <Loading label="Running detection" compact />
                  </div>
                ) : null}
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="truncate font-mono text-xs text-paint-3">{file?.name} · {fmtNum((file?.size || 0) / 1024, 0)} KB</p>
                <button type="button" className="btn-quiet text-xs" onClick={() => { setFile(null); setPreview(null); setState({ loading: false, error: null, result: null }) }}>
                  <Icon name="close" size={14} /> Remove
                </button>
              </div>
            </Panel>
          )}
          {fileError ? <p className="text-sm text-risk-critical" role="alert">{fileError}</p> : null}

          <Panel eyebrow="Optional" title="Where was it taken?" delay={60}>
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                ['lat', 'Latitude', 'e.g. 12.1452'],
                ['lon', 'Longitude', 'e.g. 79.1234'],
                ['er_id', 'Road ID (ER_ID)', 'e.g. 1845258'],
              ].map(([k, label, ph]) => (
                <label key={k} className="block">
                  <span className="eyebrow mb-1 block">{label}</span>
                  <input className="field font-mono" inputMode="decimal" placeholder={ph} value={meta[k]} onChange={(e) => setMeta((m) => ({ ...m, [k]: e.target.value.replace(k === 'er_id' ? /\D/g : /[^\d.-]/g, '') }))} />
                </label>
              ))}
            </div>
            <button type="button" className="btn-primary mt-4 w-full sm:w-auto" onClick={analyze} disabled={!file || state.loading}>
              <Icon name="inspect" size={16} /> {state.loading ? 'Analysing…' : 'Analyse image'}
            </button>
          </Panel>
        </div>

        <div className="space-y-4 lg:col-span-5">
          {state.error ? (
            <>
              <div className="panel">
                <ErrorState
                  error={state.error}
                  onRetry={analyze}
                  title={state.error.isUnavailable && state.error.code !== 'NETWORK_ERROR' ? 'Pothole detection not available yet' : undefined}
                />
              </div>
              {partialVisibility ? <Visibility result={partialVisibility} /> : null}
            </>
          ) : state.result ? (
            <>
              <Detections hazards={hazards} threshold={threshold} setThreshold={setThreshold} />
              {imgCond ? (
                <Panel eyebrow="Image condition" title={humanize(imgCond.visibility_tier)} delay={100}>
                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <div>
                      <p className="eyebrow text-[10px]">Lighting</p>
                      <p className="mt-0.5 font-semibold">{humanize(imgCond.lighting)}{imgCond.is_low_light_proxy ? ' (low-light proxy)' : ''}</p>
                    </div>
                    <div>
                      <p className="eyebrow text-[10px]">Low-visibility score</p>
                      <p className="num mt-0.5 font-mono font-semibold">{fmtNum(imgCond.low_visibility_score, 2)}</p>
                    </div>
                    <div>
                      <p className="eyebrow text-[10px]">Luminance</p>
                      <p className="num mt-0.5 font-mono">{fmtNum(imgCond.mean_luminance, 1)} / 255</p>
                    </div>
                    <div>
                      <p className="eyebrow text-[10px]">Processing time</p>
                      <p className="num mt-0.5 font-mono">{procTime ? `${fmtNum(procTime.total_ms, 1)} ms` : '—'}</p>
                    </div>
                  </div>
                  <p className="mt-3 text-[11px] text-paint-3">{imgCond.disclaimer}</p>
                </Panel>
              ) : (
                <Visibility result={state.result} />
              )}
              {prov ? (
                <p className="px-1 font-mono text-[11px] text-paint-3">
                  Model: {prov.model_name} ({prov.device}) · trained_on_acdc={String(prov.trained_on_acdc)} · pothole={prov.pothole_model_status}
                </p>
              ) : state.result.model ? (
                <p className="px-1 font-mono text-[11px] text-paint-3">Model: {typeof state.result.model === 'string' ? state.result.model : JSON.stringify(state.result.model)}</p>
              ) : null}
            </>
          ) : (
            <Panel eyebrow="Model output" title="Detections">
              <Empty title={file ? 'Ready to analyse' : 'No image yet'} icon="inspect">
                {file ? 'Press Analyse image to send it to the vision service.' : 'Upload a photo to see what the model finds, with its confidence for each detection.'}
              </Empty>
            </Panel>
          )}
        </div>
      </div>
    </>
  )
}
