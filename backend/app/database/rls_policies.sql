-- codereview

-- Users table
CREATE TABLE cw_users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    github_user_id VARCHAR(100) UNIQUE NOT NULL,
    username VARCHAR(255) NOT NULL,
    email VARCHAR(255),
    avatar_url VARCHAR(500),
    access_token TEXT,
    refresh_token TEXT,
    token_expires_at TIMESTAMP WITH TIME ZONE,
    role VARCHAR(20) DEFAULT 'user' NOT NULL CHECK (role IN ('user', 'admin')),
    is_active BOOLEAN DEFAULT TRUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_users_github_user_id ON cw_users (github_user_id);
CREATE INDEX ix_cw_users_email ON cw_users (email);

-- Repositories table
CREATE TABLE cw_repositories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES cw_users(id) ON DELETE CASCADE,
    github_repository_id VARCHAR(100) UNIQUE NOT NULL,
    repository_name VARCHAR(255) NOT NULL,
    repository_owner VARCHAR(255) NOT NULL,
    full_name VARCHAR(500) NOT NULL,
    private BOOLEAN DEFAULT FALSE NOT NULL,
    default_branch VARCHAR(100) DEFAULT 'main' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_repositories_user_id ON cw_repositories (user_id);
CREATE INDEX ix_cw_repositories_full_name ON cw_repositories (full_name);

-- Review Sessions table
CREATE TYPE review_status AS ENUM (
    'pending', 'fetching_pr', 'analyzing_code', 'running_agents',
    'detecting_conflicts', 'resolving_conflicts', 'synthesizing',
    'awaiting_approval', 'approved', 'rejected', 'publishing',
    'published', 'failed'
);

CREATE TABLE cw_review_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES cw_users(id) ON DELETE CASCADE,
    repository_id UUID NOT NULL REFERENCES cw_repositories(id) ON DELETE CASCADE,
    pr_number INTEGER NOT NULL,
    pr_url VARCHAR(500) NOT NULL,
    commit_sha VARCHAR(100) NOT NULL,
    pr_title VARCHAR(500),
    pr_description TEXT,
    source_branch VARCHAR(255),
    target_branch VARCHAR(255),
    status review_status DEFAULT 'pending' NOT NULL,
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    UNIQUE (repository_id, pr_number)
);

CREATE INDEX ix_cw_review_sessions_user_id ON cw_review_sessions (user_id);
CREATE INDEX ix_cw_review_sessions_repository_id ON cw_review_sessions (repository_id);
CREATE INDEX ix_cw_review_sessions_status ON cw_review_sessions (status);
CREATE INDEX ix_cw_review_sessions_commit_sha ON cw_review_sessions (commit_sha);

-- Agent Findings table
CREATE TYPE agent_name AS ENUM (
    'bug_detection', 'security', 'performance', 'test_coverage',
    'code_analysis', 'synthesizer', 'conflict_resolution'
);

CREATE TYPE finding_category AS ENUM (
    'bug', 'security', 'performance', 'test_coverage',
    'code_style', 'documentation', 'architecture'
);

CREATE TYPE finding_severity AS ENUM (
    'critical', 'high', 'medium', 'low', 'info'
);

CREATE TABLE cw_agent_findings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    review_id UUID NOT NULL REFERENCES cw_review_sessions(id) ON DELETE CASCADE,
    agent_name agent_name NOT NULL,
    finding_id VARCHAR(100) NOT NULL,
    category finding_category NOT NULL,
    title VARCHAR(500) NOT NULL,
    description TEXT NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    line_start INTEGER,
    line_end INTEGER,
    severity finding_severity NOT NULL,
    confidence INTEGER NOT NULL CHECK (confidence >= 0 AND confidence <= 100),
    claim TEXT NOT NULL,
    evidence JSONB,
    recommendation TEXT,
    related_test VARCHAR(500),
    related_finding_ids JSONB,
    raw_output JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_agent_findings_review_id ON cw_agent_findings (review_id);
CREATE INDEX ix_cw_agent_findings_agent_name ON cw_agent_findings (agent_name);
CREATE INDEX ix_cw_agent_findings_severity ON cw_agent_findings (severity);
CREATE INDEX ix_cw_agent_findings_file_path ON cw_agent_findings (file_path);

-- Conflicts table
CREATE TYPE conflict_type AS ENUM (
    'contradictory_claims', 'overlapping_findings', 'different_severity', 'missing_evidence'
);

