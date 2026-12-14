# Design — Uncertainty, Accountability, and Security Guardrails

This document explains how CodeReview handles uncertainty in LLM-driven findings, how accountability is maintained across the multi-agent pipeline, and why security-dismissal decisions always require a human.

## 1. Uncertainty handling

CodeReview treats LLM output as a *proposal*, not ground truth. Uncertainty is managed at every stage with deterministic guardrails.

### 1.1 Structured outputs with bounded fields

Every specialist agent returns a Pydantic `AgentOutput` containing `AgentFinding`s with strict, bounded fields:

- `severity` ∈ {critical, high, medium, low, info}
- `confidence` ∈ [0, 100]
- `category` ∈ {bug, security, performance, test_coverage, code_style, documentation, architecture}
- `claim` — the agent's specific, falsifiable claim about code behavior
- `evidence[]` — code snippets, static-analysis results, test results, each tagged with `tool` and `rule_id`

The LLM is invoked through `langchain-nvidia-ai-endpoints` (`ChatNVIDIA`) with `PydanticOutputParser`, so malformed output is rejected before it reaches the pipeline.

### 1.2 LLM failure → deterministic fallback, not silent failure

If the NVIDIA LLM is unavailable or returns an error, each agent degrades gracefully:

- **CodeAnalysisAgent**: falls back to Tree-sitter deterministic extraction of changed functions/classes/imports; sets `metadata["llm"] = "unavailable"`.
- **SecurityAgent**: reports tool-backed findings (Semgrep/Bandit/Ruff) directly; sets `metadata["llm"] = "failed"`.
- **TestCoverageAgent**: reports pytest `--junitxml` results directly; sets `metadata["llm"] = "failed"`.

This means an LLM outage still produces actionable findings, just without LLM-generated narrative.

### 1.3 Confidence scores and severity

Each finding carries a `confidence` (0–100) assigned by the producing agent. The synthesizer uses confidence + severity to prioritize the final review (`severity_summary` counts critical/high/medium/low/info). Low-confidence findings are still reported but ranked lower; high-severity security findings are never suppressed by low confidence.

### 1.4 Conflict resolution is evidence-grounded, not opinion-based

When two agents disagree, the adjudicator does not simply pick the higher-confidence agent. It re-runs deterministic tools (Semgrep, Bandit, Ruff, pytest) against only the disputed line ranges and records `verification_results` (`passed`, `output`, `tool`, `rule_id`). The `adjudicator_reasoning` must cite specific evidence. The conflict type is re-evaluated — e.g., a `different_severity` label may be corrected to `overlapping_findings` when the agents are rating different attributes.

## 2. Accountability

Accountability means every decision in the pipeline is attributable to a specific agent, tool, or human, with a durable audit trail in Supabase.

### 2.1 Agent attribution

Every `AgentFinding` carries `agent_name` (one of `bug_detection`, `security`, `performance`, `test_coverage`, `code_analysis`). Every `SynthesizedFinding` in the final review carries `agent_name` and `conflict_resolution_status` so reviewers can trace a finding back to its origin and see whether it was involved in a conflict.

### 2.2 Evidence traceability

Each finding's `evidence[]` items are tagged with `type` (code_snippet, test_result, static_analysis, documentation, pattern_match), `tool` (semgrep, bandit, ruff, pytest, source_code), and `rule_id` where applicable. This lets a human reviewer jump from a final-review finding to the exact tool output that produced it.

### 2.3 Conflict resolution audit trail

Each `ConflictResolutionOutput` records:

- `supporting_evidence` and `opposing_evidence` (the evidence each side presented)
- `verification_results` (deterministic tool re-runs on the disputed range)
- `adjudicator_reasoning` (the LLM's written justification)
- `decision`, `final_severity`, `confidence`, `resolution_status` (resolved / partially_resolved / unresolved)
- `resolved_by` (adjudicator or human)

These are persisted to `cw_conflict_resolutions` so the reasoning behind every conflict outcome is reviewable after the fact.

### 2.4 Database persistence and RLS

All entities are persisted to Supabase PostgreSQL tables with the `cw_` prefix (`cw_users`, `cw_repositories`, `cw_review_sessions`, `cw_agent_findings`, `cw_conflicts`, `cw_conflict_resolutions`, `cw_final_reviews`, `cw_approvals`). Enums use explicit PostgreSQL types (`review_status`, `agent_name`, `finding_category`, `finding_severity`, `conflict_type`, `conflict_status`, `approval_status`); `role` is VARCHAR with a `('user','admin')` CHECK. Row-level security policies are defined in `backend/app/database/rls_policies.sql`.

### 2.5 Commit immutability check

Before publishing, `publish_review` re-verifies that the PR head commit has not changed since analysis (`verify_commit_unchanged`). If it changed, publishing is rejected with HTTP 409, preventing stale reviews from being posted to a moved PR.

## 3. Why security dismissals require a human

### 3.1 The guardrail

Automated adjudication may **confirm or escalate** security findings but can never **dismiss** them. This is implemented in `_enforce_security_safety` in `conflict_resolution.py`:

- If a non-security agent's finding contradicts a security finding on the same range, the security finding is retained.
- If the adjudicator attempts to dismiss a security finding, the dismissal is converted to `unresolved`, severity is clamped to the highest security finding in the conflict, and the item is routed to human review.
- Unresolved security findings appear in the final review with `is_unresolved_security = true` and count toward `unresolved_conflicts_count`.

### 3.2 Rationale

1. **False negatives are costly.** A security tool (Semgrep/Bandit) flagging `eval()` with user input is deterministic and high-signal. An LLM bug agent calling it "safe" is a classic false negative. Letting the LLM override tool evidence would silently introduce vulnerabilities.

2. **LLMs hallucinate safety.** Language models are prone to rationalizing insecure code as "correct for valid input" (see the case study: bug detection claimed `eval(user_id)` was safe because "it returns a value"). Security decisions cannot rest on probabilistic LLM judgment.

3. **Human accountability for risk acceptance.** Dismissing a security finding is a risk-acceptance decision. That accountability belongs to a human reviewer, not an automated agent. The system therefore escalates rather than auto-resolves.

4. **Defense in depth.** Even if the LLM adjudicator is wrong, the security finding remains visible in the final review at high severity, so a human can still act on it.

### 3.3 What a human should do with an unresolved security finding

- Review the supporting `evidence[]` (semgrep rule, bandit rule_id, line range).
- Confirm the vulnerability or mark it a false positive with a written rationale.
- If confirmed, require remediation before merge; the finding blocks clean approval unless the human explicitly accepts the risk.

## 4. Summary of guarantees

| Property | Mechanism |
|----------|-----------|
| No silent LLM failure | Deterministic fallback in every agent; `metadata["llm"]` status reported |
| No unsupported final finding | Every finding carries claim + `evidence[]`; unverifiable claims are not promoted |
| Conflict decisions are attributable | `adjudicator_reasoning` + `verification_results` persisted per conflict |
| Security never auto-dismissed | `_enforce_security_safety` guardrail; unresolved → human review |
| No publishing without approval | `publish_review` requires explicit `APPROVED`/`EDITED` approval record |
| No stale publishing | Commit-unchanged re-verification before GitHub POST |
| Full audit trail | All agents, conflicts, resolutions, approvals persisted to `cw_*` Supabase tables |
