import React, { createContext, useContext, useState, useEffect } from 'react'
import { api } from '../services/api'
import { getSupabaseClient } from '../services/supabase'

const AuthContext = createContext(undefined)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [token, setToken] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true

    async function initAuth() {
      const isOAuthCallback =
        window.location.hash.includes('access_token=') ||
        window.location.search.includes('code=')

      // 1. Check for stored backend JWT auth (skip early return on fresh OAuth callback)
      const storedToken = localStorage.getItem('codereview_token')
      const storedUser = localStorage.getItem('codereview_user')

      if (storedToken && storedUser && !isOAuthCallback) {
        try {
          if (mounted) {
            setToken(storedToken)
            setUser(JSON.parse(storedUser))
            api.defaults.headers.common['Authorization'] = `Bearer ${storedToken}`
          }
          if (mounted) setLoading(false)
          return
        } catch (e) {
          localStorage.removeItem('codereview_token')
          localStorage.removeItem('codereview_user')
        }
      }

      // 2. Check for Supabase OAuth redirect/session (e.g. http://localhost:5173/#access_token=... or ?code=...)
      let subscription = null
      try {
        const supabase = await getSupabaseClient()
        if (supabase) {
          const exchangeSupabaseSession = async (session) => {
            if (!session?.access_token) return
            const response = await api.post('/auth/supabase', {
              supabase_access_token: session.access_token,
              github_access_token: session.provider_token || null,
            })
            const { user: authUser, access_token } = response.data
            if (mounted) {
              setAuth(authUser, access_token)
            }
          }

          const { data: authListener } = supabase.auth.onAuthStateChange(async (event, session) => {
            if ((event === 'SIGNED_IN' || event === 'TOKEN_REFRESHED') && session?.access_token) {
              try {
                await exchangeSupabaseSession(session)
              } catch (err) {
                console.error('Supabase auth state exchange failed:', err)
              }
            }
          })
          subscription = authListener?.subscription

          const { data: { session } } = await supabase.auth.getSession()
          if (session?.access_token) {
            await exchangeSupabaseSession(session)
          }
        }
      } catch (err) {
        console.error('Supabase session exchange failed:', err)
      } finally {
        if (mounted) setLoading(false)
      }

      return subscription
    }

    let subPromise = initAuth()
    return () => {
      mounted = false
      subPromise.then((sub) => sub?.unsubscribe?.()).catch(() => {})
    }
  }, [])

  const setAuth = (newUser, newToken) => {
    setUser(newUser)
    setToken(newToken)
    localStorage.setItem('codereview_token', newToken)
    localStorage.setItem('codereview_user', JSON.stringify(newUser))
    api.defaults.headers.common['Authorization'] = `Bearer ${newToken}`
  }

  const login = async (code) => {
    const response = await api.post('/auth/github/token', { code })
    const { user, access_token } = response.data
    setAuth(user, access_token)
  }

  const logout = async () => {
    setUser(null)
    setToken(null)
    localStorage.removeItem('codereview_token')
    localStorage.removeItem('codereview_user')
    delete api.defaults.headers.common['Authorization']
    try {
      const supabase = await getSupabaseClient()
      if (supabase) {
        await supabase.auth.signOut()
      }
    } catch (e) {
      // Ignore signOut errors on logout
    }
  }

  return (
    <AuthContext.Provider value={{
      user,
      token,
      isAuthenticated: !!token,
      loading,
      login,
      logout,
      setAuth,
    }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider')
  }
  return context
}