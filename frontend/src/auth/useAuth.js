import { createContext, useContext } from 'react'

/** { status: 'checking' | 'anonymous' | 'official', user, signIn(username, password), signOut() } */
export const AuthContext = createContext(null)

export const useAuth = () => useContext(AuthContext)
