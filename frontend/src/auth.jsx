import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { get, onUnauthorized, post } from './api'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined)
  const [expired, setExpired] = useState(false)
  const refresh = useCallback(async () => {
    try { setUser(await get('/api/auth/me')) } catch { setUser(null) }
  }, [])
  useEffect(() => { refresh() }, [refresh])
  useEffect(() => onUnauthorized(() => { setUser((u) => { if (u) setExpired(true); return null }) }), [])
  const login = async (username, password) => {
    const out = await post('/api/auth/login', { username, password })
    setExpired(false); setUser(out.user); return out.user
  }
  const logout = async () => { try { await post('/api/auth/logout') } catch { /* already gone */ } setUser(null) }
  return <Ctx.Provider value={{ user, login, logout, refresh, expired, setUser }}>{children}</Ctx.Provider>
}
