import { useState, useEffect } from 'react'
import { useReview } from '../context/ReviewContext'
import { useNavigate } from 'react-router-dom'
import { 
  CheckCircle, XCircle, AlertCircle, Edit, Save, Loader2, 
  Send, FileText, Eye, Code2, ChevronDown, ChevronUp
} from 'lucide-react'
import { clsx } from 'clsx'
import toast from 'react-hot-toast'
import { MonacoEditor } from '../components/MonacoEditor'

const severityColors = {
  critical: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
  high: 'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400',
  medium: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
  low: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400',
  info: 'bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-400',
}

const conflictStatusColors = {
  resolved: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
  partially_resolved: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
  unresolved: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
}

export function ApprovalPage() {
  const { finalReview, fetchFinalReview, currentReview, approveReview, publishReview } = useReview()
  const navigate = useNavigate()
  const reviewId = window.location.pathname.split('/')[2]
  const [approvalStatus, setApprovalStatus] = useState('pending')
  const [rejectionReason, setRejectionReason] = useState('')
  const [editedFindings, setEditedFindings] = useState([])
  const [editedConflicts, setEditedConflicts] = useState([])
  const [isEditing, setIsEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [publishing, setPublishing] = useState(false)
  const [codeView, setCodeView] = useState(null)
  const [expandedFinding, setExpandedFinding] = useState(null)

  useEffect(() => {
    if (reviewId) {
      fetchFinalReview(reviewId)
    }
  }, [reviewId, fetchFinalReview])

  useEffect(() => {
    if (finalReview?.review_data) {
      setEditedFindings(finalReview.review_data.findings)
      setEditedConflicts(finalReview.review_data.conflicts)
    }
  }, [finalReview])

  const handleApprove = async () => {
    setSaving(true)
    try {
      await approveReview(reviewId, {
        approval_status: 'approved',
      })
      toast.success('Review approved! You can now publish it to GitHub.')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to approve review')
    } finally {
      setSaving(false)
    }
  }

  const handleReject = async () => {
    if (!rejectionReason.trim()) {
      toast.error('Please provide a rejection reason')
      return
    }
    setSaving(true)
    try {
      await approveReview(reviewId, {
        approval_status: 'rejected',
        rejection_reason: rejectionReason,
      })
      toast.success('Review marked as Changes Requested. Click "Request Changes on GitHub" to post to the PR.')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to reject review')
    } finally {
      setSaving(false)
    }
  }

  const handleEdit = async () => {
    setSaving(true)
    try {
      await approveReview(reviewId, {
        approval_status: 'edited',
        edited_review_data: {
          ...(finalReview?.review_data || {}),
          findings: editedFindings,
          conflicts: editedConflicts,
        },
      })
      await fetchFinalReview(reviewId)
      toast.success('Edits saved & approved! Click Publish to GitHub to post.')
      setIsEditing(false)
      setApprovalStatus('approved')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to save edits')
    } finally {
      setSaving(false)
    }
  }

  const handlePublish = async () => {
    setPublishing(true)
    try {
      const res = await publishReview(reviewId)
      toast.success(res?.message || 'Review published to GitHub!')
      if (res?.github_review_url) {
        window.open(res.github_review_url, '_blank', 'noopener,noreferrer')
      }
      navigate(`/reviews/${reviewId}/review`)
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to publish review')
    } finally {
      setPublishing(false)
    }
  }

  const toggleFinding = (findingId) => {
    setExpandedFinding(prev => prev === findingId ? null : findingId)
  }

  const toggleFindingInclude = (findingId) => {
    setEditedFindings(prev => prev.map(f => 
      f.finding_id === findingId ? { ...f, _excluded: !f._excluded } : f
    ))
  }

  const handleViewCode = (finding) => {
    setCodeView({
      file: finding.file_path,
      content: `// File: ${finding.file_path}\n// Lines ${finding.line_start}-${finding.line_end}\n\n// This would show the actual code from the PR\n// For demo purposes, showing placeholder\nfunction example() {\n  // Code around the finding location\n  const userInput = getUserInput();\n  const query = "SELECT * FROM users WHERE id = " + userInput;\n  executeQuery(query);\n}`
    })
  }

  const data = finalReview?.review_data

  if (!data) {
    return (
      <div className="text-center py-12">
        <FileText className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
        <h2 className="text-xl font-bold mb-2">Review Not Ready</h2>
        <p className="text-muted-foreground">The review is still being generated. Please wait for the analysis to complete.</p>
      </div>
    )
  }

  const canPublish = currentReview?.status === 'approved'
  const canPublishReject = currentReview?.status === 'rejected'

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">Review Approval</h1>
            <p className="text-muted-foreground">Review the findings and decide whether to approve, edit, or reject this review</p>
          </div>
          <div className="flex items-center gap-2">
            <span className={clsx('status-badge', `status-${currentReview?.status || 'pending'}`)}>
              {currentReview?.status?.replace('_', ' ') || 'Pending'}
            </span>
          </div>
        </div>
      </div>

      {/* Action Bar */}
      <div className="bg-card border border-border rounded-xl p-4 sticky top-20 z-10">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <label className="text-sm font-medium">Decision:</label>
            <div className="flex gap-2">
              <button
                onClick={() => { setApprovalStatus('approved'); setIsEditing(false); }}
                className={clsx(
                  'px-4 py-2 rounded-lg font-medium transition-colors',
                  approvalStatus === 'approved' ? 'bg-green-100 text-green-700' : 'bg-muted text-muted-foreground hover:bg-accent'
                )}
              >
                <CheckCircle className="h-4 w-4 inline mr-1" /> Approve
              </button>
              <button
                onClick={() => { setApprovalStatus('edited'); setIsEditing(true); }}
                className={clsx(
                  'px-4 py-2 rounded-lg font-medium transition-colors',
                  approvalStatus === 'edited' ? 'bg-blue-100 text-blue-700' : 'bg-muted text-muted-foreground hover:bg-accent'
                )}
              >
                <Edit className="h-4 w-4 inline mr-1" /> Edit
              </button>
              <button
                onClick={() => { setApprovalStatus('rejected'); setIsEditing(false); }}
                className={clsx(
                  'px-4 py-2 rounded-lg font-medium transition-colors',
                  approvalStatus === 'rejected' ? 'bg-red-100 text-red-700' : 'bg-muted text-muted-foreground hover:bg-accent'
                )}
              >
                <XCircle className="h-4 w-4 inline mr-1" /> Reject
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {approvalStatus === 'rejected' && !canPublishReject && (
              <input
                type="text"
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
                placeholder="Rejection reason (required)"
                className="px-3 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm w-64"
              />
            )}
            {isEditing && (
              <button
                onClick={handleEdit}
                disabled={saving}
                className="px-4 py-2 bg-primary text-primary-foreground rounded-lg font-medium hover:bg-primary/90 transition-colors disabled:opacity-50 flex items-center gap-2"
              >
                <Save className="h-4 w-4" />
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <span>Save Changes</span>}
              </button>
            )}
            {approvalStatus === 'approved' && !isEditing && (
              <button
                onClick={canPublish ? handlePublish : handleApprove}
                disabled={saving || publishing}
                className="px-4 py-2 bg-green-600 text-white rounded-lg font-medium hover:bg-green-700 transition-colors disabled:opacity-50 flex items-center gap-2"
              >
                {canPublish ? <Send className="h-4 w-4" /> : <CheckCircle className="h-4 w-4" />}
                {publishing ? <Loader2 className="h-4 w-4 animate-spin" /> : 
                 saving ? <Loader2 className="h-4 w-4 animate-spin" /> :
                 canPublish ? <span>Publish to GitHub</span> : <span>Approve Review</span>}
              </button>
            )}
            {approvalStatus === 'rejected' && (
              <button
                onClick={canPublishReject ? handlePublish : handleReject}
                disabled={saving || publishing || (!canPublishReject && !rejectionReason.trim())}
                className="px-4 py-2 bg-red-600 text-white rounded-lg font-medium hover:bg-red-700 transition-colors disabled:opacity-50 flex items-center gap-2"
              >
                {canPublishReject ? <Send className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
                {publishing ? <Loader2 className="h-4 w-4 animate-spin" /> :
                 saving ? <Loader2 className="h-4 w-4 animate-spin" /> :
                 canPublishReject ? <span>Request Changes on GitHub</span> : <span>Reject Review</span>}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Summary Stats */}
      <div className="grid gap-4 md:grid-cols-4">
        <div className="bg-card border border-border rounded-xl p-4">
          <div className="text-3xl font-bold text-foreground">{data.total_findings}</div>
          <div className="text-sm text-muted-foreground">Total Findings</div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.critical)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{data.severity_summary.critical || 0}</div>
              <div className="text-sm">Critical</div>
            </div>
            <AlertCircle className="h-8 w-8 text-red-500" />
          </div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.high)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{data.severity_summary.high || 0}</div>
              <div className="text-sm">High</div>
            </div>
            <AlertCircle className="h-8 w-8 text-orange-500" />
          </div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.medium)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{data.severity_summary.medium || 0}</div>
              <div className="text-sm">Medium</div>
            </div>
            <AlertCircle className="h-8 w-8 text-yellow-500" />
          </div>
        </div>
      </div>

      {/* Findings Editor */}
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        <div className="p-4 border-b border-border flex items-center justify-between">
          <h2 className="text-lg font-semibold">Findings ({data.findings.length})</h2>
          {isEditing && (
            <span className="text-sm text-blue-500">Editing mode - click to include/exclude findings</span>
          )}
        </div>
        <div className="divide-y divide-border max-h-[60vh] overflow-y-auto">
          {(editedFindings.length > 0 ? editedFindings : data.findings).map((finding) => {
            const isExpanded = expandedFinding === finding.finding_id
            const isExcluded = finding._excluded === true
            
            return (
              <div key={finding.finding_id} className={clsx('transition-colors', isExpanded && 'bg-accent/30', isExcluded && 'opacity-50 bg-gray-50 dark:bg-gray-800/50')}>
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => toggleFinding(finding.finding_id)}
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') toggleFinding(finding.finding_id) }}
                  className="w-full p-4 flex items-start gap-4 text-left hover:bg-accent/50 cursor-pointer"
                >
                  {isEditing && (
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); toggleFindingInclude(finding.finding_id); }}
                      className={clsx('p-2 rounded-lg flex-shrink-0 mt-0.5', isExcluded ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700')}
                      title={isExcluded ? 'Include finding' : 'Exclude finding'}
                    >
                      {isExcluded ? <XCircle className="h-5 w-5" /> : <CheckCircle className="h-5 w-5" />}
                    </button>
                  )}
                  <div className={clsx('p-2 rounded-lg flex-shrink-0', severityColors[finding.severity])}>
                    {finding.is_from_conflict ? <AlertCircle className="h-5 w-5" /> : <FileText className="h-5 w-5" />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <h4 className="font-medium truncate">{finding.title}</h4>
                      <span className={clsx('status-badge', `severity-${finding.severity}`)}>
                        {finding.severity}
                      </span>
                      {finding.is_from_conflict && (
                        <span className="status-badge bg-purple-100 text-purple-800 dark:bg-purple-900/30 dark:text-purple-400">
                          Conflict
                        </span>
                      )}
                      {isExcluded && (
                        <span className="status-badge bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400">
                          Excluded
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground mb-2">
                      <span className="font-mono truncate max-w-xs">{finding.file_path}</span>
                      {finding.line_start && <span>Lines {finding.line_start}{finding.line_end && `–${finding.line_end}`}</span>}
                      <span>Confidence: {finding.confidence}%</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-muted-foreground">
                    {isExpanded ? <ChevronUp className="h-5 w-5" /> : <ChevronDown className="h-5 w-5" />}
                  </div>
                </div>

                {isExpanded && (
                  <div className="px-4 pb-4 border-t border-border bg-accent/30">
                    <div className="space-y-4 mt-4 pt-4 border-t border-border">
                      <div>
                        <h5 className="font-medium mb-2">Description</h5>
                        <p className="text-sm text-muted-foreground">{finding.description}</p>
                      </div>
                      <div>
                        <h5 className="font-medium mb-2">Claim</h5>
                        <p className="text-sm text-muted-foreground bg-muted p-3 rounded">{finding.claim}</p>
                      </div>
                      {finding.evidence && finding.evidence.length > 0 && (
                        <div>
                          <h5 className="font-medium mb-2">Evidence</h5>
                          <div className="space-y-2">
                            {finding.evidence.map((evidence, idx) => (
                              <div key={idx} className="bg-muted p-3 rounded text-sm">
                                <div className="flex items-center gap-2 mb-1">
                                  <span className="text-xs font-medium text-muted-foreground">{evidence.type}</span>
                                  {evidence.tool && <span className="px-2 py-0.5 text-xs bg-primary/10 text-primary rounded">{evidence.tool}</span>}
                                </div>
                                <pre className="font-mono text-xs overflow-x-auto max-h-40 overflow-y-auto">{evidence.content}</pre>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                      {finding.recommendation && (
                        <div>
                          <h5 className="font-medium mb-2">Recommendation</h5>
                          <p className="text-sm text-muted-foreground bg-green-50 dark:bg-green-900/20 p-3 rounded border border-green-200 dark:border-green-800">{finding.recommendation}</p>
                        </div>
                      )}
                      <div className="flex gap-2">
                        <button onClick={() => handleViewCode(finding)} className="px-3 py-1.5 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-1">
                          <Code2 className="h-4 w-4" /> View Code
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Conflicts Summary */}
      {data.conflicts.length > 0 && (
        <div className="bg-card border border-border rounded-xl p-6">
          <h2 className="text-lg font-semibold mb-4">Conflicts ({data.conflicts.length})</h2>
          <div className="space-y-4">
            {data.conflicts.map((conflict, idx) => (
              <div key={idx} className="p-4 bg-muted/30 rounded-lg border border-border">
                <div className="flex items-center justify-between mb-2">
                  <h3 className="font-medium">{conflict.summary}</h3>
                  <span className={clsx('status-badge', conflictStatusColors[conflict.resolution_status])}>
                    {conflict.resolution_status.replace('_', ' ')}
                  </span>
                </div>
                <p className="text-sm text-muted-foreground mb-2">{conflict.decision}</p>
                <div className="flex flex-wrap gap-2">
                  {conflict.conflicting_agents.map((agent, i) => (
                    <span key={i} className="px-2 py-0.5 bg-muted rounded text-sm">{agent.replace('_', ' ')}</span>
                  ))}
                </div>
                {conflict.is_unresolved_security && (
                  <div className="mt-2 p-2 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-400 rounded text-sm">
                    <AlertCircle className="h-4 w-4 inline mr-1" />
                    <strong>Unresolved Security Concern</strong> - This conflict involves a security finding that could not be automatically resolved. Requires careful human review.
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Code Viewer Modal */}
      {codeView && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setCodeView(null)}>
          <div className="bg-card border border-border rounded-xl w-full max-w-4xl max-h-[80vh] flex flex-col" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between p-4 border-b border-border">
              <h3 className="font-semibold">{codeView.file}</h3>
              <button onClick={() => setCodeView(null)} className="p-2 hover:bg-accent rounded-lg">
                <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>
            <div className="flex-1 overflow-hidden">
              <MonacoEditor code={codeView.content} language="typescript" readOnly={true} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}