import { useState } from 'react'
import { api } from '../api/client.js'
import Icon from '../components/Icon.jsx'
import { PageHeader, Panel } from '../components/Layout.jsx'
import { ErrorState } from '../components/States.jsx'
import { REPORT_TYPES } from '../lib/risk.js'
import { useDrive } from './useDrive.js'

export default function DriveReport() {
  const { position, erId, mode } = useDrive()
  const [type, setType] = useState('pothole')
  const [note, setNote] = useState('')
  const [here, setHere] = useState({ position: null, error: null, asking: false })
  const [state, setState] = useState({ sending: false, error: null, done: null })

  // A drive in progress already knows where we are; otherwise ask for the location once.
  const simulated = mode === 'sim' && !!position
  const where = position || here.position
  const locate = () => {
    if (!('geolocation' in navigator)) return setHere({ position: null, error: 'This browser has no location access.', asking: false })
    setHere({ position: null, error: null, asking: true })
    navigator.geolocation.getCurrentPosition(
      (p) => setHere({ position: { lat: p.coords.latitude, lon: p.coords.longitude }, error: null, asking: false }),
      () => setHere({ position: null, error: 'Your location is unavailable. Allow location access and try again.', asking: false }),
      { enableHighAccuracy: true, timeout: 15000 },
    )
  }

  const submit = async (e) => {
    e.preventDefault()
    if (!where) return
    setState({ sending: true, error: null, done: null })
    try {
      const done = await api.reportHazard({
        hazard_type: type,
        lat: where.lat,
        lon: where.lon,
        er_id: (position ? erId : null) ?? undefined,
        description: note.trim() || undefined,
        source: simulated ? 'driver_app_simulated' : 'driver_app',
        reported_at: new Date().toISOString(),
      })
      setState({ sending: false, error: null, done })
      setNote('')
    } catch (error) {
      setState({ sending: false, error, done: null })
    }
  }

  return (
    <>
      <PageHeader km="04" eyebrow="Driver safety interface" title="Report a hazard">Stop safely before you type. Officials see reports as unverified until they check.</PageHeader>
      <Panel className="max-w-xl" bodyClass="p-5">
        <form onSubmit={submit} className="space-y-4">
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
          {where ? (
            <p className="num font-mono text-xs text-paint-3">
              {where.lat.toFixed(5)}, {where.lon.toFixed(5)}{position && erId ? ` · road ${erId}` : ''}{simulated ? ' · simulated position' : ''}
            </p>
          ) : (
            <button type="button" className="btn-ghost w-full" onClick={locate} disabled={here.asking}>
              <Icon name="gps" size={16} /> {here.asking ? 'Finding you…' : 'Use my location'}
            </button>
          )}
          {here.error ? <p className="text-sm text-danger" role="alert">{here.error}</p> : null}
          <button type="submit" className="btn-primary w-full" disabled={!where || state.sending}>
            <Icon name="flag" size={16} /> {state.sending ? 'Sending…' : 'Send report'}
          </button>
          {state.done ? <p className="flex items-center gap-2 text-sm text-hivis" role="status"><Icon name="check" size={16} /> Report received{state.done.report_id ? ` (#${state.done.report_id})` : ''}.</p> : null}
          {state.error ? <ErrorState error={state.error} compact /> : null}
        </form>
      </Panel>
    </>
  )
}
