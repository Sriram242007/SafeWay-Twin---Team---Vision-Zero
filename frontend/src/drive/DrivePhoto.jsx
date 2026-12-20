import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client.js'
import { PageHeader, Panel } from '../components/Layout.jsx'
import { AnnotatedPhoto, Dropzone, GroupKey, PhotoCaption } from '../components/Photo.jsx'
import PhotoFindings from '../components/PhotoFindings.jsx'
import { ErrorState } from '../components/States.jsx'
import { usePhoto } from '../hooks/usePhoto.js'
import { checkHazards } from '../lib/assessment.js'
import { nightOf } from '../lib/risk.js'
import { useDrive } from './useDrive.js'

const IDLE = { loading: false, error: null, check: null }

export default function DrivePhoto() {
  const { erId, weather, setWeather } = useDrive()
  const photo = usePhoto()
  const [state, setState] = useState(IDLE)
  const controller = useRef(null)
  useEffect(() => () => controller.current?.abort(), [])

  const run = async (file) => {
    controller.current?.abort()
    const c = new AbortController()
    controller.current = c
    setState({ ...IDLE, loading: true })
    try {
      const check = await api.photoCheck('driver', file, { er_id: erId ?? undefined }, { signal: c.signal })
      if (!c.signal.aborted) setState({ ...IDLE, check })
    } catch (error) {
      if (!c.signal.aborted) setState({ ...IDLE, error })
    }
  }
  const pick = (file) => {
    controller.current?.abort()
    setState(IDLE)
    if (photo.pick(file)) run(file)
  }
  const clear = () => {
    controller.current?.abort()
    photo.clear()
    setState(IDLE)
  }

  const { check } = state
  const hazards = checkHazards(check)
  const dark = check && (check.day_night.label === 'night' || check.low_light.screening_status === 'likely_nighttime_or_low_light')
  return (
    <>
      <PageHeader km="04" eyebrow="Driver safety interface" title="Check a road photo">Use this when you are parked. The photo is checked and not stored.</PageHeader>
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          {photo.url ? (
            <Panel bodyClass="p-3 sm:p-4">
              <AnnotatedPhoto src={photo.url} hazards={hazards} loading={state.loading} alt="Your road photo" />
              <PhotoCaption file={photo.file} onRemove={clear} />
              <GroupKey hazards={hazards} />
            </Panel>
          ) : (
            <Dropzone onFile={pick} title="Add a road photo" />
          )}
          {photo.problem ? <p className="text-sm text-danger" role="alert">{photo.problem}</p> : null}
        </div>
        <div className="space-y-4 lg:col-span-5" aria-live="polite">
          {state.error ? <div className="panel"><ErrorState error={state.error} onRetry={() => run(photo.file)} /></div> : null}
          {check ? (
            <>
              <PhotoFindings check={check} />
              {dark && !weather.startsWith('night') ? (
                <button type="button" className="btn-primary w-full" onClick={() => setWeather(nightOf(weather))}>This looks dark: use night speed advice</button>
              ) : null}
            </>
          ) : !state.error ? (
            <p className="panel p-5 text-sm text-paint-2">
              {state.loading ? 'The models are reading your photo…' : `Results appear here.${erId ? ` The photo will be linked to road ${erId}.` : ''}`}
            </p>
          ) : null}
        </div>
      </div>
    </>
  )
}
