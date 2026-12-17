import { useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { useAuth } from '../auth/useAuth.js'
import Icon from '../components/Icon.jsx'
import { PageHeader, Panel } from '../components/Layout.jsx'

export default function Login() {
  const { status, signIn } = useAuth()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [form, setForm] = useState({ busy: false, error: '' })
  const from = location.state?.from || '/'

  if (status === 'official') return <Navigate to={from} replace />

  const submit = async (e) => {
    e.preventDefault()
    setForm({ busy: true, error: '' })
    try {
      await signIn(username.trim(), password)
    } catch (error) {
      setForm({ busy: false, error: error.message })
    }
  }

  return (
    <>
      <PageHeader km="00" eyebrow="Choose your lane" title="Who's on the road?">
        Drivers get safety warnings straight away. Road authority officials sign in to see and plan the network.
      </PageHeader>

      <div className="grid items-stretch gap-4 lg:grid-cols-2">
        <Panel eyebrow="Driver" title="Just drive">
          <p className="text-paint-2">
            Speed warnings, hazards ahead and voice alerts for the road you are on. No account, no password.
          </p>
          <Link to="/drive" className="btn-primary mt-6 w-full">
            <Icon name="drive" size={18} /> Start driving
          </Link>
        </Panel>

        <Panel eyebrow="Road authority" title="Official sign-in" delay={80}>
          <form onSubmit={submit} className="space-y-3">
            <label className="block">
              <span className="eyebrow">Username</span>
              <input
                className="field mt-1 w-full"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                maxLength={64}
              />
            </label>
            <label className="block">
              <span className="eyebrow">Password</span>
              <input
                className="field mt-1 w-full"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                maxLength={128}
              />
            </label>
            {form.error ? (
              <p role="alert" className="text-sm text-risk-critical">
                {form.error}
              </p>
            ) : null}
            <button type="submit" className="btn-ghost w-full" disabled={form.busy}>
              <Icon name="arrow" size={16} /> {form.busy ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
          <p className="mt-3 text-xs text-paint-3">Accounts are created by your system administrator.</p>
        </Panel>
      </div>
    </>
  )
}
