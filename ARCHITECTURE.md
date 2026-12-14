# Architecture — CodeReview AI Pull Request Reviewer

This document describes the system architecture with a Mermaid diagram and a step-by-step flow description.

## Mermaid diagram

```mermaid
flowchart TD
    %% Actors
    User[("User / Human Reviewer")]
    GitHub[("GitHub")]
    Supabase[("Supabase<br/>PostgreSQL cw_* tables")]
    NVIDIA[("NVIDIA NIM<br/>langchain-nvidia-ai-endpoints")]

    %% Entry
    subgraph Ingest ["1. Fetch PR"]
        A[POST /api/v1/reviews<br/>create review session] --> B[fetch_pr_node<br/>GitHubClient.get_pr_files]
        B --> C[verify_commit_unchanged<br/>head SHA pinned]
    end

    subgraph CodeAnalysis ["2. Code analysis — Tree-sitter"]
        C --> D[analyze_code_node<br/>CodeAnalysisAgent]
        D --> D1[tree-sitter parse<br/>functions / classes / imports<br/>regex fallback when unavailable]
        D --> D2[code_analysis output<br/>changed_functions, changed_classes, imports]
    end

    subgraph ParallelAgents ["3. Parallel specialist agents"]
        D2 --> E[bug_detection_agent]
        D2 --> F[security_agent]
        D2 --> G[performance_agent]
        D2 --> H[test_coverage_agent]

        E --> E1[LLM findings + Tree-sitter context]
        F --> F1[Semgrep / Bandit / Ruff<br/>parallel, offline ruleset]
        G --> G1[LLM performance findings]
        H --> H1[pytest --junitxml<br/>failed/errored TEST_RESULT findings]
    end

    subgraph Aggregate ["4. Aggregate findings"]
        E1 & F1 & G1 & H1 --> I[aggregate_findings_node<br/>all_findings]
    end

    subgraph Conflicts ["5. Detect conflicts"]
        I --> J[detect_conflicts_node<br/>pairwise same-file overlapping-range<br/>contradictory_claims / overlapping_findings /<br/>different_severity / missing_evidence]
    end

    subgraph Resolution ["6. Resolve conflicts — evidence grounded"]
        J --> K{conflicts?}
        K -->|yes| L[resolve_conflicts_node]
        K -->|no| M[synthesize_review_node]
        L --> L1[_run_verification<br/>Semgrep / Bandit / Ruff / pytest<br/>against disputed line ranges]
        L1 --> L2[LLM adjudicator grounded in tool evidence]
        L2 --> L3[_enforce_security_safety<br/>security findings never auto-dismissed<br/>unresolved → human review]
        L2 --> L4[decision / final_severity /<br/>resolution_status + reasoning]
    end

    subgraph Synthesis ["7. Synthesize final review"]
        L4 --> M[synthesize_review_node<br/>FinalReviewOutput<br/>severity_summary + conflict summaries]
        M --> N[status = AWAITING_APPROVAL<br/>persist to Supabase]
    end

    subgraph Approval ["8. Human approval — required"]
        N --> O[GET /api/v1/reviews/{id}]
        O --> P[POST /api/v1/reviews/{id}/approve<br/>approved / edited / rejected]
        P --> Q{approved or<br/>edited?}
        Q -->|no| R[review rejected — not published]
        Q -->|yes| S[POST /api/v1/reviews/{id}/publish]
    end

    subgraph Publish ["9. Publish to GitHub"]
        S --> T[verify commit unchanged<br/>verify explicit approval exists]
        T --> U[GitHubClient.create_review<br/>COMMENT event + inline comments]
        U --> V[status = PUBLISHED<br/>github_review_id / url returned]
    end

    %% Styling
    style User fill:#f9f,stroke:#333
    style GitHub fill:#ffe,stroke:#333
    style Supabase fill:#efe,stroke:#333
    style NVIDIA fill:#eef,stroke:#333
    style Q fill:#ffd,stroke:#333,stroke-width:2px
    style V fill:#efe,stroke:#333,stroke-width:2px

    %% Persistence edges
    B -.-> Supabase
    D -.-> Supabase
    I -.-> Supabase
    J -.-> Supabase
    L -.-> Supabase
    M -.-> Supabase
    P -.-> Supabase
    V -.-> Supabase

    %% LLM edges
    E -.-> NVIDIA
    F -.-> NVIDIA
    G -.-> NVIDIA
    H -.-> NVIDIA
    L2 -.-> NVIDIA
```

## Flow description

| Step | Component | What happens | Persistence |
|------|-----------|--------------|-------------|
| 1 | `fetch_pr_node` | Pulls PR files + diff from GitHub via `GitHubClient`; pins head commit SHA; verifies commit unchanged | `cw_review_sessions` status → `FETCHING_PR` → `ANALYZING_CODE` |
| 2 | `analyze_code_node` / `CodeAnalysisAgent` | Tree-sitter parses changed functions, classes, imports; regex fallback; records `metadata["parser"]` | `cw_review_sessions` → `RUNNING_AGENTS` |
| 3 | Four specialist agents (fan-out) | `bug_detection`, `security` (Semgrep/Bandit/Ruff parallel), `performance`, `test_coverage` (pytest) run concurrently; each emits structured `AgentFinding`s with claim + evidence | `cw_agent_findings` per agent |
| 4 | `aggregate_findings_node` | Merges all findings into `all_findings` | `cw_review_sessions` → `DETECTING_CONFLICTS` |
| 5 | `detect_conflicts_node` | Pairwise same-file overlapping-range comparison; classifies `contradictory_claims` / `overlapping_findings` / `different_severity` / `missing_evidence` | `cw_conflicts` status `DETECTED` |
| 6 | `resolve_conflicts_node` | Re-runs Semgrep/Bandit/Ruff/pytest on disputed ranges; LLM adjudicator reasons over evidence; `_enforce_security_safety` guardrail | `cw_conflict_resolutions`, `cw_conflicts` status updated |
| 7 | `synthesize_review_node` | Merges findings + resolutions into `FinalReviewOutput`; severity summary; unresolved conflict count | `cw_final_reviews`, status → `AWAITING_APPROVAL` |
| 8 | Approval route | Human must explicitly `approve`/`edit`/`reject`; edits stored as `edited_review_data` JSONB | `cw_approvals` |
| 9 | `publish_review` route | Verifies explicit approval + commit unchanged; posts `COMMENT` review with inline comments to GitHub | status → `PUBLISHED`, returns `github_review_id` / `github_review_url` |

## Key design properties

- **Parallel fan-out / fan-in**: four specialist agents run concurrently after code analysis; results are aggregated before conflict detection.
- **Distinct conflict step**: conflict detection and resolution are separate graph nodes before synthesis — findings are never synthesized straight from agents.
- **Evidence-grounded**: every finding carries `claim` + `evidence[]`; adjudication re-runs deterministic tools against disputed ranges and records `verification_results`.
- **Human-in-the-loop**: `MemorySaver` checkpointer pauses at `AWAITING_APPROVAL`; nothing reaches GitHub without explicit human approval.
- **Security guardrail**: automated adjudication can confirm/escalate security findings but never dismiss them; unresolved security findings are clamped to the highest severity and routed to human review.
- **Graceful degradation**: if the NVIDIA LLM is unavailable, agents fall back to deterministic tool output (Tree-sitter / Semgrep / Bandit / Ruff / pytest) so the pipeline still produces findings.
