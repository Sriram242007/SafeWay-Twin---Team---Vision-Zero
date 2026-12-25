import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client.js'
import { AuthContext, REQUIRE_LOGIN } from './useAuth.js'
import { session } from './session.js'

const ANONYMOUS = { status: 'anonymous', user: null }
const GUEST = { status: 'official', user: { username: 'guest', role: 'authority' } }
const OPEN = { ...GUEST, signIn: async () => {}, signOut: () => {} }

/** With sign-in switched off, everyone gets every page as a guest. */
export default function AuthProvider({ children }) {
  return REQUIRE_LOGIN ? <SignInProvider>{children}</SignInProvider> : <AuthContext.Provider value={OPEN}>{children}</AuthContext.Provider>
}

function SignInProvider({ children }) {
  const [state, setState] = useState(() => (session.token() ? { status: 'checking', user: null } : ANONYMOUS))

  useEffect(() => session.onClear(() => setState(ANONYMOUS)), [])

  // A token left over from earlier in this tab is only trusted once the server confirms it.
  useEffect(() => {
    if (!session.token()) return undefined
    const controller = new AbortController()
    api
      .me({ signal: controller.signal })
      .then((user) => setState({ status: 'official', user }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState(ANONYMOUS)
      })
    return () => controller.abort()
  }, [])

  const signIn = useCallback(async (username, password) => {
    const res = await api.login({ username, password })
    session.save(res.token)
    setState({ status: 'official', user: res.user })
  }, [])

  const signOut = useCallback(() => session.clear(), [])

  const value = useMemo(() => ({ ...state, signIn, signOut }), [state, signIn, signOut])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
