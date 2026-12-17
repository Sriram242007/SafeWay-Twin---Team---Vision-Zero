/**
 * The signed-in official's token. Kept in sessionStorage so it disappears when the tab closes,
 * which matters on shared office computers.
 */
const KEY = 'safeway.token'
const listeners = new Set()

const store = () => (typeof sessionStorage === 'undefined' ? null : sessionStorage)

export const session = {
  token: () => store()?.getItem(KEY) || null,
  save(token) {
    store()?.setItem(KEY, token)
  },
  clear() {
    store()?.removeItem(KEY)
    listeners.forEach((fn) => fn())
  },
  /** Called whenever the session is cleared (sign-out or an expired token). */
  onClear(fn) {
    listeners.add(fn)
    return () => listeners.delete(fn)
  },
}
