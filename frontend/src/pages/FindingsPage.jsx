import { useState, useEffect } from 'react'
import { useReview } from '../context/ReviewContext'
import { 
  Filter, Search, ChevronDown, ChevronUp, Bug, Shield, Zap, TestTube,
  FileText, AlertCircle, Eye, Code2, Download, Copy
} from 'lucide-react'
import { clsx } from 'clsx'
import { MonacoEditor } from '../components/MonacoEditor'

const severityOrder = { critical: 5, high: 4, medium: 3, low: 2, info: 1 }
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

export function FindingsPage() {
  const { findings, fetchFindings, currentReview } = useReview()
  const reviewId = window.location.pathname.split('/')[2]
  const [filteredFindings, setFilteredFindings] = useState([])
  const [searchTerm, setSearchTerm] = useState('')
  const [severityFilter, setSeverityFilter] = useState('all')
  const [agentFilter, setAgentFilter] = useState('all')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [sortBy, setSortBy] = useState('severity')
  const [sortOrder, setSortOrder] = useState('desc')
  const [expandedFinding, setExpandedFinding] = useState(null)
  const [codeView, setCodeView] = useState(null)

  useEffect(() => {
    if (reviewId) {
      fetchFindings(reviewId)
    }
  }, [reviewId, fetchFindings])

  useEffect(() => {
    let result = [...findings]

    if (searchTerm) {
      const term = searchTerm.toLowerCase()
      result = result.filter(f => 
        f.title.toLowerCase().includes(term) ||
        f.description.toLowerCase().includes(term) ||
        f.file_path.toLowerCase().includes(term) ||
        f.claim.toLowerCase().includes(term)
      )
    }

    if (severityFilter !== 'all') {
      result = result.filter(f => f.severity === severityFilter)
    }

    if (agentFilter !== 'all') {
      result = result.filter(f => f.agent_name === agentFilter)
    }

    if (categoryFilter !== 'all') {
      result = result.filter(f => f.category === categoryFilter)
    }

    result.sort((a, b) => {
      let aVal, bVal
      switch (sortBy) {
        case 'severity':
          aVal = severityOrder[a.severity]
          bVal = severityOrder[b.severity]
          break
        case 'file':
          aVal = a.file_path
          bVal = b.file_path
          break
        case 'agent':
          aVal = a.agent_name
          bVal = b.agent_name
          break
      }
      if (aVal < bVal) return sortOrder === 'asc' ? -1 : 1
      if (aVal > bVal) return sortOrder === 'asc' ? 1 : -1
      return 0
    })

    setFilteredFindings(result)
  }, [findings, searchTerm, severityFilter, agentFilter, categoryFilter, sortBy, sortOrder])

  const toggleExpand = (findingId) => {
    setExpandedFinding(prev => prev === findingId ? null : findingId)
  }

  const handleViewCode = (finding) => {
    // In a real app, fetch the file content from the backend
    setCodeView({
      file: finding.file_path,
      content: `// File: ${finding.file_path}\n// Lines ${finding.line_start}-${finding.line_end}\n\n// This would show the actual code from the PR\n// For demo purposes, showing placeholder\nfunction example() {\n  // Code around the finding location\n  const userInput = getUserInput();\n  const query = "SELECT * FROM users WHERE id = " + userInput;\n  executeQuery(query);\n}`
    })
  }

  const getSeverityStats = () => {
    const stats = { critical: 0, high: 0, medium: 0, low: 0, info: 0 }
    findings.forEach(f => stats[f.severity]++)
    return stats
  }

  const stats = getSeverityStats()

  return (
    <div className="space-y-6">
      {/* Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="bg-card border border-border rounded-xl p-4">
          <div className="text-3xl font-bold text-foreground">{findings.length}</div>
          <div className="text-sm text-muted-foreground">Total Findings</div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.critical)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{stats.critical}</div>
              <div className="text-sm">Critical</div>
            </div>
            <AlertCircle className="h-8 w-8 text-red-500" />
          </div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.high)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{stats.high}</div>
              <div className="text-sm">High</div>
            </div>
            <AlertCircle className="h-8 w-8 text-orange-500" />
          </div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.medium)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{stats.medium}</div>
              <div className="text-sm">Medium</div>
            </div>
            <AlertCircle className="h-8 w-8 text-yellow-500" />
          </div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.low)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{stats.low}</div>
              <div className="text-sm">Low</div>
            </div>
            <AlertCircle className="h-8 w-8 text-blue-500" />
          </div>
        </div>
        <div className={clsx('bg-card border border-border rounded-xl p-4', severityColors.info)}>
          <div className="flex items-center justify-between">
            <div>
              <div className="text-3xl font-bold">{stats.info}</div>
              <div className="text-sm">Info</div>
            </div>
            <AlertCircle className="h-8 w-8 text-gray-500" />
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-card border border-border rounded-xl p-4">
        <div className="flex flex-col lg:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search findings..."
              className="w-full pl-10 pr-4 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
            />
          </div>
          
          <div className="flex flex-wrap gap-2">
            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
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
              value={agentFilter}
              onChange={(e) => setAgentFilter(e.target.value)}
              className="px-3 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
            >
              <option value="all">All Agents</option>
              <option value="bug_detection">Bug Detection</option>
              <option value="security">Security</option>
              <option value="performance">Performance</option>
              <option value="test_coverage">Test Coverage</option>
            </select>

            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="px-3 py-2 border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary text-sm"
            >
              <option value="all">All Categories</option>
              <option value="bug">Bug</option>
              <option value="security">Security</option>
              <option value="performance">Performance</option>
              <option value="test_coverage">Test Coverage</option>
              <option value="code_style">Code Style</option>
              <option value="documentation">Documentation</option>
              <option value="architecture">Architecture</option>
            </select>

            <button
              onClick={() => {
                setSortOrder(prev => prev === 'asc' ? 'desc' : 'asc')
              }}
              className="px-3 py-2 border border-border rounded-lg bg-background hover:bg-accent transition-colors text-sm flex items-center gap-1"
            >
              Sort by {sortBy}
              {sortOrder === 'asc' ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </div>

      {/* Findings List */}
      <div className="bg-card border border-border rounded-xl overflow-hidden">
        {filteredFindings.length === 0 ? (
          <div className="p-12 text-center">
            <FileText className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
            <h3 className="text-lg font-medium text-foreground mb-2">No findings match your filters</h3>
            <p className="text-muted-foreground">Try adjusting your search or filter criteria</p>
          </div>
        ) : (
          <div className="divide-y divide-border">
            {filteredFindings.map((finding) => {
              const isExpanded = expandedFinding === finding.finding_id
              const Icon = agentIcons[finding.agent_name] || <Code2 className="h-4 w-4" />
              
              return (
                <div key={finding.finding_id} className={clsx('transition-colors', isExpanded && 'bg-accent/30')}>
                  <button
                    onClick={() => toggleExpand(finding.finding_id)}
                    className="w-full p-4 flex items-start gap-4 text-left hover:bg-accent/50"
                  >
                    <div className={clsx('p-2 rounded-lg flex-shrink-0', severityColors[finding.severity])}>
                      <Icon />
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
        )}
      </div>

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
              <MonacoEditor 
                code={codeView.content} 
                language="typescript" 
                readOnly={true}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}