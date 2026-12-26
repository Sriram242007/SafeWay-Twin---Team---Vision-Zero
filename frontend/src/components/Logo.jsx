import { useId } from 'react'

/** Blackspot Zero mark: a map pin made from one road, with a zero at its centre. Same artwork as public/favicon.svg. */
export default function Logo({ size = 40, className = '' }) {
  const id = `bz${useId().replace(/\W/g, '')}`
  return (
    <svg height={size} width={(size * 52) / 61} viewBox="6 2 52 61" className={`shrink-0 ${className}`} aria-hidden="true">
    <defs>
        <clipPath id={`${id}c`}><path d="M30.56 60.28C25.16 53.08 11.2 41.6 11.2 25.2A20.8 21.8 0 0 1 52.8 25.2C52.8 41.6 38.84 53.08 33.44 60.28A1.8 1.8 0 0 1 30.56 60.28Z"/></clipPath>
        <linearGradient id={`${id}l`} gradientUnits="userSpaceOnUse" x1="32" y1="17" x2="17" y2="50"><stop stopColor="#D0FA38"/><stop offset=".42" stopColor="#46D860"/><stop offset="1" stopColor="#0A8A55"/></linearGradient>
        <linearGradient id={`${id}r`} gradientUnits="userSpaceOnUse" x1="32" y1="17" x2="32" y2="60"><stop stopColor="#D0FA38"/><stop offset=".3" stopColor="#DCFF52"/><stop offset="1" stopColor="#A2EB1B"/></linearGradient>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64"><path fill="#fff" d="M0 0H64V64H0Z"/><path d="M46.6 25.2C46.6 36.4 37 42 28 60" fill="none" stroke="#000" strokeWidth="15.4"/></mask>
        <mask id={`${id}d`} maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64"><path fill="#fff" d="M0 0H64V64H0Z"/><g fill="none"><path d="M17.75 22A14.6 15.6 0 0 1 46.6 25.2C46.6 36.4 37 42 28 60" stroke="#000" strokeWidth="2.1" strokeDasharray="4.3 3.74 4.3 3.74 4.3 3.74 4.3 3.74 4.3 3.74 4.3 3.74 4.3 3.74 4.3 3.74 4.3 3.74 4.3 99"/></g></mask>
      </defs>
      <g clipPath={`url(#${id}c)`} fill="none" strokeWidth="12.4"><g mask={`url(#${id}d)`}><g mask={`url(#${id}m)`}><path fill={`url(#${id}l)`} stroke="none" d="M17.4 25.2C17.4 36.4 27 42 36 60L0 64V25.2Z"/><path stroke={`url(#${id}l)`} d="M34.92 9.92A14.6 15.6 0 0 0 17.4 25.2C17.4 36.4 27 42 36 60"/></g><path fill={`url(#${id}r)`} stroke="none" d="M46.6 25.2C46.6 36.4 37 42 28 60L64 64V25.2Z"/><path stroke={`url(#${id}r)`} d="M32 9.6A14.6 15.6 0 0 1 46.6 25.2C46.6 36.4 37 42 28 60"/></g></g>
    </svg>
  )
}
