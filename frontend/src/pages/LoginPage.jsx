import { useEffect, useState } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { GitPullRequest, Loader2, CheckCircle, AlertCircle } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'
import { getAuthConfig, getSupabaseClient } from '../services/supabase'
import toast from 'react-hot-toast'

export function LoginPage() {
  const { login, setAuth } = useAuth()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  // Check for OAuth callback
  useEffect(() => {
    const code = searchParams.get('code')
    const token = searchParams.get('token')
    const userId = searchParams.get('user_id')

    if (code && !token) {
      handleOAuthCallback(code)
    } else if (token && userId) {
      // Token passed from callback redirect
      fetchUserAndSetAuth(token)
    }
  }, [searchParams])

  const handleOAuthCallback = async (code) => {
    setLoading(true)
    setError(null)
    try {
      await login(code)
      toast.success('Successfully signed in!')
      navigate('/dashboard')
    } catch (err) {
      setError(err.response?.data?.detail || 'Authentication failed')
      toast.error('Failed to sign in')
    } finally {
      setLoading(false)
    }
  }

  const fetchUserAndSetAuth = async (token) => {
    setLoading(true)
    try {
      const response = await api.get('/auth/me', {
        headers: { Authorization: `Bearer ${token}` }
      })
      setAuth(response.data, token)
      navigate('/dashboard')
    } catch (err) {
      setError('Failed to fetch user info')
    } finally {
      setLoading(false)
    }
  }

  const handleGitHubLogin = async () => {
    setLoading(true)
    setError(null)
    try {
      const config = await getAuthConfig()
      if (config.supabase_auth_enabled) {
        const supabase = await getSupabaseClient()
        if (supabase) {
          const { error: oauthError } = await supabase.auth.signInWithOAuth({
            provider: 'github',
            options: {
              redirectTo: `${window.location.origin}/`,
              scopes: 'repo read:user user:email',
            },
          })
          if (oauthError) throw oauthError
          return
        }
      }

      if (config.github_oauth_enabled) {
        window.location.href = `${import.meta.env.VITE_API_URL || ''}/api/v1/auth/github/login`
        return
      }

      throw new Error('GitHub authentication is not configured. Check Supabase or GitHub OAuth settings.')
    } catch (err) {
      const msg = err.message || 'Failed to start GitHub login'
      setError(msg)
      toast.error(msg)
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-50 via-white to-slate-50 dark:from-slate-900 dark:via-slate-800 dark:to-slate-900 px-4">
      <div className="w-full max-w-md">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex h-16 w-16 items-center justify-center rounded-2xl bg-primary text-primary-foreground mb-4">
            <GitPullRequest className="h-8 w-8" />
          </div>
          <h1 className="text-3xl font-bold text-foreground">CodeReview</h1>
          <p className="text-muted-foreground mt-2">AI-powered Pull Request Reviewer</p>
        </div>

        {/* Login Card */}
        <div className="bg-card border border-border rounded-xl p-8 shadow-xl">
          {error && (
            <div className="mb-6 flex items-center gap-2 p-3 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-400 rounded-lg">
              <AlertCircle className="h-5 w-5 flex-shrink-0" />
              <span className="text-sm">{error}</span>
            </div>
          )}

          <button
            onClick={handleGitHubLogin}
            disabled={loading}
            className="w-full flex items-center justify-center gap-3 px-6 py-3 border border-border rounded-lg text-lg font-medium text-foreground bg-background hover:bg-accent transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loading ? (
              <>
                <Loader2 className="h-5 w-5 animate-spin" />
                <span>Signing in...</span>
              </>
            ) : (
              <>
                <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
                </svg>
                <span>Continue with GitHub</span>
              </>
            )}
          </button>

          <div className="mt-6 text-center text-sm text-muted-foreground">
            <p>By signing in, you agree to our <a href="#" className="text-primary hover:underline">Terms of Service</a> and <a href="#" className="text-primary hover:underline">Privacy Policy</a></p>
          </div>
        </div>

        {/* Features */}
        <div className="mt-8 grid grid-cols-3 gap-4 text-center">
          <div className="p-4 bg-card border border-border rounded-lg">
            <div className="text-2xl font-bold text-primary">4</div>
            <div className="text-sm text-muted-foreground">Specialist Agents</div>
          </div>
          <div className="p-4 bg-card border border-border rounded-lg">
            <div className="text-2xl font-bold text-primary">AI</div>
            <div className="text-sm text-muted-foreground">Conflict Resolution</div>
          </div>
          <div className="p-4 bg-card border border-border rounded-lg">
            <div className="text-2xl font-bold text-primary">✓</div>
            <div className="text-sm text-muted-foreground">Human Approval</div>
          </div>
        </div>
      </div>
    </div>
  )
}