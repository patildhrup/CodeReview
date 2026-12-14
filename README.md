# CodeReview — AI Pull Request Reviewer

A production-style, multi-agent GitHub PR analysis system with evidence-based disagreement resolution, Supabase persistence, human-in-the-loop approval, and GitHub publishing.

## Overview

`CodeReview` analyses a GitHub pull request through a LangGraph-powered pipeline of specialist agents:

1. **Fetch** — PR files and diff are pulled from GitHub; the head commit SHA is pinned.
2. **Code analysis** — Tree-sitter parses changed functions, classes, and imports (regex fallback when unavailable).
3. **Parallel specialist agents** — bug detection, security, performance, and test coverage review the diff concurrently.
4. **Conflict detection** — pairwise, same-file, overlapping-range comparison flags contradictory claims, overlapping findings, severity disagreements, and missing evidence.
5. **Evidence verification** — deterministic tools (Semgrep, Bandit, Ruff, pytest) are re-run against the disputed line ranges.
6. **Adjudication** — an LLM resolves conflicts grounded in tool evidence.
7. **Synthesis** — a prioritized final review is produced.
8. **Human approval** — a human must explicitly approve (or edit) before anything is posted.
9. **Publish** — approved reviews are posted to GitHub as inline review comments.

Unresolved security findings are **never** auto-dismissed; they are escalated to human review.

## Repository layout

```
CodeReview/
├── README.md                      # this file
├── ARCHITECTURE.md                # Mermaid architecture diagram + flow
├── DESIGN.md                      # uncertainty, accountability, security guardrails
├── CASE-STUDY-CONFLICT.md         # real conflicting-case transcript
├── docs/
│   └── transcripts/
│       ├── conflict_case.json     # machine-readable generated case
│       └── live_review_*.json     # live multi-agent review on a real PR
├── backend/
│   ├── app/
│   │   ├── agents/                # specialist agents + conflict resolution + synthesizer
│   │   ├── core/                  # configuration
│   │   ├── database/              # SQLAlchemy models, connection, RLS policies
│   │   ├── github/                # GitHub REST client + patch parsing (unidiff)
│   │   ├── graph/                 # LangGraph workflow, state, nodes
│   │   ├── routes/                # FastAPI routes (auth, reviews, approve, publish)
│   │   ├── schemas/               # Pydantic agent-output schemas
│   │   ├── services/              # LLM, static analysis, code parser (Tree-sitter)
│   │   └── main.py                # FastAPI app
│   ├── scripts/                   # generate_conflict_transcript, run_live_review
│   ├── tests/                     # tool integration + fallback tests (22 passing)
│   ├── requirements.txt
│   ├── venv                       # (incomplete; use system Python 3.12)
│   └── .env                       # DB, GitHub, NVIDIA, Supabase credentials
└── frontend/                      # React + Vite + Tailwind + Monaco + React Router
```

## Tech stack

**Frontend:** React, Vite, Tailwind CSS, Axios, React Router, Monaco Editor, Lucide icons — all plain JS/JSX (converted from TS/TSX without changing implementation).

**Backend:** Python 3.12, FastAPI, SQLAlchemy, LangGraph, LangChain-NVIDIA endpoints, httpx, unidiff, tree-sitter, tree-sitter-language-pack, Semgrep, Bandit, Ruff, pytest.

**Database:** Supabase PostgreSQL. All tables use the `cw_` prefix with explicit `CHECK` constraints and PostgreSQL enum types (`review_status`, `agent_name`, `finding_category`, `finding_severity`, `conflict_type`, `conflict_status`, `approval_status`); `role` is VARCHAR with a `('user','admin')` CHECK.

## Prerequisites

- Python 3.12 (with `tree-sitter`, `tree-sitter-language-pack`, `bandit`, `ruff`, `pytest`, `unidiff`, `semgrep`, `langchain-nvidia-ai-endpoints`, `fastapi`, `sqlalchemy`, `langgraph`)
- Node.js + npm (frontend)
- A Supabase PostgreSQL database with the `cw_*` tables created manually
- A GitHub personal access token (or OAuth app) and a live NVIDIA NIM model key

## Environment (`backend/app/.env`)

