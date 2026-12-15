import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, Search, GitPullRequest, Clock, CheckCircle, XCircle, AlertCircle, Loader2, RefreshCw, Trash2 } from 'lucide-react'
import { useReview } from '../context/ReviewContext'
import { api } from '../services/api'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'

const statusConfig = {
  pending: { label: 'Pending', icon: <Clock className="h-4 w-4" />, color: 'text-yellow-500' },
  fetching_pr: { label: 'Fetching PR', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-blue-500' },
  analyzing_code: { label: 'Analyzing', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-blue-500' },
  running_agents: { label: 'Running Agents', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-blue-500' },
  detecting_conflicts: { label: 'Detecting Conflicts', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-purple-500' },
  resolving_conflicts: { label: 'Resolving Conflicts', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-purple-500' },
  synthesizing: { label: 'Synthesizing', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-purple-500' },
  awaiting_approval: { label: 'Awaiting Approval', icon: <AlertCircle className="h-4 w-4" />, color: 'text-purple-500' },
  approved: { label: 'Approved', icon: <CheckCircle className="h-4 w-4" />, color: 'text-green-500' },
  rejected: { label: 'Rejected', icon: <XCircle className="h-4 w-4" />, color: 'text-red-500' },
  publishing: { label: 'Publishing', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-blue-500' },
  published: { label: 'Published', icon: <CheckCircle className="h-4 w-4" />, color: 'text-green-500' },
  failed: { label: 'Failed', icon: <AlertCircle className="h-4 w-4" />, color: 'text-red-500' },
}

const ACTIVE_STATUSES = [
  'pending', 'fetching_pr', 'analyzing_code', 'running_agents',
  'detecting_conflicts', 'resolving_conflicts', 'synthesizing', 'publishing',
]

const STATUS_PROGRESS = {
  pending: 5,
  fetching_pr: 15,
  analyzing_code: 25,
  running_agents: 45,
  detecting_conflicts: 70,
  resolving_conflicts: 80,
  synthesizing: 90,
  awaiting_approval: 100,
  approved: 100,
  rejected: 100,
  publishing: 95,
  published: 100,
  failed: 0,
}

export function DashboardPage() {
  const { submitReview, fetchReview } = useReview()
  const navigate = useNavigate()
  const [prUrl, setPrUrl] = useState('')
  const [reviews, setReviews] = useState([])
  const [loading, setLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')

  useEffect(() => {
    loadReviews()
  }, [])

  useEffect(() => {
    const hasActive = reviews.some((r) => ACTIVE_STATUSES.includes(r.status))
    if (!hasActive) return
    const timer = setInterval(() => {
      loadReviews(true)
    }, 4000)
    return () => clearInterval(timer)
  }, [reviews])

  const loadReviews = async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const response = await api.get('/reviews')
      setReviews(response.data)
    } catch (err) {
      console.error('Failed to load reviews:', err)
    } finally {
      if (!silent) setLoading(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!prUrl.trim()) return

    setSubmitting(true)
    try {
      const reviewId = await submitReview(prUrl.trim())
      toast.success('Review started!')
      setPrUrl('')
      navigate(`/reviews/${reviewId}/agents`)
    } catch (err) {
      toast.error('Failed to start review')
    } finally {
      setSubmitting(false)
    }
  }

  const handleReviewClick = (review) => {
    if (review.status === 'awaiting_approval' || review.status === 'rejected') {
      navigate(`/reviews/${review.id}/approval`)
    } else if (review.status === 'approved' || review.status === 'published') {
      navigate(`/reviews/${review.id}/review`)
    } else {
      navigate(`/reviews/${review.id}/agents`)
    }
  }

  const filteredReviews = reviews
    .filter(r => {
      if (statusFilter !== 'all' && r.status !== statusFilter) return false
      if (searchTerm && !r.pr_title?.toLowerCase().includes(searchTerm.toLowerCase()) && 
          !r.pr_url.toLowerCase().includes(searchTerm.toLowerCase())) return false
      return true
    })
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Dashboard</h1>
          <p className="text-muted-foreground">Submit and manage your PR reviews</p>
        </div>
      </div>

      {/* PR Submission */}
      <div className="bg-card border border-border rounded-xl p-6">
        <h2 className="text-lg font-semibold mb-4">Submit a Pull Request for Review</h2>
        <form onSubmit={handleSubmit} className="flex flex-col sm:flex-row gap-3">
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              value={prUrl}
              onChange={(e) => setPrUrl(e.target.value)}
              placeholder="https://github.com/owner/repo/pull/123"
              className="w-full pl-10 pr-4 py-3 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary"
              disabled={submitting}
            />
          </div>
          <button
            type="submit"
            disabled={submitting || !prUrl.trim()}
            className="px-6 py-3 bg-primary text-primary-foreground rounded-lg font-medium hover:bg-primary/90 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
          >
            <GitPullRequest className="h-4 w-4" />
            <span>Start Review</span>
            {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
          </button>
        </form>
        <p className="text-sm text-muted-foreground mt-2">
          Enter a GitHub Pull Request URL. Our AI agents will analyze the code for bugs, security issues, performance problems, and test coverage gaps.
        </p>
      </div>

      {/* Filters */}
      <div className="bg-card border border-border rounded-xl p-4">
        <div className="flex flex-col sm:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search reviews..."
              className="w-full pl-10 pr-4 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-4 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
          >
            <option value="all">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="fetching_pr">Fetching PR</option>
            <option value="analyzing_code">Analyzing Code</option>
            <option value="running_agents">Running Agents</option>
            <option value="detecting_conflicts">Detecting Conflicts</option>
            <option value="resolving_conflicts">Resolving Conflicts</option>
            <option value="synthesizing">Synthesizing</option>
            <option value="awaiting_approval">Awaiting Approval</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="published">Published</option>
            <option value="failed">Failed</option>
          </select>
          <button
            onClick={loadReviews}
            disabled={loading}
            className="px-4 py-2 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-2"
          >
            <RefreshCw className={clsx('h-4 w-4', loading && 'animate-spin')} />
            Refresh
          </button>
        </div>
      </div>

      {/* Reviews List */}
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        {loading ? (
          <div className="p-8 text-center">
            <Loader2 className="h-8 w-8 animate-spin mx-auto text-primary mb-2" />
            <p className="text-muted-foreground">Loading reviews...</p>
          </div>
        ) : filteredReviews.length === 0 ? (
          <div className="p-12 text-center">
            <GitPullRequest className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
            <h3 className="text-lg font-medium text-foreground mb-2">No reviews found</h3>
            <p className="text-muted-foreground">Submit your first PR to get started</p>
          </div>
        ) : (
          <div className="divide-y divide-border">
            {filteredReviews.map((review) => {
              const config = statusConfig[review.status]
              return (
                <div
                  key={review.id}
                  onClick={() => handleReviewClick(review)}
                  className="p-4 hover:bg-accent/50 transition-colors cursor-pointer"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-3">
                        <h3 className="font-medium truncate">{review.pr_title || 'Untitled PR'}</h3>
                        <span className={clsx('status-badge', `status-${review.status.replace('_', '-')}`)}>
                          {config.icon}
                          {config.label}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-3 mt-1 text-sm text-muted-foreground">
                        <span className="truncate max-w-xs">{review.pr_url}</span>
                        <span>#{review.pr_number}</span>
                        <span>{review.commit_sha.slice(0, 8)}</span>
                        <span>{new Date(review.created_at).toLocaleDateString()}</span>
                      </div>
                      {review.error_message && (
                        <p className="mt-1 text-sm text-red-500">{review.error_message}</p>
                      )}
                      {ACTIVE_STATUSES.includes(review.status) && (
                        <div className="mt-2 max-w-xs">
                          <div className="flex justify-between text-xs text-muted-foreground mb-1">
                            <span>{config?.label || review.status}</span>
                            <span>{STATUS_PROGRESS[review.status] ?? 0}%</span>
                          </div>
                          <div className="h-1.5 bg-muted rounded-full overflow-hidden">
                            <div
                              className="h-full bg-primary transition-all duration-500"
                              style={{ width: `${STATUS_PROGRESS[review.status] ?? 0}%` }}
                            />
                          </div>
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-muted-foreground">
                      <span className="text-sm">{review.status === 'awaiting_approval' ? 'Review →' : 'View →'}</span>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}