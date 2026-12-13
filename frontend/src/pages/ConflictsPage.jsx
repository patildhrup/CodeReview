import { useState, useEffect } from 'react'
import { useReview } from '../context/ReviewContext'
import { 
  AlertTriangle, Shield, Bug, Zap, TestTube, Search, ChevronDown, ChevronUp,
  CheckCircle, XCircle, HelpCircle, FileText, Code2, Scale, Eye, Copy
} from 'lucide-react'
import { clsx } from 'clsx'
import { MonacoEditor } from '../components/MonacoEditor'

const conflictTypeConfig = {
  contradictory_claims: { label: 'Contradictory Claims', icon: <Scale className="h-4 w-4" />, color: 'text-red-500' },
  overlapping_findings: { label: 'Overlapping Findings', icon: <FileText className="h-4 w-4" />, color: 'text-blue-500' },
  different_severity: { label: 'Different Severity', icon: <AlertTriangle className="h-4 w-4" />, color: 'text-orange-500' },
  missing_evidence: { label: 'Missing Evidence', icon: <HelpCircle className="h-4 w-4" />, color: 'text-yellow-500' },
}

const statusConfig = {
  detected: { label: 'Detected', icon: <AlertTriangle className="h-4 w-4" />, color: 'text-blue-500', bg: 'bg-blue-100 dark:bg-blue-900/30' },
  resolving: { label: 'Resolving', icon: <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none"/><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"/></svg>, color: 'text-purple-500', bg: 'bg-purple-100 dark:bg-purple-900/30' },
  resolved: { label: 'Resolved', icon: <CheckCircle className="h-4 w-4" />, color: 'text-green-500', bg: 'bg-green-100 dark:bg-green-900/30' },
  partially_resolved: { label: 'Partially Resolved', icon: <HelpCircle className="h-4 w-4" />, color: 'text-yellow-500', bg: 'bg-yellow-100 dark:bg-yellow-900/30' },
  unresolved: { label: 'Unresolved', icon: <XCircle className="h-4 w-4" />, color: 'text-red-500', bg: 'bg-red-100 dark:bg-red-900/30' },
}

const agentIcons = {
  bug_detection: <Bug className="h-4 w-4 text-red-500" />,
  security: <Shield className="h-4 w-4 text-orange-500" />,
  performance: <Zap className="h-4 w-4 text-yellow-500" />,
  test_coverage: <TestTube className="h-4 w-4 text-green-500" />,
}

const severityColors = {
  critical: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400',
  high: 'bg-orange-100 text-orange-800 dark:bg-orange-900/30 dark:text-orange-400',
  medium: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/30 dark:text-yellow-400',
  low: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-400',
  info: 'bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-400',
}