```ini
DATABASE_URL=postgresql://...
SUPABASE_URL=https://...
SUPABASE_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...
GITHUB_CLIENT_ID=...
GITHUB_CLIENT_SECRET=...
GITHUB_PAT_TOKEN=...            # optional; used by local scripts and E2E checks
NVIDIA_API_KEY=...
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_TEMPERATURE=0.1
NVIDIA_MAX_TOKENS=4000
```

> Note: `SUPABASE_URL` is the HTTPS API URL and is **not** used for SQLAlchemy — `DATABASE_URL` is the real PostgreSQL URI.

## Quick start

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate      # Windows
pip install -r requirements.txt
# Semgrep must be installed globally (the registry-based `auto` config fails
# with `--metrics off`; the bundled ruleset in app/services/semgrep_rules.yml
# is used by default, overridable via SEMGREP_CONFIG)
uvicorn app.main:app --reload   # run from backend/
```

The API serves on `http://localhost:8000`. Key endpoints:

- `GET /health`
- `POST /api/v1/auth/login` (GitHub OAuth)
- `GET /api/v1/auth/me`
- `POST /api/v1/reviews` (create review from a PR URL)
- `GET /api/v1/reviews/{id}`
- `POST /api/v1/reviews/{id}/approve` (human approval / edit)
- `POST /api/v1/reviews/{id}/publish` (publish to GitHub — requires prior approval)

### Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
npm run build        # production build
```

## Tool roles

| Tool | Purpose | How it's used |
|------|---------|---------------|
| **Tree-sitter** (`tree-sitter` + `tree-sitter-language-pack`) | Code parsing | Extracts changed functions, classes, imports; supports Python/TS/Go/Java; degrades to regex fallback |
| **Semgrep** | Static security analysis | Bundled offline ruleset (`semgrep_rules.yml`); runs on changed hunks; configurable via `SEMGREP_CONFIG` |
| **Bandit** | Python security checks | Flags insecure calls (e.g. `eval` B307); runs on changed hunks |
| **Ruff** | Python linting | Lints changed files; used in conflict verification |
| **Pytest** | Relevant tests | Runs with `--junitxml`; parses failed/errored tests into deterministic `TEST_RESULT` findings |
| **unidiff** | GitHub patches | Normalizes raw `@@` GitHub hunks by prepending `---`/`+++` headers before parsing |

## Conflict-resolution workflow

1. Each specialist agent emits structured findings with `claim`, `evidence`, `severity`, and `confidence`.
2. `detect_conflicts_node` compares every pair of findings touching the same file and overlapping line range.
3. Conflicts are classified as `contradictory_claims`, `overlapping_findings`, `different_severity`, or `missing_evidence`.
4. `resolve_conflicts_node` re-runs Semgrep/Bandit/Ruff against only the disputed line ranges and feeds the output to an LLM adjudicator.
5. The adjudicator issues a `decision`, `final_severity`, and `resolution_status` (`resolved` / `partially_resolved` / `unresolved`), with full `adjudicator_reasoning` and `supporting_evidence`.
6. `synthesize_review_node` merges findings and resolutions into the final review, marking each finding's `conflict_resolution_status`.

## Human approval guarantees

- Synthesis produces the review and sets status to `AWAITING_APPROVAL`.
- Nothing is posted to GitHub until a human explicitly sets `approval_status` to `approved` or `edited` via `POST /api/v1/reviews/{id}/approve`.
- `POST /api/v1/reviews/{id}/publish` verifies an explicit `APPROVED`/`EDITED` approval record exists, re-verifies the commit hasn't changed, then posts inline comments to GitHub.
- Rejected reviews are never published.

## Security guardrail

Automated adjudication may **confirm or escalate** security findings but can never **dismiss** them. If an agent tries to dismiss a security finding, the dismissal becomes `unresolved`, severity is clamped to the highest security finding, and it is routed to human review.

## Testing

```bash
# backend (run from repo root)
python -m pytest backend/tests -q --disable-warnings   # 22 passing

# lint (targeted, to avoid pre-existing F401 noise)
python -m ruff check --select F821,F811,E9 backend/app

# frontend
cd frontend && npm run build
```

## Deliverables

- `ARCHITECTURE.md` — Mermaid diagram + pipeline flow
- `CASE-STUDY-CONFLICT.md` — real conflicting-case transcript with findings, evidence, verification, adjudication
- `DESIGN.md` — uncertainty handling, accountability, why security dismissals require humans
