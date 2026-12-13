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

export function ReviewDetailPage() {
  const { reviewId } = useParams()
  const { currentReview, fetchReview, fetchProgress, startPolling, stopPolling, loading } = useReview()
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
          <div className="w-full lg:w-auto lg:flex lg:items-center gap-4">
            <div className="hidden lg:block w-48">
              <div className="h-2 bg-muted rounded-full overflow-hidden">
                <div 
                  className="h-full bg-primary transition-all duration-500" 
                  style={{ width: `${currentReview.status === 'awaiting_approval' || currentReview.status === 'approved' ? 100 : 
                    currentReview.status === 'failed' ? 0 : 50}%` }}
                  role="progressbar"
                  aria-valuenow={currentReview.status === 'awaiting_approval' || currentReview.status === 'approved' ? 100 : 
                    currentReview.status === 'failed' ? 0 : 50}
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
                currentReview.status === 'failed' ? 'Review failed' :
                'Analysis in progress...'}
            </div>
          </div>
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