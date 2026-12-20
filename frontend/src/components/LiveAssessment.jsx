import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client.js'
import { assessPhoto } from '../api/photoAssessment.js'
import { usePhoto } from '../hooks/usePhoto.js'
import { conditionFields, conditionProblem, detectionList, EMPTY_CONDITIONS } from '../lib/assessment.js'
import { fmtNum } from '../lib/format.js'
import { DayNightReading, EvidenceGaps, ScoreBreakdown, ScoreStrip, WeatherReading } from './Assessment.jsx'
import HazardReports from './HazardReports.jsx'
import Icon from './Icon.jsx'
import { Panel } from './Layout.jsx'
import { AnnotatedPhoto, GroupKey, PhotoButton, PhotoCaption } from './Photo.jsx'
import { AsyncBlock, ErrorState } from './States.jsx'

function Choice({ label, value, onChange, options }) {
  return (
    <label className="block">
      <span className="eyebrow mb-1 block">{label}</span>
      <select className="field" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  )
}

function NumberField({ label, unit, ...props }) {
  return (
    <label className="block">
      <span className="eyebrow mb-1 block">{label}</span>
      <span className="relative block">
        <input className="field pr-14 font-mono" inputMode="decimal" {...props} />
        <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-paint-3">{unit}</span>
      </span>
    </label>
  )
}

/**
 * Score the road as it is right now: the fixed passport plus whatever the official adds
 * (a speed, the weather, day or night, one photo). `base` is the assessment with nothing added.
 */
