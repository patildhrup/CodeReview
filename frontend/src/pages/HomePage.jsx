import { useState, useEffect } from 'react'
import { Link, Navigate } from 'react-router-dom'
import {
  GitPullRequest,
  Bug,
  Shield,
  Zap,
  TestTube,
  GitMerge,
  UserCheck,
  ArrowRight,
  Loader2,
  CheckCircle,
  AlertCircle,
  Code2,
  Sun,
  Moon,
  Search,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { getAuthConfig, getSupabaseClient } from '../services/supabase'
import toast from 'react-hot-toast'

const agents = [
  {
    name: 'Code Analysis Agent',
    desc: 'Parses PR diffs, AST structure, changed functions, imports, and related tests into shared context.',
    icon: Code2,
    color: 'text-sky-500',
    bg: 'bg-sky-500/10',
  },
  {
    name: 'Bug Detection Agent',
    desc: 'Catches logic errors, null/edge-case bugs, and incorrect control flow grounded in code snippets.',
    icon: Bug,
    color: 'text-red-500',
    bg: 'bg-red-500/10',
  },
  {
    name: 'Security Agent',
    desc: 'Identifies injection risks, auth/permission flaws, exposed secrets, and unsafe dependencies.',
    icon: Shield,
    color: 'text-orange-500',
    bg: 'bg-orange-500/10',
  },
  {
    name: 'Performance Agent',
    desc: 'Flags N+1 queries, blocking I/O in async paths, and inefficient loops or allocations.',
    icon: Zap,
    color: 'text-yellow-500',
    bg: 'bg-yellow-500/10',
  },
  {
    name: 'Test Coverage Agent',
    desc: 'Evaluates whether new and modified functions have adequate, meaningful test coverage.',
    icon: TestTube,
    color: 'text-green-500',
    bg: 'bg-green-500/10',
  },
  {
    name: 'Conflict Resolution & Synthesizer',
    desc: 'Resolves agent disagreements using Semgrep, Bandit, Ruff & Pytest evidence before ranking findings.',
    icon: GitMerge,
    color: 'text-purple-500',
    bg: 'bg-purple-500/10',
  },
]

const pipelineSteps = [
  '1. Submit PR URL',
  '2. Code Analysis',
  '3. 4 Parallel Agents',
  '4. Conflict Resolution',
  '5. Synthesis',
  '6. Human Approval → GitHub',
]

export function HomePage() {
  const { isAuthenticated, loading } = useAuth()
  const [signingIn, setSigningIn] = useState(false)
  const [error, setError] = useState(null)
  const [darkMode, setDarkMode] = useState(() => {
    if (typeof window !== 'undefined') {
      return localStorage.getItem('darkMode') === 'true' ||
        (!localStorage.getItem('darkMode') && window.matchMedia('(prefers-color-scheme: dark)').matches)
    }
    return false
  })

  useEffect(() => {
    localStorage.setItem('darkMode', darkMode.toString())
    if (darkMode) {
      document.documentElement.classList.add('dark')
    } else {
      document.documentElement.classList.remove('dark')
    }
  }, [darkMode])

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent" />
      </div>
    )
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }

  const handleGitHubLogin = async () => {
    setSigningIn(true)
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

      throw new Error('GitHub authentication is not configured.')
    } catch (err) {
      const msg = err.message || 'Failed to start GitHub login'
      setError(msg)
      toast.error(msg)
      setSigningIn(false)
    }
  }

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col">
      {/* Navbar */}
      <header className="border-b border-border bg-card/80 backdrop-blur sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <GitPullRequest className="h-5 w-5" />
            </div>
            <span className="text-lg font-bold tracking-tight">CodeReview</span>
          </Link>

          <nav className="hidden md:flex items-center gap-6 text-sm text-muted-foreground">
            <a href="#pipeline" className="hover:text-foreground transition-colors">Pipeline</a>
            <a href="#agents" className="hover:text-foreground transition-colors">Agents</a>
          </nav>

          <div className="flex items-center gap-3">
            <button
              onClick={() => setDarkMode(!darkMode)}
              className="p-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
              aria-label="Toggle dark mode"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link
              to="/login"
              className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
            >
              Sign in
            </Link>
            <button
              onClick={handleGitHubLogin}
              disabled={signingIn}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
            >
              {signingIn ? <Loader2 className="h-4 w-4 animate-spin" /> : <GitPullRequest className="h-4 w-4" />}
              <span>Continue with GitHub</span>
            </button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-4 sm:px-6 py-16 md:py-24 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-medium mb-6">
            <CheckCircle className="h-3.5 w-3.5" />
            Multi-Agent LangGraph PR Review + Human Approval
          </div>

          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight max-w-3xl mx-auto mb-6">
            Evidence-Backed AI Code Reviews Before Anything Hits Your PR
          </h1>

          <p className="text-lg text-muted-foreground max-w-2xl mx-auto mb-8">
            Connect your GitHub account, submit any Pull Request URL, and let four parallel specialist agents
            audit bugs, security, performance, and test coverage—with automated conflict resolution and a
            mandatory human checkpoint before publishing.
          </p>

          {error && (
            <div className="max-w-md mx-auto mb-6 flex items-center gap-2 p-3 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-400 rounded-lg text-sm">
              <AlertCircle className="h-4 w-4 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 mb-12">
            <button
              onClick={handleGitHubLogin}
              disabled={signingIn}
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
            >
              {signingIn ? (
                <>
                  <Loader2 className="h-5 w-5 animate-spin" />
                  <span>Connecting to GitHub...</span>
                </>
              ) : (
                <>
                  <span>Get Started with GitHub</span>
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
            <Link
              to="/login"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3 rounded-lg border border-border bg-card hover:bg-accent font-medium transition-colors"
            >
              Go to Login Page
            </Link>
          </div>

          {/* Dashboard-Matched PR Submission Preview */}
          <div className="max-w-3xl mx-auto bg-card border border-border rounded-xl p-6 text-left shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold">Submit a Pull Request</h2>
                <p className="text-xs text-muted-foreground">Sign in with GitHub to launch multi-agent reviews from your Dashboard</p>
              </div>
              <span className="status-badge status-awaiting">Ready</span>
            </div>
            <div className="flex flex-col sm:flex-row gap-3">
              <div className="flex-1 relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <input
                  type="text"
                  readOnly
                  value="https://github.com/owner/repo/pull/123"
                  className="w-full pl-9 pr-4 py-2.5 border border-border rounded-lg bg-background text-sm text-muted-foreground"
                />
              </div>
              <button
                onClick={handleGitHubLogin}
                disabled={signingIn}
                className="px-5 py-2.5 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary/90 transition-colors flex items-center justify-center gap-2"
              >
                <GitPullRequest className="h-4 w-4" />
                <span>Start Review</span>
              </button>
            </div>
          </div>
        </section>

        {/* Pipeline Strip */}
        <section id="pipeline" className="border-y border-border bg-card/50 py-10">
          <div className="max-w-6xl mx-auto px-4 sm:px-6">
            <h2 className="text-center text-sm font-semibold uppercase tracking-wider text-muted-foreground mb-6">
              End-to-End Review Workflow
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
              {pipelineSteps.map((step) => (
                <div
                  key={step}
                  className="bg-card border border-border rounded-lg px-3 py-3 text-center text-sm font-medium"
                >
                  {step}
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Agents Grid */}
        <section id="agents" className="max-w-6xl mx-auto px-4 sm:px-6 py-16">
          <div className="text-center mb-12">
            <h2 className="text-3xl font-bold mb-3">Specialized Multi-Agent Architecture</h2>
            <p className="text-muted-foreground max-w-2xl mx-auto">
              Every finding is grounded in checkable code snippets, diff hunks, and static analysis evidence.
            </p>
          </div>

          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {agents.map((agent) => {
              const Icon = agent.icon
              return (
                <div key={agent.name} className="bg-card border border-border rounded-xl p-6">
                  <div className={`inline-flex p-3 rounded-xl ${agent.bg} mb-4`}>
                    <Icon className={`h-6 w-6 ${agent.color}`} />
                  </div>
                  <h3 className="text-lg font-semibold mb-2">{agent.name}</h3>
                  <p className="text-sm text-muted-foreground">{agent.desc}</p>
                </div>
              )
            })}
          </div>
        </section>

        {/* Human Checkpoint Callout */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-16">
          <div className="bg-card border border-border rounded-2xl p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div className="flex items-start gap-4">
              <div className="p-3 rounded-xl bg-green-500/10 text-green-500 flex-shrink-0">
                <UserCheck className="h-7 w-7" />
              </div>
              <div>
                <h3 className="text-xl font-bold mb-1">Human-in-the-Loop Checkpoint</h3>
                <p className="text-sm text-muted-foreground max-w-2xl">
                  The pipeline pauses at <code className="px-1.5 py-0.5 bg-muted rounded">awaiting_approval</code>.
                  Approve, edit, exclude findings, or reject before a single comment is ever published to your GitHub PR.
                </p>
              </div>
            </div>
            <button
              onClick={handleGitHubLogin}
              disabled={signingIn}
              className="px-5 py-2.5 rounded-lg bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90 transition-colors flex-shrink-0"
            >
              Sign In to Dashboard
            </button>
          </div>
        </section>
      </main>

      <footer className="border-t border-border py-6 text-center text-xs text-muted-foreground">
        CodeReview — AI Pull Request Reviewer
      </footer>
    </div>
  )
}
