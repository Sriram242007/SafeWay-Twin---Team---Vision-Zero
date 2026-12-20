import Icon from '../components/Icon.jsx'
import { PageHeader, Panel } from '../components/Layout.jsx'
import { useDrive } from './useDrive.js'

const KINDS = [
  ['curve', 'Sharp curves ahead'],
  ['speed', 'Driving too fast'],
  ['school', 'School zones'],
  ['report', 'Hazards reported by drivers'],
]

function Slider({ label, value, min, max, step, onChange, show }) {
  return (
    <label className="block">
      <span className="flex justify-between text-sm"><span>{label}</span><span className="num font-mono">{show}</span></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="mt-2 w-full accent-[#d4ff3a]" />
    </label>
  )
}

export default function DriveSettings() {
  const { voice } = useDrive()
  const { settings, update, supported } = voice
  return (
    <>
      <PageHeader km="04" eyebrow="Driver safety interface" title="Voice settings">Saved on this device.</PageHeader>
      <Panel className="max-w-xl" bodyClass="space-y-5 p-5">
        {!supported ? <p className="text-sm text-danger" role="alert">This browser cannot speak. Warnings still show on screen.</p> : null}
        <button type="button" className={`w-full ${settings.enabled ? 'btn-primary' : 'btn-ghost'}`} aria-pressed={settings.enabled} disabled={!supported} onClick={voice.toggle}>
          <Icon name={settings.enabled ? 'volume' : 'mute'} size={18} /> Voice warnings {settings.enabled ? 'on' : 'off'}
        </button>
        <fieldset className="space-y-2">
          <legend className="eyebrow mb-2">Speak these</legend>
          {KINDS.map(([key, label]) => (
            <label key={key} className="flex min-h-11 items-center gap-3">
              <input type="checkbox" className="h-5 w-5 accent-[#d4ff3a]" checked={settings.kinds[key]} onChange={(e) => update({ kinds: { ...settings.kinds, [key]: e.target.checked } })} />
              {label}
            </label>
          ))}
        </fieldset>
        <Slider label="Speaking speed" min={0.7} max={1.4} step={0.1} value={settings.rate} show={`${settings.rate.toFixed(1)}×`} onChange={(rate) => update({ rate })} />
        <Slider label="Volume" min={0.2} max={1} step={0.1} value={settings.volume} show={`${Math.round(settings.volume * 100)}%`} onChange={(volume) => update({ volume })} />
        <button type="button" className="btn-ghost w-full" disabled={!supported} onClick={() => voice.speak('Sharp curve in 200 metres. Slow to 30.')}>
          <Icon name="play" size={16} /> Play a sample
        </button>
      </Panel>
    </>
  )
}
