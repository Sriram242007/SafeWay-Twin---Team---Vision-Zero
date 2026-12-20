import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client.js'
import { PageHeader, Panel } from '../components/Layout.jsx'
import { PhotoButton } from '../components/Photo.jsx'
import { RiskBadge } from '../components/Risk.jsx'
import { AsyncBlock, Empty } from '../components/States.jsx'
import { useApi } from '../hooks/useApi.js'
import { photoProblem } from '../lib/assessment.js'
import { fmtWhen, fmtINR, fmtPct, humanize } from '../lib/format.js'

const CATEGORIES = [
  'signage_improvements',
  'reflective_road_studs',
  'lighting_assessment',
  'shoulder_improvement_assessment',
  'junction_and_curve_safety_review',
  'speed_management_measures',
  'surface_damage_repair_assessment',
]
const STATUS = { planned: 'Planned', in_progress: 'In progress', completed: 'Completed', verified: 'Verified' }
const NEXT = {
  planned: [['in_progress', 'Start work']],
  in_progress: [['completed', 'Mark completed'], ['planned', 'Back to planned']],
  completed: [['in_progress', 'Reopen']],
  verified: [],
}
const OUTCOMES = [['worked', 'Worked'], ['partly_worked', 'Partly worked'], ['not_worked', 'Did not work']]

const readingText = (r) => {
  const part = (finding, word) => (finding.status === 'checked' ? `${finding.count} ${word}` : `${word} not checked`)
  return `${part(r.potholes, 'potholes')}, ${part(r.road_users, 'road users')}, visibility ${r.low_light.visibility_tier}`
}
const speedText = (p) => (p.over_advisory_share == null ? `${p.readings} readings, too few to compare` : `${fmtPct(p.over_advisory_share, 1)} over advised in ${p.readings} readings`)

function VerifyForm({ onVerify, busy }) {
  const [outcome, setOutcome] = useState('worked')
  const [note, setNote] = useState('')
  return (
    <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); onVerify({ outcome, note: note.trim() }) }}>
      <label className="block">
        <span className="eyebrow mb-1 block">Your verdict after visiting</span>
        <select className="field" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
          {OUTCOMES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <label className="block">
        <span className="eyebrow mb-1 block">What you saw (at least 10 characters)</span>
        <textarea className="field" rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <button type="submit" className="btn-primary" disabled={busy || note.trim().length < 10}>Record verdict</button>
    </form>
  )
}

