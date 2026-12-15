import { useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { useReview } from '../context/ReviewContext'
import { 
  Bug, Shield, Zap, TestTube, Loader2, CheckCircle, XCircle, 
  AlertCircle, Clock, Brain, Search, Eye, Code2 
} from 'lucide-react'
import { clsx } from 'clsx'

const agentConfig = {
  bug_detection: { label: 'Bug Detection', icon: Bug, color: 'text-red-500', bg: 'bg-red-500/10', desc: 'Logical errors, null checks, edge cases' },
  security: { label: 'Security', icon: Shield, color: 'text-orange-500', bg: 'bg-orange-500/10', desc: 'SQL injection, auth flaws, secrets' },
  performance: { label: 'Performance', icon: Zap, color: 'text-yellow-500', bg: 'bg-yellow-500/10', desc: 'N+1 queries, inefficient loops, memory' },
  test_coverage: { label: 'Test Coverage', icon: TestTube, color: 'text-green-500', bg: 'bg-green-500/10', desc: 'Missing tests, edge cases, quality' },
}

const statusConfig = {
  pending: { label: 'Pending', icon: <Clock className="h-4 w-4" />, color: 'text-gray-500' },
  running: { label: 'Running', icon: <Loader2 className="h-4 w-4 animate-spin" />, color: 'text-blue-500' },
  completed: { label: 'Completed', icon: <CheckCircle className="h-4 w-4" />, color: 'text-green-500' },
  failed: { label: 'Failed', icon: <XCircle className="h-4 w-4" />, color: 'text-red-500' },
}

export function AgentMonitoringPage() {
  const { reviewId } = useParams()
  const { progress, fetchProgress, agents: reviewAgents } = useReview()

  useEffect(() => {
    if (reviewId) {
      fetchProgress(reviewId)
    }
  }, [reviewId, fetchProgress])

  const agents = progress?.agents || reviewAgents || [
    { agent_name: 'bug_detection', status: 'pending', progress: 0, findings_count: 0 },
    { agent_name: 'security', status: 'pending', progress: 0, findings_count: 0 },
    { agent_name: 'performance', status: 'pending', progress: 0, findings_count: 0 },
    { agent_name: 'test_coverage', status: 'pending', progress: 0, findings_count: 0 },
  ]

  return (
    <div className="space-y-6">
      {/* Overall Progress */}
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold">Overall Progress</h2>
          <span className="text-sm text-muted-foreground">
            {progress?.overall_progress || 0}% complete
          </span>
        </div>
        <div className="h-3 bg-muted rounded-full overflow-hidden">
          <div 
            className={clsx(
              'h-full transition-all duration-500',
              progress?.status === 'failed' ? 'bg-red-500' : 'bg-primary',
              progress?.overall_progress > 0 && progress?.overall_progress < 100 && progress?.status !== 'failed' && 'animate-pulse'
            )}
            style={{ width: `${progress?.overall_progress || 0}%` }}
            role="progressbar"
            aria-valuenow={progress?.overall_progress || 0}
            aria-valuemin={0}
            aria-valuemax={100}
          />
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          Current step: {progress?.current_step?.replace(/_/g, ' ') || 'Initializing...'}
        </p>
      </div>

      {/* Agent Cards */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {agents.map((agent) => {
          const config = agentConfig[agent.agent_name]
          const status = statusConfig[agent.status]
          const Icon = config?.icon || Brain
          
          return (
            <div 
              key={agent.agent_name} 
              className={clsx(
                'bg-card border border-border rounded-xl p-6 transition-all',
                agent.status === 'running' && 'ring-2 ring-primary ring-offset-2 ring-offset-background'
              )}
            >
              <div className="flex items-start justify-between mb-4">
                <div className={clsx('p-3 rounded-xl', config?.bg || 'bg-muted')}>
                  <Icon className={clsx('h-6 w-6', config?.color || 'text-muted-foreground')} />
                </div>
                <div className={clsx('status-badge', `status-${agent.status}`)}>
                  {status.icon}
                  {status.label}
                </div>
              </div>

              <h3 className="font-semibold text-lg mb-1">{config?.label || agent.agent_name}</h3>
              <p className="text-sm text-muted-foreground mb-4">{config?.desc || 'Analyzing code changes'}</p>

              {/* Progress Bar */}
              <div className="mb-3">
                <div className="flex justify-between text-xs mb-1">
                  <span>Progress</span>
                  <span>{agent.progress}%</span>
                </div>
                <div className="h-2 bg-muted rounded-full overflow-hidden">
                  <div 
                    className={clsx(
                      'h-full rounded-full transition-all duration-300',
                      agent.status === 'running' ? 'bg-primary' : 
                      agent.status === 'completed' ? 'bg-green-500' :
                      agent.status === 'failed' ? 'bg-red-500' : 'bg-muted-foreground/30'
                    )}
                    style={{ width: `${agent.progress}%` }}
                  />
                </div>
              </div>

              {/* Findings Count */}
              <div className="flex items-center justify-between pt-3 border-t border-border">
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Search className="h-4 w-4" />
                  <span>{agent.findings_count} findings</span>
                </div>
                {agent.status === 'completed' && agent.findings_count > 0 && (
                  <span className="text-xs text-primary font-medium">View findings →</span>
                )}
              </div>

              {agent.error && (
                <div className="mt-3 p-3 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-400 rounded-lg text-sm">
                  <AlertCircle className="h-4 w-4 inline mr-1" />
                  {agent.error}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Details Section */}
      <div className="bg-card border border-border rounded-xl p-6">
        <h2 className="text-lg font-semibold mb-4">Agent Responsibilities</h2>
        <div className="grid gap-4 md:grid-cols-2">
          {Object.entries(agentConfig).map(([key, config]) => {
            const Icon = config.icon
            const agent = agents.find(a => a.agent_name === key)
            return (
              <div key={key} className="p-4 bg-muted/50 rounded-lg">
                <div className="flex items-start gap-3">
                  <div className={clsx('p-2 rounded-lg', config.bg)}>
                    <Icon className={clsx('h-5 w-5', config.color)} />
                  </div>
                  <div>
                    <h4 className="font-medium">{config.label}</h4>
                    <p className="text-sm text-muted-foreground">{config.desc}</p>
                    <div className="mt-2 flex items-center gap-2 text-xs">
                      <span className={clsx('px-2 py-0.5 rounded', agent?.status === 'completed' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-700')}>
                        {agent?.status || 'pending'}
                      </span>
                      {agent && agent.findings_count > 0 && (
                        <span className="px-2 py-0.5 rounded bg-primary/10 text-primary">
                          {agent.findings_count} findings
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}