import { useCallback, useEffect, useState } from 'react'
import { api, UNAUTHORIZED_EVENT, type User } from './api'
import { Shell } from './Shell'
import { SessionProvider } from './session'
import { useTheme } from './theme'
import { Login } from './views/Login'

/** Signs the user in (or recovers the session cookie) before showing the app. */
export function Root() {
  const [theme, toggleTheme] = useTheme()
  const [user, setUser] = useState<User | null | undefined>(undefined)

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null))
    const expired = () => setUser(null)
    window.addEventListener(UNAUTHORIZED_EVENT, expired)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, expired)
  }, [])

  const logout = useCallback(() => {
    void api.logout().finally(() => {
      setUser(null)
      window.location.hash = ''
    })
  }, [])

  if (user === undefined) return <div className="splash">ÑAWI</div>
  if (user === null) return <Login onSignedIn={setUser} />
  return (
    <SessionProvider value={{ user, logout }}>
      <Shell key={user.id} theme={theme} onToggleTheme={toggleTheme} />
    </SessionProvider>
  )
}
