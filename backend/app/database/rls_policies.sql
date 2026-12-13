-- Supabase Row Level Security (RLS) policies for CodeReview tables.
-- Run this script in the Supabase SQL Editor after tables are created.

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE repositories ENABLE ROW LEVEL SECURITY;
ALTER TABLE review_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE conflicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE conflict_resolutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE final_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE approvals ENABLE ROW LEVEL SECURITY;

-- Users can only read/update their own profile
CREATE POLICY users_select_own ON users
    FOR SELECT USING (auth.uid() = id);

CREATE POLICY users_update_own ON users
    FOR UPDATE USING (auth.uid() = id);

-- Repositories are scoped to the owning user
CREATE POLICY repositories_own ON repositories
    FOR ALL USING (auth.uid() = user_id);

-- Review sessions are scoped to the owning user
CREATE POLICY review_sessions_own ON review_sessions
    FOR ALL USING (auth.uid() = user_id);

-- Findings belong to a user's review session
CREATE POLICY agent_findings_own ON agent_findings
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM review_sessions rs
            WHERE rs.id = agent_findings.review_id AND rs.user_id = auth.uid()
        )
    );

-- Conflicts belong to a user's review session
CREATE POLICY conflicts_own ON conflicts
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM review_sessions rs
            WHERE rs.id = conflicts.review_id AND rs.user_id = auth.uid()
        )
    );

-- Conflict resolutions belong to a user's conflict -> review session
CREATE POLICY conflict_resolutions_own ON conflict_resolutions
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM conflicts c
            JOIN review_sessions rs ON rs.id = c.review_id
            WHERE c.id = conflict_resolutions.conflict_id AND rs.user_id = auth.uid()
        )
    );

-- Final reviews belong to a user's review session
CREATE POLICY final_reviews_own ON final_reviews
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM review_sessions rs
            WHERE rs.id = final_reviews.review_id AND rs.user_id = auth.uid()
        )
    );

-- Approvals are scoped to the user and their review session
CREATE POLICY approvals_own ON approvals
    FOR ALL USING (auth.uid() = user_id);