export default function LiveAssessment({ road, base, live, onLive }) {
  const [form, setForm] = useState(EMPTY_CONDITIONS)
  const [run, setRun] = useState({ loading: false, error: null })
  const photo = usePhoto()
  const controller = useRef(null)
  useEffect(() => () => controller.current?.abort(), [])

  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }))
  const numeric = (key) => ({ value: form[key], onChange: (e) => set(key)(e.target.value.replace(/[^\d.]/g, '')) })
  const problem = conditionProblem(form, road.length_m)
  const touched = !!photo.file || Object.entries(form).some(([k, v]) => v !== EMPTY_CONDITIONS[k])
  const photoUsed = !!live && !!photo.file && live.file === photo.file

  const submit = async (e) => {
    e.preventDefault()
    if (problem || !touched) return
    controller.current?.abort()
    const c = new AbortController()
    controller.current = c
    setRun({ loading: true, error: null })
    const { file } = photo
    try {
      const fields = conditionFields(form)
      const result = file
        ? await assessPhoto(road.er_id, file, fields, { signal: c.signal })
        : { assessment: await api.roadAssessment(road.er_id, fields, { signal: c.signal }), hazards: [] }
      if (c.signal.aborted) return
      onLive({ ...result, file })
      setRun({ loading: false, error: null })
    } catch (error) {
      if (!c.signal.aborted) setRun({ loading: false, error })
    }
  }

  const reset = () => {
    controller.current?.abort()
    setForm(EMPTY_CONDITIONS)
    photo.clear()
    setRun({ loading: false, error: null })
    onLive(null)
  }

  return (
    <Panel
      className="lg:col-span-12"
      eyebrow="Five separate scores"
      title="Risk right now"
      delay={140}
      action={live || touched ? <button type="button" className="btn-quiet py-1.5 text-xs" onClick={reset}><Icon name="refresh" size={14} /> Start over</button> : null}
    >
      <div className="grid gap-6 lg:grid-cols-12">
        <form onSubmit={submit} className="space-y-4 lg:col-span-4">
          <p className="text-sm text-paint-2">Add what you know about the road today. Anything you leave out stays unknown; it never counts as safe.</p>
          <NumberField label="Observed speed" unit="km/h" placeholder="e.g. 60" {...numeric('speed')} />
          <div className="grid grid-cols-2 gap-3">
            <Choice label="Weather" value={form.weather} onChange={set('weather')} options={[['', photo.file ? 'From photo' : 'Not known'], ['clear', 'Clear'], ['rainy', 'Rain'], ['foggy', 'Fog']]} />
            <Choice label="Light" value={form.lighting} onChange={set('lighting')} options={[['', photo.file ? 'From photo' : 'Not known'], ['day', 'Day'], ['night', 'Night']]} />
          </div>
          <details className="rounded-[10px] border border-seam px-3 py-2.5">
            <summary className="cursor-pointer text-sm text-paint-2 hover:text-paint">Position and budget</summary>
            <div className="mt-3 space-y-3 pb-1">
              <div className="grid grid-cols-2 gap-3">
                <NumberField label="Along the road" unit="m" placeholder="Middle" {...numeric('chainage')} />
                <Choice label="Direction" value={form.direction} onChange={set('direction')} options={[['forward', 'Forward'], ['reverse', 'Reverse']]} />
              </div>
              <NumberField label="Budget for this road" unit="₹" placeholder="Any" {...numeric('budget')} />
            </div>
          </details>

          {photo.url ? (
            <div>
              <AnnotatedPhoto src={photo.url} hazards={photoUsed ? live.hazards : []} loading={run.loading} alt={`Photo of ${road.road_name || `ER ${road.er_id}`}`} />
              <PhotoCaption file={photo.file} onRemove={photo.clear} disabled={run.loading} />
              {photoUsed ? (
                <>
                  <p className="text-sm">{live.hazards.length ? `Seen: ${detectionList(live.hazards)}.` : 'No road users or potholes seen in this photo.'}</p>
                  <GroupKey hazards={live.hazards} />
                </>
              ) : null}
            </div>
          ) : (
            <PhotoButton className="btn-ghost w-full" onFile={photo.pick}>
              <Icon name="upload" size={16} /> Add a road photo
            </PhotoButton>
          )}
          {photo.problem ? <p className="text-sm text-danger" role="alert">{photo.problem}</p> : null}
          {problem ? <p className="text-sm text-danger" role="alert">{problem}</p> : null}
          <button type="submit" className="btn-primary w-full" disabled={run.loading || !!problem || !touched}>
            <Icon name="dashboard" size={16} /> {run.loading ? 'Scoring…' : 'Score these conditions'}
          </button>
          {live?.check?.road_users.status === 'unavailable' ? <p className="text-xs text-paint-2">The night road-user model isn't installed on this server, so only potholes were checked.</p> : null}
        </form>

        <div className="space-y-5 lg:col-span-8" aria-live="polite">
          {run.error ? <ErrorState error={run.error} compact /> : null}
          <AsyncBlock state={live ? { data: live.assessment } : base} compact loadingLabel="Scoring this road">
            {(a) => (
              <div className="space-y-5">
                <ScoreStrip assessment={a} />
                <p className="text-xs text-paint-2">Scores are engineering indices from 0 to 100, not chances of a crash. A photo never changes the road design score.</p>
                <details>
                  <summary className="cursor-pointer text-sm font-semibold text-paint-2 hover:text-paint">What makes up the road design score</summary>
                  {typeof a.road_risk_score.historical_passport_risk_score === 'number' ? (
                    <p className="mt-3 text-sm text-paint-2">
                      Worked out fresh from the four parts below, so it can differ a little from the {fmtNum(a.road_risk_score.historical_passport_risk_score, 1)} stored in the passport.
                    </p>
                  ) : null}
                  <div className="mt-3"><ScoreBreakdown road={a.road_risk_score} /></div>
                </details>
                <div className="grid gap-4 md:grid-cols-2">
                  <DayNightReading visibility={a.visibility_assessment} hadPhoto={!!live?.file} />
                  <WeatherReading weather={a.weather_assessment} />
                </div>
                <div className="grid gap-x-6 gap-y-5 md:grid-cols-2">
                  <EvidenceGaps actions={a.recommended_interventions?.missing_evidence_actions} />
                  <div>
                    <h3 className="display text-lg font-bold">Driver reports here</h3>
                    <HazardReports erId={road.er_id} limit={4} />
                  </div>
                </div>
              </div>
            )}
          </AsyncBlock>
        </div>
      </div>
    </Panel>
  )
}
