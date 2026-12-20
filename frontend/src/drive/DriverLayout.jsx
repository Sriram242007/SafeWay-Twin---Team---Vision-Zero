import { NavLink, Outlet, useLocation } from 'react-router'
import Icon from '../components/Icon.jsx'
import { DRIVER_NAV } from '../components/nav.js'
import AlertBanner from './AlertBanner.jsx'
import DriveProvider from './DriveProvider.jsx'
import { useDrive } from './useDrive.js'

/** On the other driver pages a drive in progress stays in view, with its current alert. */
function DriveStrip() {
  const { running } = useDrive()
  const { pathname } = useLocation()
  if (!running || pathname === '/drive/live') return null
  return <div className="mb-4"><AlertBanner compact /></div>
}

export default function DriverLayout() {
  return (
    <DriveProvider>
      <nav aria-label="Driver pages" className="mb-6 hidden gap-1 lg:flex">
        {DRIVER_NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) =>
              `inline-flex items-center gap-2 rounded-full px-3.5 py-2 text-sm font-semibold transition ${isActive ? 'bg-paint text-night' : 'text-paint-2 hover:bg-deck-2 hover:text-paint'}`
            }
          >
            <Icon name={item.icon} size={16} /> {item.label}
          </NavLink>
        ))}
      </nav>
      <DriveStrip />
      <Outlet />
    </DriveProvider>
  )
}
