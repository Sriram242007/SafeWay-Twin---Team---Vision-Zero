/** Every page in the menus. `short` is the phone label; `tab` puts an official page in the phone's bottom bar. */
export const OFFICIAL_NAV = [
  { to: '/', km: '01', label: 'Dashboard', short: 'Home', icon: 'dashboard', end: true, tab: true },
  { to: '/map', km: '02', label: 'Risk Map', short: 'Map', icon: 'map', tab: true },
  { to: '/passport', km: '03', label: 'Road Passport', short: 'Passport', icon: 'passport', tab: true },
  { to: '/inspect', km: '05', label: 'AI Inspection', short: 'Inspect', icon: 'inspect', tab: true },
  { to: '/speed', km: '07', label: 'Speed analytics', icon: 'speed' },
  { to: '/visibility', km: '08', label: 'Visibility analytics', icon: 'eye' },
  { to: '/plan', km: '06', label: 'Intervention Planner', icon: 'plan' },
  { to: '/verify', km: '09', label: 'Improvement tracker', icon: 'verify' },
]

export const DRIVER_NAV = [
  { to: '/drive', label: 'Home', short: 'Home', icon: 'home', end: true },
  { to: '/drive/live', label: 'Drive', short: 'Drive', icon: 'drive' },
  { to: '/drive/photo', label: 'Check a photo', short: 'Photo', icon: 'inspect' },
  { to: '/drive/report', label: 'Report a hazard', short: 'Report', icon: 'flag' },
  { to: '/drive/settings', label: 'Voice settings', short: 'Voice', icon: 'volume' },
]
