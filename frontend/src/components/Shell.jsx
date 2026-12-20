import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router'
import { api } from '../api/client.js'
import { useAuth } from '../auth/useAuth.js'
import Icon from './Icon.jsx'
import { DRIVER_NAV, OFFICIAL_NAV } from './nav.js'

/** Polls /api/health every 30 s for the status lamp. */
function useHealth() {
  const [health, setHealth] = useState({ state: 'checking', error: null })
  useEffect(() => {
    let alive = true
    let controller
    const check = async () => {
      controller?.abort()
      controller = new AbortController()
      try {
        const data = await api.health({ signal: controller.signal, timeoutMs: 8000 })
        if (alive) setHealth({ state: data?.status === 'ok' ? 'online' : 'degraded', error: null })
      } catch (error) {
        if (alive && error?.name !== 'AbortError') setHealth({ state: 'offline', error })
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

const LAMP = {
  online: { color: 'var(--color-hivis)', label: 'Online' },
  degraded: { color: 'var(--color-risk-medium)', label: 'Degraded' },
  offline: { color: 'var(--color-risk-critical)', label: 'Server offline' },
  checking: { color: 'var(--color-paint-3)', label: 'Connecting' },
}

function StatusLamp({ health }) {
  const lamp = LAMP[health.state]
  return (
    <span className="inline-flex items-center gap-2 text-xs text-paint-2" title={health.error?.message || lamp.label}>
      <span className="h-2.5 w-2.5 rounded-full" style={{ background: lamp.color }} /> {lamp.label}
    </span>
  )
}

function Brand({ to }) {
  return (
    <Link to={to} className="flex items-center gap-3" aria-label="RoadGuard AI home">
      <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
        <path d="M16 1.5 28 6v10c0 7.2-5 12-12 14.5C9 28 4 23.2 4 16V6z" fill="#122035" stroke="#3ddc97" strokeWidth="2" />
        <path d="M16 8v4M16 15v4M16 22v3" stroke="#f1f5fa" strokeWidth="2.4" strokeLinecap="round" />
      </svg>
      <span className="leading-none">
        <span className="display block text-xl font-extrabold">RoadGuard AI</span>
        <span className="mt-1 block text-xs text-paint-2">Predict. Warn. Prevent.</span>
      </span>
    </Link>
  )
}

const rowClass = ({ isActive }) =>
  `flex items-center gap-3 rounded-[10px] px-3 py-2.5 text-[15px] font-semibold transition ${
    isActive ? 'bg-hivis text-hivis-ink' : 'text-paint-2 hover:bg-deck-2 hover:text-paint'
  }`

function NavRows({ items, onNavigate }) {
  return (
    <ul className="space-y-1">
      {items.map((item) => (
        <li key={item.to}>
          <NavLink to={item.to} end={item.end} className={rowClass} onClick={onNavigate}>
            <Icon name={item.icon} size={18} /> {item.label}
          </NavLink>
        </li>
      ))}
    </ul>
  )
}

const DRIVER_ENTRY = { to: '/drive', label: 'Driver app', icon: 'drive' }

function Account() {
  const { status, user, signOut } = useAuth()
  if (status !== 'official') {
    return <Link to="/login" className="btn-ghost w-full text-xs"><Icon name="arrow" size={15} /> Official sign-in</Link>
  }
  return (
    <div className="flex min-w-0 items-center justify-between gap-2">
      <span className="truncate text-sm font-semibold">{user.username}</span>
      <button type="button" className="btn-quiet shrink-0 text-xs" onClick={signOut}>Sign out</button>
    </div>
  )
}

const tabClass = (active) =>
  `flex w-full flex-col items-center gap-1 py-2.5 text-[11px] font-semibold ${active ? 'text-hivis' : 'text-paint-2'}`

/** The pages that don't fit in the phone's bottom bar. A native dialog handles focus and Escape. */
function MoreSheet({ items }) {
  const dialog = useRef(null)
  const { pathname } = useLocation()
  const close = () => dialog.current?.close()
  const active = items.some((i) => pathname.startsWith(i.to))
  return (
    <>
      <button type="button" className={tabClass(active)} aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
        <Icon name="more" size={20} /> More
      </button>
      <dialog
        ref={dialog}
        aria-label="More pages"
        onClick={(e) => e.target === dialog.current && close()}
        className="fixed inset-x-0 bottom-0 top-auto m-0 w-full max-w-none rounded-t-[18px] border-t border-seam bg-deck text-paint backdrop:bg-night/70"
      >
        <div className="p-4 pb-8">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="display text-lg font-bold">More pages</h2>
            <button type="button" className="btn-quiet" onClick={close} aria-label="Close"><Icon name="close" size={18} /></button>
          </div>
          <NavRows items={items} onNavigate={close} />
          <div className="mt-4 border-t border-seam pt-4"><Account /></div>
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
      className="fixed inset-x-0 bottom-0 z-[1100] border-t border-seam bg-night lg:hidden"
      style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
    >
      <ul className="grid auto-cols-fr grid-flow-col">
        {tabs.map((item) => (
          <li key={item.to}>
            <NavLink to={item.to} end={item.end} className={({ isActive }) => tabClass(isActive)}>
              <Icon name={item.icon} size={20} /> {item.short}
            </NavLink>
          </li>
        ))}
        {driverSide ? null : <li><MoreSheet items={[...OFFICIAL_NAV.filter((i) => !i.tab), DRIVER_ENTRY]} /></li>}
      </ul>
    </nav>
  )
}

export default function Shell({ children }) {
  const health = useHealth()
  const { status } = useAuth()
  const { pathname } = useLocation()
  const official = status === 'official'
  const driverSide = !official || pathname.startsWith('/drive')
  const fullBleed = pathname.startsWith('/map')

  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [pathname])

  return (
    <div className="atmosphere min-h-dvh lg:grid lg:grid-cols-[248px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[2000] focus:rounded focus:bg-hivis focus:px-3 focus:py-2 focus:text-hivis-ink">
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-dvh flex-col overflow-y-auto border-r border-seam bg-night/60 px-4 py-6 lg:flex">
        <div className="px-2"><Brand to={official ? '/' : '/login'} /></div>
        <nav aria-label="Main" className="my-8">
          <NavRows items={official ? [...OFFICIAL_NAV, DRIVER_ENTRY] : [DRIVER_ENTRY]} />
        </nav>
        <div className="mt-auto space-y-3 border-t border-seam px-2 pt-4">
          <StatusLamp health={health} />
          <Account />
        </div>
      </aside>

      <div className="min-w-0">
        <header className="sticky top-0 z-[1000] flex items-center justify-between gap-3 border-b border-seam bg-night px-4 py-3 lg:hidden">
          <Brand to={official ? '/' : '/login'} />
          <div className="flex items-center gap-2">
            {driverSide && pathname !== '/login' ? (
              <Link to={official ? '/' : '/login'} className="btn-quiet px-2 text-xs">{official ? 'Dashboard' : 'Officials'}</Link>
            ) : null}
            <span className="max-[400px]:sr-only"><StatusLamp health={health} /></span>
          </div>
        </header>

        <main
          id="main"
          tabIndex={-1}
          className={`focus:outline-none ${fullBleed ? 'pb-16 lg:pb-0' : 'mx-auto max-w-[1360px] px-4 pb-28 pt-6 sm:px-6 lg:px-10 lg:pb-14 lg:pt-9'}`}
        >
          {children}
        </main>
      </div>

      {pathname === '/login' ? null : <MobileNav driverSide={driverSide} />}
    </div>
  )
}
