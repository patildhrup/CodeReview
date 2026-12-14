"""Run the full multi-agent analysis on a real GitHub PR (no DB, no publish).

This is the closest thing to the production pipeline that can run without the
web server. It fetches a real PR with a GitHub token, runs tree-sitter, Semgrep,
Bandit, Ruff and pytest, fans out to the four specialist agents, detects and
resolves conflicts, and synthesizes the final review. Nothing is posted back to
GitHub and nothing is written to Supabase.

Usage:
    python -m backend.scripts.run_live_review https://github.com/psf/requests/pull/7513

Requires GITHUB_PAT_TOKEN (or GITHUB_CLIENT_* OAuth token) and NVIDIA_API_KEY in
backend/app/.env.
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

from backend.app.agents import (
    bug_detection_agent,
    code_analysis_agent,
    conflict_resolution_agent,
    performance_agent,
    review_synthesizer_agent,
    security_agent,
    test_coverage_agent,
)
from backend.app.core.config import get_settings
from backend.app.github.client import fetch_pr_context


DEFAULT_PR = "https://github.com/psf/requests/pull/7513"


async def run(pr_url: str, token: str) -> Dict[str, Any]:
    print(f"Fetching {pr_url} ...")
    pr_context = await fetch_pr_context(token, pr_url)
    print(
        f"Fetched: {len(pr_context['files'])} file(s), "
        f"{len(pr_context['source_files'])} source, "
        f"{len(pr_context['test_files'])} test file(s)"
    )

    print("Running code analysis (tree-sitter + LLM) ...")
    code_analysis = await code_analysis_agent.analyze(pr_context)
    code_analysis_dict = code_analysis.model_dump(mode="json")
    print(
        f"Structures: {len(code_analysis.changed_functions)} function(s), "
        f"{len(code_analysis.changed_classes)} class(es)"
    )

    print("Fanning out to specialist agents ...")
    results = await asyncio.gather(
        bug_detection_agent.analyze(pr_context, code_analysis_dict),
        security_agent.analyze(pr_context, code_analysis_dict),
        performance_agent.analyze(pr_context, code_analysis_dict),
        test_coverage_agent.analyze(pr_context, code_analysis_dict),
        return_exceptions=True,
    )

    all_findings = []
    agent_outputs: Dict[str, Any] = {}
    for name, result in zip(
        ["bug_detection", "security", "performance", "test_coverage"], results
    ):
        if isinstance(result, Exception):
            print(f"  {name}: FAILED ({result})")
            agent_outputs[name] = {"error": str(result)}
            continue
        print(f"  {name}: {len(result.findings)} finding(s)")
        agent_outputs[name] = result.model_dump(mode="json")
        all_findings.extend(result.findings)

    print(f"Detecting conflicts across {len(all_findings)} finding(s) ...")
    conflicts = conflict_resolution_agent.detect_conflicts(all_findings)
    print(f"Detected {len(conflicts)} conflict(s)")

    resolutions = await conflict_resolution_agent.resolve_all_conflicts(
        conflicts, all_findings, pr_context, code_analysis_dict
    )
    for resolution in resolutions:
        print(
            f"  {resolution.conflict_id}: {resolution.resolution_status} "
            f"({resolution.final_severity})"
        )

    final_review = review_synthesizer_agent.synthesize(
        review_id="local-run",
        pr_context=pr_context,
        all_findings=all_findings,
        conflict_resolutions=resolutions,
        code_analysis=code_analysis_dict,
    )

    transcript = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pr_url": pr_url,
        "head_sha": pr_context["head_sha"],
        "files": [
            {"filename": f["filename"], "status": f["status"]}
            for f in pr_context["files"]
        ],
        "code_analysis": code_analysis_dict,
        "agent_outputs": agent_outputs,
        "conflicts": [c.model_dump(mode="json") for c in conflicts],
        "resolutions": [r.model_dump(mode="json") for r in resolutions],
        "final_review": final_review.model_dump(mode="json"),
    }

    safe_name = pr_url.rstrip("/").replace("https://github.com/", "").replace("/", "_")
    output = PROJECT_ROOT / "docs" / "transcripts" / f"live_review_{safe_name}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(transcript, indent=2), encoding="utf-8")

    print("\n=== FINAL REVIEW ===")
    print("status:", final_review.overall_status)
    print("total findings:", final_review.total_findings)
    print("severity:", final_review.severity_summary)
    print("unresolved conflicts:", final_review.unresolved_conflicts_count)
    print(f"\nWrote {output}")
    return transcript


def main() -> None:
    settings = get_settings()
    token = settings.GITHUB_PAT_TOKEN
    if not token:
        raise SystemExit("GITHUB_PAT_TOKEN is not configured in backend/app/.env")
    pr_url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PR
    asyncio.run(run(pr_url, token))


if __name__ == "__main__":
    main()
