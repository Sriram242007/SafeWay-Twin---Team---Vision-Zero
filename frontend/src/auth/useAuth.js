import { createContext, useContext } from 'react'

/** { status: 'checking' | 'anonymous' | 'official', user, signIn(username, password), signOut() } */
export const AuthContext = createContext(null)

/** Set from SAFEWAY_REQUIRE_LOGIN in the root .env (see vite.config.js). Off means there is no sign-in page. */
export const REQUIRE_LOGIN = import.meta.env.REQUIRE_LOGIN === true

export const useAuth = () => useContext(AuthContext)
