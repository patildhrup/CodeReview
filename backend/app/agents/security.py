"""Security Agent - detects security vulnerabilities."""
import asyncio
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

from backend.app.schemas.agent_output import (
    AgentOutput,
    AgentFinding,
    FindingSeverity,
    FindingCategory,
    EvidenceItem,
    EvidenceType,
)
from backend.app.services.llm import llm_service, SECURITY_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES
from backend.app.services.static_analysis import static_analysis, StaticAnalysisResult

logger = logging.getLogger(__name__)

_ANALYZABLE_EXTENSIONS = (
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".java",
    ".rb", ".php", ".c", ".h", ".cpp", ".cs", ".rs",
)


class SecurityAgent:
    """Agent that detects security vulnerabilities in code changes."""

    def __init__(self):
        self.chain = llm_service.create_structured_chain(
            system_prompt=SECURITY_SYSTEM_PROMPT,
            output_schema=AgentOutput,
            human_prompt_template=HUMAN_PROMPT_TEMPLATES["security"]
        )

    async def analyze(
        self,
        pr_context: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> AgentOutput:
        """Analyze PR for security vulnerabilities."""
        try:
            changed_files_content = self._prepare_changed_files(pr_context)
            static_results = await self._run_static_analysis(pr_context.get("source_files", {}))

            try:
                result = await self.chain.ainvoke({
                    "pr_context": self._format_pr_context(pr_context),
                    "code_analysis": self._format_code_analysis(code_analysis),
                    "changed_files_content": changed_files_content,
                    "static_analysis_results": self._format_static_results(static_results),
                })
                llm_status = "ok"
            except Exception as llm_error:
                logger.error(f"Security LLM analysis failed: {llm_error}")
                result = AgentOutput(
                    agent_name="security",
                    findings=[],
                    summary=(
                        "LLM analysis unavailable; deterministic static analysis "
                        "findings are reported below."
                    ),
                    errors=[str(llm_error)],
                )
                llm_status = "failed"

            result.agent_name = "security"
            for finding in result.findings:
                finding.agent_name = "security"

            # Add deterministic, tool-backed findings before validation.
            result.findings.extend(
                self._findings_from_static_analysis(static_results, pr_context)
            )

            # Validate findings and drop anything without checkable evidence.
            validated_findings = []
            seen = set()
            for finding in result.findings:
                key = (finding.finding_id, finding.file_path, finding.line_start)
                if key in seen:
                    continue
                seen.add(key)
                if self._validate_finding(finding, pr_context):
                    validated_findings.append(finding)
                else:
                    logger.warning(
                        "Dropping security finding %s - insufficient evidence",
                        finding.finding_id,
                    )

            result.findings = validated_findings
            result.metadata["static_analysis"] = {
                tool: {
                    "passed": item.passed,
                    "findings_count": len(item.findings),
                    "error": item.error,
                }
                for tool, item in static_results.items()
            }
            result.metadata["llm"] = llm_status
            logger.info(f"Security analysis complete: {len(validated_findings)} findings")
            return result

        except Exception as e:
            logger.error(f"Security analysis failed: {e}")
            return AgentOutput(
                agent_name="security",
                findings=[],
                summary=f"Analysis failed: {str(e)}",
                errors=[str(e)]
            )

    async def _run_static_analysis(
        self, source_files: Dict[str, str]
    ) -> Dict[str, StaticAnalysisResult]:
        """Run Semgrep, Bandit and Ruff against the changed source files."""
        analyzable = {
            path: content
            for path, content in source_files.items()
            if content and path.lower().endswith(_ANALYZABLE_EXTENSIONS)
        }
        if not analyzable:
            return {}

        # Keep the run bounded for very large PRs.
        selected = dict(list(analyzable.items())[:20])
        max_bytes = 1_500_000
        total = 0
        bounded = {}
        for path, content in selected.items():
            size = len(content.encode("utf-8", errors="replace"))
            if total + size > max_bytes:
                break
            bounded[path] = content
            total += size

        if not bounded:
            return {}

        tasks = [
            static_analysis.run_semgrep(bounded),
            static_analysis.run_bandit(bounded),
            static_analysis.run_ruff(bounded),
        ]
        raw_results = await asyncio.gather(*tasks, return_exceptions=True)

        results: Dict[str, StaticAnalysisResult] = {}
        for tool, item in zip(["semgrep", "bandit", "ruff"], raw_results):
            if isinstance(item, StaticAnalysisResult):
                results[tool] = item
            else:
                results[tool] = StaticAnalysisResult(
                    tool=tool,
                    passed=False,
                    output="",
                    findings=[],
                    error=str(item),
                )
        return results

    def _format_pr_context(self, pr_context: Dict[str, Any]) -> str:
        return f"""
PR Title: {pr_context.get('pr_title', '')}
PR Description: {pr_context.get('pr_description', '')}
Source Branch: {pr_context.get('source_branch', '')}
Target Branch: {pr_context.get('target_branch', '')}
Head Commit: {pr_context.get('head_sha', '')}
Changed Files: {len(pr_context.get('files', []))}
"""

    def _format_code_analysis(self, code_analysis: Dict[str, Any]) -> str:
        if isinstance(code_analysis, dict):
            return f"""
Changed Functions: {len(code_analysis.get('changed_functions', []))}
Changed Classes: {len(code_analysis.get('changed_classes', []))}
Imports: {len(code_analysis.get('imports', []))}
Dependencies: {list(code_analysis.get('dependencies', {}).keys())[:10]}
"""
        return str(code_analysis)

    def _prepare_changed_files(self, pr_context: Dict[str, Any]) -> str:
        source_files = pr_context.get("source_files", {})
        patches = pr_context.get("patches", {})

        content_parts = []

        for filename, patch in patches.items():
            if patch.get("parse_error"):
                continue

            file_content = source_files.get(filename, "")
            if not file_content:
                continue

            content_parts.append(f"\n{'='*60}")
            content_parts.append(f"FILE: {filename}")
            content_parts.append(f"{'='*60}")

            for hunk in patch.get("hunks", [])[:10]:
                content_parts.append(f"\n@@ -{hunk['source_start']},{hunk['source_length']} +{hunk['target_start']},{hunk['target_length']} @@")
                for line in hunk.get("lines", []):
                    content_parts.append(f"{line['line_type']}{line['target_line_no'] or ''}: {line['value']}")

            content_parts.append("\n--- FULL FILE CONTEXT ---")
            content_parts.append(file_content[:5000])
            if len(file_content) > 5000:
                content_parts.append(f"... (truncated, {len(file_content)} total chars)")

        return "\n".join(content_parts)

    def _format_static_results(
        self, results: Dict[str, StaticAnalysisResult]
    ) -> str:
        if not results:
            return "No static analysis results (no analyzable files)."

        lines = []
        for tool, result in results.items():
            if result.error:
                lines.append(
                    f"- {tool}: did not run ({result.error[:300]})"
                )
                continue
            count = len(result.findings)
            lines.append(
                f"- {tool}: completed, {count} finding(s)"
                if count
                else f"- {tool}: completed, no findings"
            )
            for finding in result.findings[:8]:
                summary = self._summarize_tool_finding(tool, finding)
                if summary:
                    lines.append(f"  * {summary}")
        return "\n".join(lines)

    def _findings_from_static_analysis(
        self,
        results: Dict[str, StaticAnalysisResult],
        pr_context: Dict[str, Any],
    ) -> List[AgentFinding]:
        """Turn high-signal Semgrep/Bandit results into structured findings."""
        source_files = pr_context.get("source_files", {})
        findings: List[AgentFinding] = []
        seen = set()

        semgrep = results.get("semgrep")
        if semgrep:
            for item in semgrep.findings[:15]:
                rule_id = self._normalize_rule_id(
                    item.get("check_id") or "semgrep"
                )
                raw_path = item.get("path", "")
                line = (item.get("start") or {}).get("line")
                end_line = (item.get("end") or {}).get("line") or line
                path = self._resolve_path(raw_path, source_files)
                if not path or not line:
                    continue
                if not self._line_in_changed_hunk(path, line, pr_context):
                    continue
                if (rule_id, path, line) in seen:
                    continue
                seen.add((rule_id, path, line))

                message = (
                    (item.get("extra") or {}).get("message")
                    or item.get("message")
                    or rule_id
                )
                raw_severity = str(
                    (item.get("extra") or {}).get("severity", "WARNING")
                ).upper()
                severity = {
                    "ERROR": FindingSeverity.HIGH,
                    "WARNING": FindingSeverity.MEDIUM,
                    "INFO": FindingSeverity.LOW,
                }.get(raw_severity, FindingSeverity.MEDIUM)
                findings.append(self._build_tool_finding(
                    agent_name="security",
                    rule_id=rule_id,
                    path=path,
                    line=line,
                    end_line=end_line,
                    message=message,
                    severity=severity,
                    source_files=source_files,
                    tool="semgrep",
                ))

        bandit = results.get("bandit")
        if bandit:
            for item in bandit.findings[:15]:
                rule_id = item.get("test_id") or "bandit"
                raw_path = item.get("filename", "")
                line = item.get("line_number")
                path = self._resolve_path(raw_path, source_files)
                if not path or not line:
                    continue
                if not self._line_in_changed_hunk(path, line, pr_context):
                    continue
                if (rule_id, path, line) in seen:
                    continue
                seen.add((rule_id, path, line))

                message = item.get("issue_text") or item.get("test_name") or rule_id
                raw_severity = str(item.get("issue_severity", "MEDIUM")).upper()
                severity = {
                    "HIGH": FindingSeverity.HIGH,
                    "MEDIUM": FindingSeverity.MEDIUM,
                    "LOW": FindingSeverity.LOW,
                }.get(raw_severity, FindingSeverity.MEDIUM)
                findings.append(self._build_tool_finding(
                    agent_name="security",
                    rule_id=rule_id,
                    path=path,
                    line=line,
                    end_line=line,
                    message=message,
                    severity=severity,
                    source_files=source_files,
                    tool="bandit",
                ))

        return findings

    def _build_tool_finding(
        self,
        agent_name: str,
        rule_id: str,
        path: str,
        line: int,
        end_line: int,
        message: str,
        severity: FindingSeverity,
        source_files: Dict[str, str],
        tool: str,
    ) -> AgentFinding:
        snippet = self._line_snippet(source_files.get(path, ""), line)
        return AgentFinding(
            finding_id=f"{agent_name}_{tool}_{rule_id}_{line}".replace("/", "_").replace(" ", "_"),
            agent_name=agent_name,
            category=FindingCategory.SECURITY,
            title=f"{tool} rule {rule_id}",
            description=message,
            file_path=path,
            line_start=line,
            line_end=end_line or line,
            severity=severity,
            confidence=90,
            claim=f"{tool} reports {rule_id}: {message}",
            evidence=[
                EvidenceItem(
                    type=EvidenceType.CODE_SNIPPET,
                    content=snippet or "See flagged line",
                    file_path=path,
                    line_start=line,
                    line_end=end_line or line,
                ),
                EvidenceItem(
                    type=EvidenceType.STATIC_ANALYSIS,
                    content=f"{tool} {rule_id}: {message}",
                    file_path=path,
                    line_start=line,
                    line_end=end_line or line,
                    tool=tool,
                    rule_id=rule_id,
                ),
            ],
            recommendation=(
                f"Review the {rule_id} result from {tool} and remediate the "
                "unsafe pattern before merging."
            ),
        )

    @staticmethod
    def _line_snippet(content: str, line: int) -> str:
        if not content:
            return ""
        lines = content.splitlines()
        if 1 <= line <= len(lines):
            return lines[line - 1].strip()
        return ""

    @staticmethod
    def _summarize_tool_finding(tool: str, finding: Dict[str, Any]) -> str:
        if tool == "semgrep":
            rule_id = finding.get("check_id", "?")
            path = finding.get("path", "?")
            line = (finding.get("start") or {}).get("line", "?")
            message = (finding.get("extra") or {}).get("message", "")
            return f"{rule_id} at {path}:{line} - {message}"[:400]
        if tool == "bandit":
            return (
                f"{finding.get('test_id', '?')} at "
                f"{finding.get('filename', '?')}:{finding.get('line_number', '?')} - "
                f"{finding.get('issue_text', '')}"
            )[:400]
        if tool == "ruff":
            return (
                f"{finding.get('code', '?')} at "
                f"{finding.get('filename', '?')}:{finding.get('location', {}).get('row', '?')} - "
                f"{finding.get('message', '')}"
            )[:400]
        return ""

    @staticmethod
    def _normalize_rule_id(raw_rule_id: str) -> str:
        """Trim the path prefix Semgrep adds when a rulesheet is loaded from disk."""
        marker = "codereview."
        index = raw_rule_id.find(marker)
        if index != -1:
            return raw_rule_id[index:]
        return raw_rule_id

    @staticmethod
    def _line_in_changed_hunk(
        path: str, line: int, pr_context: Dict[str, Any]
    ) -> bool:
        """Ignore tool findings that fall outside the PR's changed lines."""
        patch = (pr_context.get("patches") or {}).get(path)
        if not patch or patch.get("parse_error"):
            return True
        hunks = patch.get("hunks") or []
        if not hunks:
            return True
        for hunk in hunks:
            start = hunk.get("target_start", 1)
            end = start + hunk.get("target_length", 0)
            if start <= line <= end:
                return True
        return False

    @staticmethod
    def _resolve_path(raw_path: str, source_files: Dict[str, str]) -> Optional[str]:
        if not raw_path:
            return None
        normalized = raw_path.replace("\\", "/")
        if normalized in source_files:
            return normalized
        basename = Path(normalized).name
        matches = [
            path for path in source_files
            if Path(path).name == basename
        ]
        return matches[0] if len(matches) == 1 else (matches[0] if matches else None)

    def _validate_finding(self, finding: AgentFinding, pr_context: Dict[str, Any]) -> bool:
        if not finding.file_path:
            return False

        if not finding.evidence:
            return False

        has_checkable_evidence = any(
            e.type in {
                EvidenceType.CODE_SNIPPET,
                EvidenceType.STATIC_ANALYSIS,
                EvidenceType.TEST_RESULT,
            }
            and e.content.strip()
            for e in finding.evidence
        )

        if not has_checkable_evidence:
            return False

        source_files = pr_context.get("source_files", {})
        test_files = pr_context.get("test_files", {})

        if finding.file_path not in source_files and finding.file_path not in test_files:
            logger.warning(f"Security finding references file not in PR: {finding.file_path}")
            return False

        return True


# Singleton instance
security_agent = SecurityAgent()
