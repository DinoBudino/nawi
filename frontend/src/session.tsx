import { createContext, useContext } from 'react'
import type { User } from './api'

export const SCOPE = 'Trujillo metropolitano'
/** Where the pilot starts (largest portfolio of Caja Trujillo). */
export const PILOT_BRANCH = 'Sede Institucional'

type SessionValue = { user: User; logout: () => void }

const SessionContext = createContext<SessionValue | null>(null)
export const SessionProvider = SessionContext.Provider

/** The signed-in user. Only used below <SessionProvider>, which Root renders after sign-in. */
export function useSession(): SessionValue {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession outside SessionProvider')
  return value
}

export function initials(name: string): string {
  const parts = name.split(' ').filter(Boolean)
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase()
}

/** The branch a user works from: theirs, or the pilot one for the zonal head. */
export function homeBranch(user: User): string {
  return user.branch ?? PILOT_BRANCH
}
