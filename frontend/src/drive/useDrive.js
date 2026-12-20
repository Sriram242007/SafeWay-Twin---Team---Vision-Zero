import { createContext, useContext } from 'react'

export const DriveContext = createContext(null)
export const useDrive = () => useContext(DriveContext)
