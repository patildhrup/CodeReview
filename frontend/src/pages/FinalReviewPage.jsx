import { useState, useEffect } from 'react'
import { useReview } from '../context/ReviewContext'
import { 
  FileText, AlertCircle, CheckCircle, XCircle, HelpCircle, 
  Bug, Shield, Zap, TestTube, Code2, Copy, Download, Eye,
  ChevronDown, ChevronUp
} from 'lucide-react'
import { clsx } from 'clsx'
import { MonacoEditor } from '../components/MonacoEditor'

const severityColors = {
  critical: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
  high: 'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400',
  medium: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
  low: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400',
  info: 'bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-400',
}

const agentIcons = {
  bug_detection: <Bug className="h-4 w-4 text-red-500" />,
  security: <Shield className="h-4 w-4 text-orange-500" />,
  performance: <Zap className="h-4 w-4 text-yellow-500" />,
  test_coverage: <TestTube className="h-4 w-4 text-green-500" />,
}

const conflictStatusColors = {
  resolved: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-400',
  partially_resolved: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
  unresolved: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
}

export function FinalReviewPage() {
  const { finalReview, fetchFinalReview, currentReview } = useReview()
  const reviewId = window.location.pathname.split('/')[2]
  const [expandedFinding, setExpandedFinding] = useState(null)
  const [codeView, setCodeView] = useState(null)
  const [filterSeverity, setFilterSeverity] = useState('all')
  const [filterType, setFilterType] = useState('all')

  useEffect(() => {
    if (reviewId) {
      fetchFinalReview(reviewId)
    }
  }, [reviewId, fetchFinalReview])

  const data = finalReview?.review_data

  if (!data) {
    return (
      <div className="text-center py-12">
        <FileText className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
        <h2 className="text-xl font-bold mb-2">Final Review Not Available</h2>
        <p className="text-muted-foreground">The review is still being synthesized. Please check back shortly.</p>
      </div>
    )
  }

  const filteredFindings = data.findings.filter(f => {
    if (filterSeverity !== 'all' && f.severity !== filterSeverity) return false
    return true
  })

  const handleViewCode = (finding) => {
    setCodeView({
      file: finding.file_path,
      content: `// File: ${finding.file_path}\n// Lines ${finding.line_start}-${finding.line_end}\n\n// This would show the actual code from the PR\n// For demo purposes, showing placeholder\nfunction example() {\n  // Code around the finding location\n  const userInput = getUserInput();\n  const query = "SELECT * FROM users WHERE id = " + userInput;\n  executeQuery(query);\n}`
    })
  }

  return (
    <div className="space-y-6">
      {/* Header Summary */}
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 mb-6">
          <div>
            <h1 className="text-2xl font-bold">Final Review Summary</h1>
            <p className="text-muted-foreground">Generated on {new Date(data.generated_at).toLocaleString()}</p>
          </div>
          <div className="flex items-center gap-4">
            <span className={clsx('status-badge', `status-${data.overall_status}`)}>
              {data.overall_status.replace('_', ' ')}
            </span>
          </div>
        </div>

        {/* Stats Grid */}
        <div className="grid gap-4 md:grid-cols-6">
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
          <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.low)}>
            <div className="flex items-center justify-between">
              <div>
                <div className="text-3xl font-bold">{data.severity_summary.low || 0}</div>
                <div className="text-sm">Low</div>
              </div>
              <AlertCircle className="h-8 w-8 text-blue-500" />
            </div>
          </div>
          <div className={clsx('bg-card border border-border rounded-xl p-4', conflictStatusColors.unresolved)}>
            <div className="flex items-center justify-between">
              <div>
                <div className="text-3xl font-bold">{data.unresolved_conflicts_count}</div>
                <div className="text-sm">Unresolved Conflicts</div>
              </div>
              <HelpCircle className="h-8 w-8 text-red-500" />
            </div>
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-card border border-border rounded-xl p-4">
        <div className="flex flex-wrap gap-4">
          <select
            value={filterSeverity}
            onChange={(e) => setFilterSeverity(e.target.value)}
            className="px-3 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
          >
            <option value="all">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
            <option value="info">Info</option>
          </select>

          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="px-3 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
          >
            <option value="all">All</option>
            <option value="findings">Findings Only</option>
            <option value="conflicts">Conflicts Only</option>
          </select>
        </div>
      </div>

      {/* Findings */}
      {(filterType === 'all' || filterType === 'findings') && data.findings.length > 0 && (
        <div className="bg-card border border-border rounded-xl overflow-hidden">
          <div className="p-4 border-b border-border flex items-center justify-between">
            <h2 className="text-lg font-semibold">Findings ({filteredFindings.length})</h2>
          </div>
          <div className="divide-y divide-border">
            {filteredFindings.map((finding) => {
              const isExpanded = expandedFinding === finding.finding_id
              
              return (
                <div key={finding.finding_id} className={clsx('transition-colors', isExpanded && 'bg-accent/30')}>
                  <button
                    onClick={() => setExpandedFinding(prev => prev === finding.finding_id ? null : finding.finding_id)}
                    className="w-full p-4 flex items-start gap-4 text-left hover:bg-accent/50"
                  >
                    <div className={clsx('p-2 rounded-lg flex-shrink-0', severityColors[finding.severity])}>
                      {agentIcons[finding.agent_name] || <Code2 className="h-4 w-4" />}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <h4 className="font-medium truncate">{finding.title}</h4>
                        <span className={clsx('status-badge', `severity-${finding.severity}`)}>
                          {finding.severity}
                        </span>
                        {finding.is_from_conflict && (
                          <span className="status-badge bg-purple-100 text-purple-800 dark:bg-purple-900/30 dark:text-purple-400">
                            From Conflict
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground mb-2">
                        <span className="font-mono truncate max-w-xs">{finding.file_path}</span>
                        {finding.line_start && (
                          <span>Lines {finding.line_start}{finding.line_end && `–${finding.line_end}`}</span>
                        )}
                        <span>{finding.agent_name.replace('_', ' ')}</span>
                        <span>{finding.category}</span>
                        <span>Confidence: {finding.confidence}%</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 text-muted-foreground">
                      {isExpanded ? <ChevronUp className="h-5 w-5" /> : <ChevronDown className="h-5 w-5" />}
                    </div>
                  </button>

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
                                    {evidence.tool && (
                                      <span className="px-2 py-0.5 text-xs bg-primary/10 text-primary rounded">
                                        {evidence.tool}
                                      </span>
                                    )}
                                  </div>
                                  <pre className="font-mono text-xs overflow-x-auto max-h-40 overflow-y-auto">
                                    {evidence.content}
                                  </pre>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {finding.recommendation && (
                          <div>
                            <h5 className="font-medium mb-2">Recommendation</h5>
                            <p className="text-sm text-muted-foreground bg-green-50 dark:bg-green-900/20 p-3 rounded border border-green-200 dark:border-green-800">
                              {finding.recommendation}
                            </p>
                          </div>
                        )}

                        <div className="flex gap-2">
                          <button
                            onClick={() => handleViewCode(finding)}
                            className="px-3 py-1.5 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-1"
                          >
                            <Code2 className="h-4 w-4" />
                            View Code
                          </button>
                          <button
                            onClick={() => navigator.clipboard.writeText(JSON.stringify(finding, null, 2))}
                            className="px-3 py-1.5 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-1"
                          >
                            <Copy className="h-4 w-4" />
                            Copy JSON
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
      )}

      {/* Conflicts */}
      {(filterType === 'all' || filterType === 'conflicts') && data.conflicts.length > 0 && (
        <div className="bg-card border border-border rounded-xl overflow-hidden">
          <div className="p-4 border-b border-border">
            <h2 className="text-lg font-semibold">Conflicts ({data.conflicts.length})</h2>
          </div>
          <div className="divide-y divide-border p-4">
            {data.conflicts.map((conflict, idx) => (
              <div key={idx} className="mb-6 p-4 bg-muted/30 rounded-lg border border-border">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="font-medium">{conflict.summary}</h3>
                  <span className={clsx('status-badge', conflictStatusColors[conflict.resolution_status])}>
                    {conflict.resolution_status.replace('_', ' ')}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2 mb-3">
                  {conflict.conflicting_agents.map((agent, i) => (
                    <span key={i} className="flex items-center gap-1 px-2 py-0.5 bg-muted rounded">
                      {agentIcons[agent] || <span>{agent}</span>}
                      <span className="capitalize">{agent.replace('_', ' ')}</span>
                    </span>
                  ))}
                </div>
                <p className="text-sm text-muted-foreground mb-3">{conflict.decision}</p>
                <div className="grid gap-2 sm:grid-cols-3 text-sm">
                  <div><span className="text-muted-foreground">Confidence:</span> <span className="font-medium ml-1">{conflict.confidence}%</span></div>
                  <div><span className="text-muted-foreground">Type:</span> <span className="font-medium ml-1">{conflict.conflict_type.replace('_', ' ')}</span></div>
                  {conflict.is_unresolved_security && (
                    <div className="col-span-3">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400 rounded text-xs">
                        <AlertCircle className="h-3 w-3" />
                        Unresolved Security Concern - Requires Human Review
                      </span>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {(filterType === 'all' || filterType === 'findings') && data.findings.length === 0 && filterType !== 'conflicts' && (
        <div className="text-center py-12">
          <CheckCircle className="h-12 w-12 mx-auto text-green-500 mb-4" />
          <h2 className="text-xl font-bold mb-2">No Findings</h2>
          <p className="text-muted-foreground">The code review found no issues. Great job!</p>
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