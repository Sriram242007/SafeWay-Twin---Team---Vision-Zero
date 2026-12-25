import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router'
import { api } from '../api/client.js'
import { REQUIRE_LOGIN, useAuth } from '../auth/useAuth.js'
import { fmtInt, fmtTime } from '../lib/format.js'
import Icon from './Icon.jsx'
import { DRIVER_NAV, OFFICIAL_NAV } from './nav.js'

const DRIVER_ENTRY = { to: '/drive', km: '04', label: 'Driver', short: 'Drive', icon: 'drive' }
const SIGN_IN = { to: '/login', km: '00', label: 'Official sign-in', short: 'Sign in', icon: 'arrow' }
const byKm = (a, b) => a.km.localeCompare(b.km)

/** Drivers see only their own pages and the way to sign in. */
function useNav() {
  const { status } = useAuth()
  return status === 'official' ? [...OFFICIAL_NAV, DRIVER_ENTRY].sort(byKm) : [DRIVER_ENTRY, SIGN_IN]
}

/** Polls /api/health every 30 s for the status lamp. */
function useHealth() {
  const [health, setHealth] = useState({ state: 'checking', data: null, error: null })
  useEffect(() => {
    let alive = true
    let controller
    const check = async () => {
      controller?.abort()
      controller = new AbortController()
      try {
        const data = await api.health({ signal: controller.signal, timeoutMs: 8000 })
        if (alive) setHealth({ state: data?.status === 'ok' ? 'online' : 'degraded', data, error: null })
      } catch (error) {
        if (alive && error?.name !== 'AbortError') setHealth({ state: 'offline', data: null, error })
      }
    }
    check()
    const id = setInterval(check, 30000)
    return () => {
      alive = false
      clearInterval(id)
      controller?.abort()
    }
  }, [])
  return health
}

function useClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

const LAMP = {
  online: { color: 'var(--color-hivis)', label: 'API online' },
  degraded: { color: 'var(--color-risk-medium)', label: 'API degraded' },
  offline: { color: 'var(--color-risk-critical)', label: 'API offline' },
  checking: { color: 'var(--color-paint-3)', label: 'Checking API' },
}

function StatusLamp({ health, compact = false }) {
  const lamp = LAMP[health.state]
  return (
    <span className="inline-flex items-center gap-2" title={health.error?.message || lamp.label}>
      <span className="relative grid h-2.5 w-2.5 place-items-center">
        <span className="absolute h-2.5 w-2.5 rounded-full" style={{ background: lamp.color }} />
        {health.state === 'online' ? (
          <span className="absolute h-2.5 w-2.5 rounded-full" style={{ background: lamp.color, animation: 'ping-ring 2s ease-out infinite' }} />
        ) : null}
      </span>
      <span className={`eyebrow ${compact ? '' : 'text-paint'}`}>{lamp.label}</span>
    </span>
  )
}

function Brand({ to }) {
  return (
    <NavLink to={to} className="group flex items-center gap-3" aria-label="SafeWay Twin home">
      <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill="#14171c" stroke="#353b45" />
        <path d="M10 29 14.6 3h2.8L22 29" fill="none" stroke="#353b45" strokeWidth="1.6" />
        <path d="M16 6v4M16 14v4M16 22v4" stroke="#D4FF3A" strokeWidth="2.4" strokeLinecap="round" />
      </svg>
      <span className="leading-none">
        <span className="display block text-[22px] font-black tracking-[0.04em]">SafeWay Twin</span>
        <span className="eyebrow mt-1 block text-[9px] text-paint-3">Road safety command · TN</span>
      </span>
    </NavLink>
  )
}