function Item({ item, reload }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const run = async (action) => {
    setBusy(true)
    setError(null)
    try {
      await action()
      reload()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const upload = (stage) => (file) => {
    const problem = photoProblem(file)
    if (problem) return setError(problem)
    return run(() => api.addImprovementPhoto(item.improvement_id, stage, file))
  }
  const c = item.comparison
  const hasAfter = item.evidence.some((e) => e.stage === 'after')

  return (
    <li className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="display text-xl font-bold">{humanize(item.category)}</h2>
          <p className="text-sm text-paint-2">
            <Link to={`/passport/${item.er_id}`} className="text-hivis hover:underline">{item.road_name || `ER ${item.er_id}`}</Link>
            {item.planned_cost_inr != null ? ` · ${fmtINR(item.planned_cost_inr)}` : ''}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <RiskBadge tier={item.risk_tier} />
          <span className="rounded-full border border-seam-2 px-3 py-1 text-xs font-semibold">{STATUS[item.status]}</span>
        </div>
      </div>
      {item.note ? <p className="mt-2 text-sm">{item.note}</p> : null}

      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
        <div className="rounded-[10px] border border-seam bg-night/40 p-3">
          <dt className="eyebrow">Before completion</dt>
          <dd>{c.reports_before} driver reports</dd>
          <dd className="text-paint-2">GPS speeds: {speedText(c.speed_before)}</dd>
        </div>
        <div className="rounded-[10px] border border-seam bg-night/40 p-3">
          <dt className="eyebrow">After completion</dt>
          <dd>{item.completed_at ? `${c.reports_after} driver reports` : 'Work not completed yet'}</dd>
          {item.completed_at ? <dd className="text-paint-2">GPS speeds: {speedText(c.speed_after)}</dd> : null}
        </div>
      </dl>

      {item.evidence.length ? (
        <ul className="mt-3 space-y-1 text-sm">
          {item.evidence.map((e) => (
            <li key={e.evidence_id}><b>{humanize(e.stage)} photo</b> ({fmtWhen(e.added_at)}): {readingText(e.readings)}</li>
          ))}
        </ul>
      ) : null}

      {item.outcome ? (
        <p className="mt-3 text-sm">
          <b>{OUTCOMES.find(([v]) => v === item.outcome)?.[1]}</b>, verified by {item.verified_by} on {fmtWhen(item.verified_at)}: {item.verification_note}
        </p>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          {NEXT[item.status].map(([status, label]) => (
            <button key={status} type="button" className="btn-ghost text-xs" disabled={busy} onClick={() => run(() => api.setImprovementStatus(item.improvement_id, status))}>{label}</button>
          ))}
          {item.status !== 'completed' ? <PhotoButton disabled={busy} onFile={upload('before')}>Add before photo</PhotoButton> : null}
          {item.status === 'completed' ? <PhotoButton disabled={busy} onFile={upload('after')}>Add after photo</PhotoButton> : null}
          {item.status === 'planned' ? (
            <button type="button" className="btn-quiet text-xs" disabled={busy} onClick={() => window.confirm('Remove this planned work and its photos readings?') && run(() => api.deleteImprovement(item.improvement_id))}>Remove</button>
          ) : null}
        </div>
      )}
      {item.status === 'completed' ? (
        hasAfter ? <VerifyForm busy={busy} onVerify={(body) => run(() => api.verifyImprovement(item.improvement_id, body))} /> : <p className="mt-2 text-sm text-paint-2">Add an after photo to record a verdict.</p>
      ) : null}
      {busy ? <p className="mt-2 text-sm text-paint-2" role="status">Working…</p> : null}
      {error ? <p className="mt-2 text-sm text-danger" role="alert">{error}</p> : null}
    </li>
  )
}

export default function Improvements() {
  const [params] = useSearchParams()
  const state = useApi((signal) => api.improvements({}, { signal }), [])
  const [form, setForm] = useState({ er_id: params.get('er_id') || '', category: CATEGORIES[0], note: '', cost: '' })
  const [save, setSave] = useState({ busy: false, error: null })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const create = async (e) => {
    e.preventDefault()
    setSave({ busy: true, error: null })
    try {
      await api.createImprovement({
        er_id: Number(form.er_id),
        category: form.category,
        note: form.note.trim() || undefined,
        planned_cost_inr: form.cost === '' ? undefined : Number(form.cost),
      })
      setForm((f) => ({ ...f, er_id: '', note: '', cost: '' }))
      setSave({ busy: false, error: null })
      state.reload()
    } catch (error) {
      setSave({ busy: false, error: error.message })
    }
  }

  return (
    <>
      <PageHeader km="09" eyebrow="Plan to site visit" title="Improvement tracker">Follow a repair from plan to site visit. Numbers here are counts, not a crash forecast.</PageHeader>
      <Panel title="Track a treatment" className="mb-4">
        <form onSubmit={create} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block">
            <span className="eyebrow mb-1 block">Road ID (ER_ID)</span>
            <input className="field font-mono" inputMode="numeric" required value={form.er_id} onChange={(e) => setForm((f) => ({ ...f, er_id: e.target.value.replace(/\D/g, '') }))} />
          </label>
          <label className="block">
            <span className="eyebrow mb-1 block">Treatment</span>
            <select className="field" value={form.category} onChange={set('category')}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="eyebrow mb-1 block">Planned cost, ₹ (optional)</span>
            <input className="field" type="number" min="0" value={form.cost} onChange={set('cost')} />
          </label>
          <label className="block">
            <span className="eyebrow mb-1 block">Note (optional)</span>
            <input className="field" maxLength={1000} value={form.note} onChange={set('note')} />
          </label>
          <button type="submit" className="btn-primary sm:w-fit" disabled={save.busy || !form.er_id}>{save.busy ? 'Adding…' : 'Add to tracker'}</button>
        </form>
        {save.error ? <p className="mt-2 text-sm text-danger" role="alert">{save.error}</p> : null}
      </Panel>
      <AsyncBlock state={state} isEmpty={(d) => !d.items.length} empty={<div className="panel"><Empty title="Nothing tracked yet" icon="info">Add a treatment above.</Empty></div>}>
        {(data) => <ul className="space-y-4">{data.items.map((item) => <Item key={item.improvement_id} item={item} reload={state.reload} />)}</ul>}
      </AsyncBlock>
    </>
  )
}
