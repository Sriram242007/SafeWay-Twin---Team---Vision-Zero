/** Every page in the menus. `short` is the phone label; `tab` puts an official page in the phone's bottom bar. */
export const OFFICIAL_NAV = [
  { to: '/', label: 'Dashboard', short: 'Home', icon: 'dashboard', end: true, tab: true },
  { to: '/map', label: 'Risk map', short: 'Map', icon: 'map', tab: true },
  { to: '/passport', label: 'Road passports', short: 'Passport', icon: 'passport', tab: true },
  { to: '/inspect', label: 'AI inspection', short: 'Inspect', icon: 'inspect', tab: true },
  { to: '/speed', label: 'Speed analytics', icon: 'speed' },
  { to: '/visibility', label: 'Visibility analytics', icon: 'eye' },
  { to: '/plan', label: 'Intervention planner', icon: 'plan' },
  { to: '/verify', label: 'Improvement tracker', icon: 'verify' },
]

export const DRIVER_NAV = [
  { to: '/drive', label: 'Home', short: 'Home', icon: 'home', end: true },
  { to: '/drive/live', label: 'Drive', short: 'Drive', icon: 'drive' },
  { to: '/drive/photo', label: 'Check a photo', short: 'Photo', icon: 'inspect' },
  { to: '/drive/report', label: 'Report a hazard', short: 'Report', icon: 'flag' },
  { to: '/drive/settings', label: 'Voice settings', short: 'Voice', icon: 'volume' },
]