function RouteNav() {
  const items = useNav()
  return (
    <nav aria-label="Main" className="relative my-5">
      <div className="lane-line-v absolute bottom-6 left-[15px] top-6" aria-hidden="true" />
      <ul className="relative space-y-0.5">
        {items.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `group flex items-center gap-4 rounded-[10px] py-1.5 pr-1 transition ${
                  isActive ? 'text-paint' : 'text-paint-2 hover:text-paint'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span className="relative grid h-8 w-8 shrink-0 place-items-center">
                    {isActive ? (
                      <span className="absolute h-8 w-8 rounded-full bg-hivis/25" style={{ animation: 'ping-ring 2.4s ease-out infinite' }} />
                    ) : null}
                    <span
                      className={`relative grid h-8 w-8 place-items-center rounded-full border transition ${
                        isActive
                          ? 'border-hivis bg-hivis text-hivis-ink'
                          : 'border-seam-2 bg-asphalt text-paint-2 group-hover:border-paint-3'
                      }`}
                    >
                      <Icon name={item.icon} size={16} />
                    </span>
                  </span>
                  <span className="min-w-0">
                    <span className="block font-mono text-[9px] tracking-[0.2em] text-paint-3">KM {item.km}</span>
                    <span className="display block truncate text-[19px] font-bold leading-tight tracking-[0.03em]">{item.label}</span>
                  </span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

const tabClass = (active) =>
  `flex w-full flex-col items-center gap-1 py-2.5 font-mono text-[9px] uppercase tracking-[0.1em] ${active ? 'text-hivis' : 'text-paint-3'}`

/** The pages that don't fit in the phone's bottom bar. A native dialog handles focus and Escape. */
function MoreSheet({ items }) {
  const dialog = useRef(null)
  const { pathname } = useLocation()
  const close = () => dialog.current?.close()
  return (
    <>
      <button type="button" className={tabClass(items.some((i) => pathname.startsWith(i.to)))} aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
        <Icon name="more" size={20} /> More
      </button>
      <dialog
        ref={dialog}
        aria-label="More pages"
        onClick={(e) => e.target === dialog.current && close()}
        className="fixed inset-x-0 bottom-0 top-auto m-0 w-full max-w-none rounded-t-[14px] border-t border-seam bg-deck text-paint backdrop:bg-night/70"
      >
        <div className="p-4 pb-8">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="display text-xl font-bold">More pages</h2>
            <button type="button" className="btn-quiet" onClick={close} aria-label="Close"><Icon name="close" size={18} /></button>
          </div>
          <ul>
            {items.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} onClick={close} className="flex items-center gap-3 py-3">
                  <Icon name={item.icon} size={18} />
                  <span className="display text-lg font-bold">{item.label}</span>
                  <span className="ml-auto font-mono text-[10px] tracking-[0.2em] text-paint-3">KM {item.km}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      </dialog>
    </>
  )
}

/** Drivers, and officials who open the driver app, get its pages; other official pages get the official bar. */
function MobileNav({ driverSide }) {
  const tabs = driverSide ? DRIVER_NAV : OFFICIAL_NAV.filter((i) => i.tab)
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-[1100] border-t border-seam bg-night/95 backdrop-blur lg:hidden"
      style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
    >
      <ul className="grid auto-cols-fr grid-flow-col">
        {tabs.map((item) => (
          <li key={item.to}>
            <NavLink to={item.to} end={item.end} className={({ isActive }) => tabClass(isActive)}>
              <Icon name={item.icon} size={20} />
              {item.short}
            </NavLink>
          </li>
        ))}
        {driverSide ? null : <li><MoreSheet items={[DRIVER_ENTRY, ...OFFICIAL_NAV.filter((i) => !i.tab)].sort(byKm)} /></li>}
      </ul>
    </nav>
  )
}

function Account({ compact = false }) {
  const { status, user, signOut } = useAuth()
  if (!REQUIRE_LOGIN || status !== 'official') return null
  return (
    <span className="flex min-w-0 items-center justify-between gap-2">
      {compact ? null : <span className="truncate font-mono text-sm">{user.username}</span>}
      <button type="button" className="btn-quiet text-xs" onClick={signOut}>
        Sign out
      </button>
    </span>
  )
}

export default function Shell({ children }) {
  const health = useHealth()
  const now = useClock()
  const { pathname } = useLocation()
  const { status } = useAuth()
  const official = status === 'official'
  const driverSide = !official || pathname.startsWith('/drive')
  const home = official ? '/' : '/login'
  const fullBleed = pathname.startsWith('/map')

  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [pathname])

  return (
    <div className="atmosphere grain min-h-dvh lg:grid lg:grid-cols-[264px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[2000] focus:rounded focus:bg-hivis focus:px-3 focus:py-2 focus:text-hivis-ink">
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-seam bg-night/60 px-5 py-7 lg:flex lg:overflow-y-auto">
        <Brand to={home} />
        <RouteNav />
        <div className="mt-auto space-y-3 rounded-[12px] border border-seam bg-deck/70 p-4">
          <StatusLamp health={health} />
          <Account />
          <div className="flex items-end justify-between">
            <div>
              <p className="eyebrow text-[9px]">Passports</p>
              <p className="num font-mono text-sm">{health.data?.passports_loaded != null ? fmtInt(health.data.passports_loaded) : '—'}</p>
            </div>
            <div className="text-right">
              <p className="eyebrow text-[9px]">IST</p>
              <p className="num font-mono text-sm">{fmtTime(now, { seconds: true })}</p>
            </div>
          </div>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="sticky top-0 z-[1000] flex items-center justify-between border-b border-seam bg-night/85 px-4 py-3 backdrop-blur lg:hidden">
          <Brand to={home} />
          <div className="flex items-center gap-3">
            {driverSide && pathname !== '/login' ? <Link to={home} className="btn-quiet px-2 text-xs">{official ? 'Dashboard' : 'Officials'}</Link> : null}
            <Account compact />
            <StatusLamp health={health} compact />
          </div>
        </header>

        <main
          id="main"
          className={fullBleed ? 'pb-16 lg:pb-0' : 'mx-auto max-w-[1440px] px-4 pb-28 pt-6 sm:px-6 lg:px-10 lg:pb-14 lg:pt-10'}
        >
          {children}
        </main>
      </div>

      {pathname === '/login' ? null : <MobileNav driverSide={driverSide} />}
    </div>
  )
}