export function ConflictsPage() {
  const { conflicts, conflictResolutions, fetchConflicts, currentReview } = useReview()
  const reviewId = window.location.pathname.split('/')[2]
  const [selectedConflict, setSelectedConflict] = useState(null)
  const [codeView, setCodeView] = useState(null)

  useEffect(() => {
    if (reviewId) {
      fetchConflicts(reviewId)
    }
  }, [reviewId, fetchConflicts])

  const getResolution = (conflictId) => {
    return conflictResolutions.find(r => r.conflict_id === conflictId)
  }

  const getConflictAgents = (conflict) => {
    return conflict.conflicting_finding_ids.map(id => id.split('_')[0]).filter(Boolean)
  }

  if (conflicts.length === 0) {
    return (
      <div className="space-y-6">
        <div className="text-center py-12">
          <CheckCircle className="h-16 w-16 mx-auto text-green-500 mb-4" />
          <h2 className="text-2xl font-bold mb-2">No Conflicts Detected</h2>
          <p className="text-muted-foreground">All specialist agents agreed on their findings. No contradictory claims were identified.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Summary */}
      <div className="grid gap-4 md:grid-cols-4">
        <div className="bg-card border border-border rounded-xl p-6">
          <div className="text-3xl font-bold text-foreground">{conflicts.length}</div>
          <div className="text-sm text-muted-foreground">Total Conflicts</div>
        </div>
        <div className="bg-card border border-border rounded-xl p-6">
          <div className="text-3xl font-bold text-red-500">
            {conflicts.filter(c => getResolution(c.id)?.resolution_status === 'unresolved').length}
          </div>
          <div className="text-sm text-muted-foreground">Unresolved</div>
        </div>
        <div className="bg-card border border-border rounded-xl p-6">
          <div className="text-3xl font-bold text-yellow-500">
            {conflicts.filter(c => getResolution(c.id)?.resolution_status === 'partially_resolved').length}
          </div>
          <div className="text-sm text-muted-foreground">Partially Resolved</div>
        </div>
        <div className="bg-card border border-border rounded-xl p-6">
          <div className="text-3xl font-bold text-green-500">
            {conflicts.filter(c => getResolution(c.id)?.resolution_status === 'resolved').length}
          </div>
          <div className="text-sm text-muted-foreground">Resolved</div>
        </div>
      </div>

      {/* Conflicts List */}
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        <div className="p-4 border-b border-border">
          <h2 className="text-lg font-semibold">Detected Conflicts</h2>
        </div>
        <div className="divide-y divide-border">
          {conflicts.map((conflict) => {
            const resolution = getResolution(conflict.id)
            const typeConfig = conflictTypeConfig[conflict.conflict_type]
            const status = statusConfig[conflict.status]
            const TypeIcon = typeConfig.icon
            const agents = getConflictAgents(conflict)
            
            return (
              <div key={conflict.id} className="p-4 hover:bg-accent/50 transition-colors">
                <div className="flex items-start gap-4">
                  <div className={clsx('p-3 rounded-xl', status.bg)}>
                    {status.icon}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-2">
                      <h3 className="font-medium">{typeConfig.label}</h3>
                      <span className={clsx('status-badge', status.bg.replace('bg-', '').replace('dark:bg-', 'dark:'))}>
                        {status.icon}
                        {status.label}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground mb-2">{conflict.description}</p>
                    <div className="flex flex-wrap items-center gap-3 text-sm">
                      <span className="text-muted-foreground">Agents:</span>
                      {agents.map((agent, idx) => (
                        <span key={idx} className="flex items-center gap-1 px-2 py-0.5 bg-muted rounded">
                          {agentIcons[agent] || <span>{agent}</span>}
                          <span className="capitalize">{agent.replace('_', ' ')}</span>
                        </span>
                      ))}
                      {conflict.code_location && (
                        <span className="font-mono text-muted-foreground">
                          {conflict.code_location.file_path}:{conflict.code_location.line_start}–{conflict.code_location.line_end}
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    onClick={() => setSelectedConflict(conflict)}
                    className="px-3 py-1.5 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-1"
                  >
                    <Eye className="h-4 w-4" />
                    Details
                  </button>
                </div>

                {resolution && (
                  <div className="mt-4 pt-4 border-t border-border bg-muted/30 rounded-lg p-4">
                    <div className="flex items-center justify-between mb-3">
                      <h4 className="font-medium">Resolution</h4>
                      <span className={clsx('status-badge', statusConfig[resolution.resolution_status].bg)}>
                        {statusConfig[resolution.resolution_status].icon}
                        {statusConfig[resolution.resolution_status].label}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground mb-3">{resolution.decision}</p>
                    <div className="grid gap-2 sm:grid-cols-3 text-sm">
                      <div>
                        <span className="text-muted-foreground">Confidence:</span>
                        <span className="font-medium ml-1">{resolution.confidence}%</span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Final Severity:</span>
                        <span className={clsx('ml-1 px-2 py-0.5 rounded text-xs', resolution.final_severity && severityColors[resolution.final_severity])}>
                          {resolution.final_severity || 'N/A'}
                        </span>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Resolved by:</span>
                        <span className="font-medium ml-1 capitalize">{resolution.resolved_by}</span>
                      </div>
                    </div>
                    {resolution.adjudicator_reasoning && (
                      <details className="mt-3">
                        <summary className="text-sm text-primary cursor-pointer">Adjudicator Reasoning</summary>
                        <p className="mt-2 text-sm text-muted-foreground">{resolution.adjudicator_reasoning}</p>
                      </details>
                    )}
                    {resolution.verification_results && resolution.verification_results.length > 0 && (
                      <details className="mt-3">
                        <summary className="text-sm text-primary cursor-pointer">Verification Results</summary>
                        <div className="mt-2 space-y-2">
                          {resolution.verification_results.map((v, idx) => (
                            <div key={idx} className="text-xs font-mono bg-muted p-2 rounded">
                              <div className="flex items-center gap-2">
                                <span className="font-medium">{v.tool}</span>
                                <span className={clsx('px-1.5 py-0.5 rounded text-xs', v.passed ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700')}>
                                  {v.passed ? 'Passed' : 'Failed'}
                                </span>
                              </div>
                              <pre className="mt-1 max-h-20 overflow-auto">{v.output?.slice(0, 500)}</pre>
                            </div>
                          ))}
                        </div>
                      </details>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Conflict Detail Modal */}
      {selectedConflict && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setSelectedConflict(null)}>
          <div className="bg-card border border-border rounded-xl w-full max-w-4xl max-h-[90vh] flex flex-col" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between p-4 border-b border-border">
              <h3 className="font-semibold">Conflict Details</h3>
              <button onClick={() => setSelectedConflict(null)} className="p-2 hover:bg-accent rounded-lg">
                <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4">
              <div className="space-y-6">
                {/* Conflict Info */}
                <div>
                  <h4 className="font-medium mb-3">Conflict Information</h4>
                  <dl className="grid gap-2 sm:grid-cols-2 text-sm">
                    <div><dt className="text-muted-foreground">Type</dt><dd className="font-medium">{conflictTypeConfig[selectedConflict.conflict_type].label}</dd></div>
                    <div><dt className="text-muted-foreground">Status</dt><dd className="font-medium">{statusConfig[selectedConflict.status].label}</dd></div>
                    <div><dt className="text-muted-foreground">Detected</dt><dd className="font-medium">{new Date(selectedConflict.detected_at).toLocaleString()}</dd></div>
                    <div><dt className="text-muted-foreground">Agents</dt><dd className="font-medium">{getConflictAgents(selectedConflict).map(a => a.replace('_', ' ')).join(', ')}</dd></div>
                  </dl>
                </div>

                {/* Conflicting Findings */}
                <div>
                  <h4 className="font-medium mb-3">Conflicting Findings</h4>
                  <div className="space-y-3">
                    {selectedConflict.conflicting_finding_ids.map((findingId, idx) => {
                      const finding = currentReview?.findings?.find(f => f.finding_id === findingId)
                      if (!finding) return null
                      return (
                        <div key={idx} className="p-4 bg-muted/50 rounded-lg border border-border">
                          <div className="flex items-center gap-2 mb-2">
                            {agentIcons[finding.agent_name]}
                            <span className="font-medium">{finding.agent_name.replace('_', ' ')}</span>
                            <span className={clsx('status-badge', `severity-${finding.severity}`)}>{finding.severity}</span>
                          </div>
                          <p className="text-sm text-muted-foreground">{finding.claim}</p>
                          {finding.evidence && finding.evidence.map((e, i) => (
                            <div key={i} className="mt-2 text-xs font-mono bg-muted p-2 rounded">
                              {e.content.slice(0, 200)}
                            </div>
                          ))}
                        </div>
                      )
                    })}
                  </div>
                </div>

                {/* Resolution Details */}
                {getResolution(selectedConflict.id) && (
                  <div>
                    <h4 className="font-medium mb-3">Resolution Details</h4>
                    <div className="space-y-3">
                      <div>
                        <dt className="text-muted-foreground text-sm">Decision</dt>
                        <dd className="mt-1 p-3 bg-muted rounded">{getResolution(selectedConflict.id)?.decision}</dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground text-sm">Reasoning</dt>
                        <dd className="mt-1 p-3 bg-muted rounded">{getResolution(selectedConflict.id)?.adjudicator_reasoning}</dd>
                      </div>
                    </div>
                  </div>
                )}

                {/* Source Code Context */}
                {selectedConflict.code_location && (
                  <div>
                    <h4 className="font-medium mb-3">Source Code Context</h4>
                    <button
                      onClick={() => setCodeView({
                        file: selectedConflict.code_location.file_path,
                        content: `// File: ${selectedConflict.code_location.file_path}\n// Lines ${selectedConflict.code_location.line_start}–${selectedConflict.code_location.line_end}\n\n// This would show the actual code from the PR\n// For demo purposes, showing placeholder\nfunction example() {\n  // Code around the finding location\n  const userInput = getUserInput();\n  const query = "SELECT * FROM users WHERE id = " + userInput;\n  executeQuery(query);\n}`
                      })}
                      className="px-3 py-1.5 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-1"
                    >
                      <Code2 className="h-4 w-4" />
                      View Code in Editor
                    </button>
                  </div>
                )}
              </div>
            </div>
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