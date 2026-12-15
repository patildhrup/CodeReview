import { useEffect } from 'react'
import { useParams, useNavigate, Outlet } from 'react-router-dom'
import { useReview } from '../context/ReviewContext'
import { LayoutDashboard, Bot, FileText, GitMerge, FileCheck, UserCheck } from 'lucide-react'
import { clsx } from 'clsx'
import { NavLink } from 'react-router-dom'

const tabs = [
  { path: 'agents', label: 'Agents', icon: Bot },
  { path: 'findings', label: 'Findings', icon: FileText },
  { path: 'conflicts', label: 'Conflicts', icon: GitMerge },
  { path: 'review', label: 'Final Review', icon: FileCheck },
  { path: 'approval', label: 'Approval', icon: UserCheck },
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

export function ReviewDetailPage() {
  const { reviewId } = useParams()
  const { currentReview, progress, fetchReview, fetchProgress, startPolling, stopPolling, loading } = useReview()
  const navigate = useNavigate()

  useEffect(() => {
    if (reviewId) {
      fetchReview(reviewId)
      fetchProgress(reviewId)
      startPolling(reviewId)
    }
    return () => stopPolling()
  }, [reviewId])

  if (loading && !currentReview) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent" />
      </div>
    )
  }

  if (!currentReview) {
    return (
      <div className="text-center py-12">
        <p className="text-muted-foreground">Review not found</p>
      </div>
    )
  }

  const isActiveTab = (path) => {
    return window.location.pathname.endsWith(path)
  }

  return (
    <div className="space-y-6">
      {/* Review Header */}
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-2xl font-bold truncate">{currentReview.pr_title || 'Untitled PR'}</h1>
              <span className={clsx('status-badge', `status-${currentReview.status.replace('_', '-')}`)}>
                {currentReview.status.replace('_', ' ')}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-sm text-muted-foreground">
              <a href={currentReview.pr_url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                {currentReview.pr_url}
              </a>
              <span>#{currentReview.pr_number}</span>
              <span>Commit: <code>{currentReview.commit_sha.slice(0, 12)}</code></span>
              <span>{currentReview.source_branch} → {currentReview.target_branch}</span>
            </div>
          </div>
          
          {/* Progress indicator */}
          {(() => {
            const pct = progress?.overall_progress ?? STATUS_PROGRESS[currentReview.status] ?? 0
            return (
              <div className="w-full lg:w-auto lg:flex lg:items-center gap-4">
                <div className="hidden lg:block w-48">
                  <div className="flex justify-between text-xs text-muted-foreground mb-1">
                    <span>Progress</span>
                    <span>{pct}%</span>
                  </div>
                  <div className="h-2 bg-muted rounded-full overflow-hidden">
                    <div
                      className={clsx(
                        'h-full transition-all duration-500',
                        currentReview.status === 'failed' ? 'bg-red-500' : 'bg-primary'
                      )}
                      style={{ width: `${pct}%` }}
                      role="progressbar"
                      aria-valuenow={pct}
                      aria-valuemin={0}
                      aria-valuemax={100}
                    />
                  </div>
                </div>
                <div className="text-sm text-muted-foreground">
                  {currentReview.status === 'awaiting_approval' ? 'Ready for your approval' :
                    currentReview.status === 'approved' ? 'Approved, ready to publish' :
                    currentReview.status === 'published' ? 'Published to GitHub' :
                    currentReview.status === 'rejected' ? 'Review rejected' :
                    currentReview.status === 'failed' ? (currentReview.error_message || 'Review failed') :
                    'Analysis in progress...'}
                </div>
              </div>
            )
          })()}
        </div>

        {/* Tab Navigation */}
        <nav className="mt-6 border-t border-border pt-6" aria-label="Review sections">
          <div className="flex flex-wrap gap-2">
            {tabs.map((tab) => {
              const Icon = tab.icon
              const isActive = isActiveTab(tab.path)
              return (
                <NavLink
                  key={tab.path}
                  to={`/reviews/${reviewId}/${tab.path}`}
                  className={clsx(
                    'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors',
                    isActive
                      ? 'bg-primary text-primary-foreground'
                      : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                  )}
                  aria-current={isActive ? 'page' : undefined}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {tab.label}
                </NavLink>
              )
            })}
          </div>
        </nav>
      </div>

      {/* Tab Content */}
      <Outlet />
    </div>
  )
}