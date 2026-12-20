import { Link } from 'react-router'
import Icon from '../components/Icon.jsx'
import { PageHeader } from '../components/Layout.jsx'
import { DRIVER_NAV } from '../components/nav.js'

const TEXT = {
  '/drive/live': 'Use your location or replay a real road, with warnings before curves.',
  '/drive/photo': 'Find potholes and road users, and check weather and light.',
  '/drive/report': 'Tell other drivers and officials what you saw.',
  '/drive/settings': 'Choose what is spoken, how fast and how loud.',
}

export default function DriveHome() {
  return (
    <>
      <PageHeader km="04" eyebrow="Driver safety interface" title="Drive with warnings">No sign-in needed. Set your phone in a holder before you start.</PageHeader>
      <ul className="grid gap-4 sm:grid-cols-2">
        {DRIVER_NAV.filter((i) => TEXT[i.to]).map((item) => (
          <li key={item.to}>
            <Link to={item.to} className="panel flex h-full items-center gap-4 p-5 transition hover:border-hivis">
              <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-sign text-paint">
                <Icon name={item.icon} size={22} />
              </span>
              <span className="min-w-0">
                <span className="display block text-xl font-bold">{item.label}</span>
                <span className="block text-sm text-paint-2">{TEXT[item.to]}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}