CREATE TYPE conflict_status AS ENUM (
    'detected', 'resolving', 'resolved', 'partially_resolved', 'unresolved'
);

CREATE TABLE cw_conflicts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    review_id UUID NOT NULL REFERENCES cw_review_sessions(id) ON DELETE CASCADE,
    conflict_id VARCHAR(100) UNIQUE NOT NULL,
    conflicting_finding_ids JSONB NOT NULL,
    conflict_type conflict_type NOT NULL,
    status conflict_status DEFAULT 'detected' NOT NULL,
    detected_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    resolved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_conflicts_review_id ON cw_conflicts (review_id);
CREATE INDEX ix_cw_conflicts_status ON cw_conflicts (status);

-- Conflict Resolutions table
CREATE TABLE cw_conflict_resolutions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conflict_id UUID UNIQUE NOT NULL REFERENCES cw_conflicts(id) ON DELETE CASCADE,
    supporting_evidence JSONB,
    opposing_evidence JSONB,
    verification_results JSONB,
    adjudicator_reasoning TEXT,
    decision TEXT NOT NULL,
    final_severity finding_severity,
    confidence INTEGER NOT NULL CHECK (confidence >= 0 AND confidence <= 100),
    resolution_status conflict_status NOT NULL,
    resolved_by VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_conflict_resolutions_conflict_id ON cw_conflict_resolutions (conflict_id);

-- Final Reviews table
CREATE TABLE cw_final_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    review_id UUID UNIQUE NOT NULL REFERENCES cw_review_sessions(id) ON DELETE CASCADE,
    review_data JSONB NOT NULL,
    severity_summary JSONB NOT NULL,
    total_findings INTEGER DEFAULT 0 NOT NULL,
    critical_count INTEGER DEFAULT 0 NOT NULL,
    high_count INTEGER DEFAULT 0 NOT NULL,
    medium_count INTEGER DEFAULT 0 NOT NULL,
    low_count INTEGER DEFAULT 0 NOT NULL,
    info_count INTEGER DEFAULT 0 NOT NULL,
    unresolved_conflicts INTEGER DEFAULT 0 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_final_reviews_review_id ON cw_final_reviews (review_id);

-- Approvals table
CREATE TYPE approval_status AS ENUM (
    'pending', 'approved', 'rejected', 'edited'
);

CREATE TABLE cw_approvals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    review_id UUID UNIQUE NOT NULL REFERENCES cw_review_sessions(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES cw_users(id) ON DELETE CASCADE,
    approval_status approval_status DEFAULT 'pending' NOT NULL,
    edited_review_data JSONB,
    rejection_reason TEXT,
    approved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
);

CREATE INDEX ix_cw_approvals_review_id ON cw_approvals (review_id);
CREATE INDEX ix_cw_approvals_user_id ON cw_approvals (user_id);

-- Enable Row Level Security (RLS)
ALTER TABLE cw_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_repositories ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_review_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_agent_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_conflicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_conflict_resolutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_final_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE cw_approvals ENABLE ROW LEVEL SECURITY;

-- RLS Policies (Users can only access their own records)
CREATE POLICY "Users view own profile" ON cw_users
    FOR SELECT USING (auth.uid() = id);

CREATE POLICY "Users update own profile" ON cw_users
    FOR UPDATE USING (auth.uid() = id);

CREATE POLICY "Users manage own repositories" ON cw_repositories
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users manage own review sessions" ON cw_review_sessions
    FOR ALL USING (auth.uid() = user_id);

CREATE POLICY "Users view own agent findings" ON cw_agent_findings
    FOR SELECT USING (
        review_id IN (SELECT id FROM cw_review_sessions WHERE user_id = auth.uid())
    );

CREATE POLICY "Users view own conflicts" ON cw_conflicts
    FOR SELECT USING (
        review_id IN (SELECT id FROM cw_review_sessions WHERE user_id = auth.uid())
    );

CREATE POLICY "Users view own conflict resolutions" ON cw_conflict_resolutions
    FOR SELECT USING (
        conflict_id IN (
            SELECT c.id FROM cw_conflicts c
            JOIN cw_review_sessions rs ON c.review_id = rs.id
            WHERE rs.user_id = auth.uid()
        )
    );

CREATE POLICY "Users view own final reviews" ON cw_final_reviews
    FOR SELECT USING (
        review_id IN (SELECT id FROM cw_review_sessions WHERE user_id = auth.uid())
    );

CREATE POLICY "Users manage own approvals" ON cw_approvals
    FOR ALL USING (auth.uid() = user_id);