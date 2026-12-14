"""Generate a reproducible transcript of a conflict-resolution run.

This script exercises the real analysis stack (Semgrep, Bandit, Ruff,
tree-sitter) and the real NVIDIA LLM adjudicator on a small fixture where the
Security Agent and the Bug Detection Agent disagree about the same line.

It does not call GitHub and does not write to the database, so it is safe to run
locally:

    python -m backend.scripts.generate_conflict_transcript

The JSON transcript is written to ``docs/transcripts/conflict_case.json`` and is
the source for the human-readable case study in ``docs/case-study-conflict.md``.
"""
from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.agents.conflict_resolution import conflict_resolution_agent
from backend.app.agents.security import SecurityAgent
from backend.app.schemas.agent_output import (
    AgentFinding,
    EvidenceItem,
    EvidenceType,
    FindingCategory,
    FindingSeverity,
)
from backend.app.services.static_analysis import static_analysis

FILE_PATH = "app/api/users.py"

SOURCE = '''\
from flask import request


def get_user():
    user_id = request.args.get("id")
    # Deliberate vulnerability for the disagreement demo: user input reaches eval.
    return eval(user_id)
'''


def build_pr_context() -> Dict[str, Any]:
    """Minimal PR context accepted by the conflict resolver."""
    return {
        "pr_title": "Add user lookup endpoint",
        "pr_description": "Adds a small Flask endpoint used by the dashboard.",
        "source_branch": "feature/user-lookup",
        "target_branch": "main",
        "head_sha": "0" * 40,
        "pr_url": "https://github.com/example/repo/pull/1",
        "files": [{"filename": FILE_PATH, "status": "added"}],
        "source_files": {FILE_PATH: SOURCE},
        "test_files": {},
        "patches": {
            FILE_PATH: {
                "status": "added",
                "additions": SOURCE.count("\n"),
                "deletions": 0,
                "hunks": [
                    {
                        "source_start": 0,
                        "source_length": 0,
                        "target_start": 1,
                        "target_length": SOURCE.count("\n"),
                        "lines": [],
                    }
                ],
            }
        },
    }


def build_bug_finding() -> AgentFinding:
    """A bug-agent claim that contradicts the security evidence.

    This mirrors the kind of false-negative a language model bug reviewer can
    produce: the code is short and "looks" correct because it returns a value.
    """
    return AgentFinding(
        finding_id="bug_detection_fixture_7",
        agent_name="bug_detection",
        category=FindingCategory.BUG,
        title="Argument is returned unchanged",
        description=(
            "get_user returns the id argument and does not crash for valid "
            "numeric input."
        ),
        file_path=FILE_PATH,
        line_start=7,
        line_end=7,
        severity=FindingSeverity.LOW,
        confidence=55,
        claim=(
            "The function handles its input correctly and returns a safe value; "
            "no exploitable behavior is present."
        ),
        evidence=[
            EvidenceItem(
                type=EvidenceType.CODE_SNIPPET,
                content="    return eval(user_id)",
                file_path=FILE_PATH,
                line_start=7,
                line_end=7,
            )
        ],
        recommendation="No change required.",
    )


async def main() -> None:
    pr_context = build_pr_context()
    code_analysis = {
        "changed_functions": [
            {
                "name": "get_user",
                "file_path": FILE_PATH,
                "line_start": 4,
                "line_end": 7,
            }
        ],
        "related_test_files": {},
    }

    # Run the real static analysis stack on the fixture.
    semgrep_result = await static_analysis.run_semgrep({FILE_PATH: SOURCE})
    bandit_result = await static_analysis.run_bandit({FILE_PATH: SOURCE})
    ruff_result = await static_analysis.run_ruff({FILE_PATH: SOURCE})

    security_agent = SecurityAgent()
    security_findings = security_agent._findings_from_static_analysis(
        {"semgrep": semgrep_result, "bandit": bandit_result, "ruff": ruff_result},
        pr_context,
    )
    if not security_findings:
        raise SystemExit("Semgrep/Bandit produced no findings; cannot build case study")

    # Use the first tool-backed security finding, restricted to the eval line.
    security_finding = next(
        (f for f in security_findings if f.line_start == 7), security_findings[0]
    )
    bug_finding = build_bug_finding()

    findings = [security_finding, bug_finding]
    conflicts = conflict_resolution_agent.detect_conflicts(findings)
    if not conflicts:
        raise SystemExit("Expected a conflict, none detected")

    conflict = conflicts[0]
    verification = await conflict_resolution_agent._run_verification(
        conflict, findings, SOURCE, pr_context
    )
    resolution = await conflict_resolution_agent.resolve_conflict(
        conflict, findings, pr_context, code_analysis
    )

    transcript = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Generated by backend/scripts/generate_conflict_transcript.py. "
            "Static findings are real tool output; the bug-agent finding is a "
            "fixed fixture so the disagreement is reproducible."
        ),
        "fixture": {
            "file": FILE_PATH,
            "source": SOURCE.splitlines(),
        },
        "security_tool_output": {
            "semgrep": {
                "passed": semgrep_result.passed,
                "error": semgrep_result.error,
                "findings": semgrep_result.findings,
            },
            "bandit": {
                "passed": bandit_result.passed,
                "error": bandit_result.error,
                "findings": bandit_result.findings,
            },
            "ruff": {
                "passed": ruff_result.passed,
                "error": ruff_result.error,
                "findings": ruff_result.findings,
            },
        },
        "findings": [f.model_dump(mode="json") for f in findings],
        "detected_conflict": conflict.model_dump(mode="json"),
        "verification_results": [v.model_dump(mode="json") for v in verification],
        "resolution": resolution.model_dump(mode="json"),
    }

    output = PROJECT_ROOT / "docs" / "transcripts" / "conflict_case.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(transcript, indent=2), encoding="utf-8")

    print(json.dumps({
        "conflict": transcript["detected_conflict"],
        "verification": [
            {"tool": v["tool"], "passed": v["passed"], "output": v["output"]}
            for v in transcript["verification_results"]
        ],
        "resolution": transcript["resolution"],
    }, indent=2))
    print(f"\nWrote {output}")


if __name__ == "__main__":
    asyncio.run(main())
