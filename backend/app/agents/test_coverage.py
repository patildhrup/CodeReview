"""Test Coverage Agent - detects test coverage gaps."""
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
from backend.app.services.llm import llm_service, TEST_COVERAGE_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES
from backend.app.services.static_analysis import static_analysis, StaticAnalysisResult

logger = logging.getLogger(__name__)


class TestCoverageAgent:
    """Agent that detects test coverage gaps in code changes."""

    def __init__(self):
        self.chain = llm_service.create_structured_chain(
            system_prompt=TEST_COVERAGE_SYSTEM_PROMPT,
            output_schema=AgentOutput,
            human_prompt_template=HUMAN_PROMPT_TEMPLATES["test_coverage"]
        )

    async def analyze(
        self,
        pr_context: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> AgentOutput:
        """Analyze PR for test coverage gaps."""
        try:
            changed_files_content = self._prepare_changed_files(pr_context)
            test_files_content = self._prepare_test_files(pr_context)
            test_run = await self._run_relevant_tests(pr_context)

            try:
                result = await self.chain.ainvoke({
                    "pr_context": self._format_pr_context(pr_context),
                    "code_analysis": self._format_code_analysis(code_analysis),
                    "changed_files_content": changed_files_content,
                    "test_files_content": test_files_content,
                    "test_execution_results": self._format_test_run(test_run),
                })
                llm_status = "ok"
            except Exception as llm_error:
                logger.error(f"Test coverage LLM analysis failed: {llm_error}")
                result = AgentOutput(
                    agent_name="test_coverage",
                    findings=[],
                    summary=(
                        "LLM analysis unavailable; pytest results are reported below."
                    ),
                    errors=[str(llm_error)],
                )
                llm_status = "failed"

            result.agent_name = "test_coverage"
            for finding in result.findings:
                finding.agent_name = "test_coverage"

            # Deterministic evidence from actually running the tests.
            result.findings.extend(
                self._findings_from_test_run(test_run, pr_context)
            )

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
                        "Dropping test coverage finding %s - insufficient evidence",
                        finding.finding_id,
                    )

            result.findings = validated_findings
            if test_run is not None:
                result.metadata["pytest"] = {
                    "passed": test_run.passed,
                    "failed_tests": len(test_run.findings),
                    "error": test_run.error,
                }
            result.metadata["llm"] = llm_status
            logger.info(f"Test coverage analysis complete: {len(validated_findings)} findings")
            return result

        except Exception as e:
            logger.error(f"Test coverage analysis failed: {e}")
            return AgentOutput(
                agent_name="test_coverage",
                findings=[],
                summary=f"Analysis failed: {str(e)}",
                errors=[str(e)]
            )

    async def _run_relevant_tests(
        self, pr_context: Dict[str, Any]
    ) -> Optional[StaticAnalysisResult]:
        """Run pytest when the PR contains or references tests."""
        test_files = pr_context.get("test_files", {})
        source_files = pr_context.get("source_files", {})
        if not test_files or not any(path.endswith(".py") for path in test_files):
            return None
        try:
            return await static_analysis.run_pytest(source_files, test_files)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("pytest execution failed: %s", exc)
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error=str(exc),
            )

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
            changed_funcs = code_analysis.get('changed_functions', [])
            related_tests = code_analysis.get('related_test_files', {})

            func_list = "\n".join([
                "  - {} ({}:{}-{})".format(
                    self._field(f, "name"),
                    self._field(f, "file_path"),
                    self._field(f, "line_start"),
                    self._field(f, "line_end"),
                )
                for f in changed_funcs[:20]
            ])

            test_map = "\n".join([
                f"  {src} -> {', '.join(tests)}"
                for src, tests in list(related_tests.items())[:10]
            ])

            return f"""
Changed Functions:
{func_list}

Related Test Files Mapping:
{test_map}

Total Test Files Available: {len(code_analysis.get('test_files', []))}
"""
        return str(code_analysis)

    @staticmethod
    def _field(item: Any, name: str, default: Any = "") -> Any:
        """Read a field from a Pydantic model or a plain dict."""
        if isinstance(item, dict):
            return item.get(name, default)
        return getattr(item, name, default)

    def _format_test_run(self, test_run: Optional[StaticAnalysisResult]) -> str:
        if test_run is None:
            return "pytest was not run (no Python test files were found in the PR context)."

        lines = [
            f"pytest exit status: {'passed' if test_run.passed else 'failed'}",
            f"failed/errored tests: {len(test_run.findings)}",
        ]
        if test_run.error:
            lines.append(f"error: {test_run.error[:500]}")
        for finding in test_run.findings[:20]:
            lines.append(
                f"- {finding.get('status', 'failed')}: "
                f"{finding.get('classname', '')}::{finding.get('test', '')} - "
                f"{finding.get('message', '')[:300]}"
            )
        if not test_run.findings and not test_run.passed:
            lines.append("pytest failed but no individual failures were parsed.")
            lines.append((test_run.output or "")[-1500:])
        return "\n".join(lines)

    def _findings_from_test_run(
        self,
        test_run: Optional[StaticAnalysisResult],
        pr_context: Dict[str, Any],
    ) -> List[AgentFinding]:
        if test_run is None or test_run.passed:
            return []

        test_files = pr_context.get("test_files", {})
        findings: List[AgentFinding] = []
        seen = set()

        for item in test_run.findings[:20]:
            test_name = item.get("test") or "unknown_test"
            classname = item.get("classname") or ""
            message = item.get("message") or "Test failed"
            test_path = self._resolve_test_path(
                item.get("file", ""), classname, test_files
            )
            if not test_path:
                continue
            key = (test_name, test_path)
            if key in seen:
                continue
            seen.add(key)

            snippet = self._test_snippet(test_files.get(test_path, ""), test_name)
            findings.append(AgentFinding(
                finding_id=(
                    "test_coverage_pytest_"
                    + f"{classname}_{test_name}".replace(".", "_").replace("::", "_")
                ),
                agent_name="test_coverage",
                category=FindingCategory.TEST_COVERAGE,
                title=f"Failing test: {test_name}",
                description=(
                    f"pytest reported a {item.get('status', 'failure')} in "
                    f"{classname or test_path}: {message}"
                ),
                file_path=test_path,
                line_start=None,
                line_end=None,
                severity=FindingSeverity.HIGH,
                confidence=95,
                claim=f"Executing the test suite fails at {test_name}",
                evidence=[
                    EvidenceItem(
                        type=EvidenceType.TEST_RESULT,
                        content=f"{test_name}: {message}",
                        file_path=test_path,
                        tool="pytest",
                    ),
                    EvidenceItem(
                        type=EvidenceType.CODE_SNIPPET,
                        content=snippet or "See failing test",
                        file_path=test_path,
                    ),
                ],
                recommendation=(
                    "Fix the failing test or the changed behavior it exercises "
                    "before merging."
                ),
            ))

        return findings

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

    def _prepare_test_files(self, pr_context: Dict[str, Any]) -> str:
        test_files = pr_context.get("test_files", {})

        if not test_files:
            return "No test files found in repository."

        content_parts = ["\n=== EXISTING TEST FILES ==="]

        for filename, content in list(test_files.items())[:15]:
            content_parts.append(f"\n--- {filename} ---")
            content_parts.append(content[:3000])
            if len(content) > 3000:
                content_parts.append("... (truncated)")

        return "\n".join(content_parts)

    @staticmethod
    def _resolve_test_path(
        raw_file: str, classname: str, test_files: Dict[str, str]
    ) -> Optional[str]:
        if raw_file:
            normalized = raw_file.replace("\\", "/")
            if normalized in test_files:
                return normalized
            basename = Path(normalized).name
            matches = [path for path in test_files if Path(path).name == basename]
            if matches:
                return matches[0]

        if classname:
            module_path = classname.replace(".", "/") + ".py"
            if module_path in test_files:
                return module_path
            basename = Path(module_path).name
            matches = [path for path in test_files if Path(path).name == basename]
            if matches:
                return matches[0]

        # If the runner only produced one test file, attribute the failure to it.
        if len(test_files) == 1:
            return next(iter(test_files))
        return None

    @staticmethod
    def _test_snippet(content: str, test_name: str) -> str:
        if not content:
            return ""
        lines = content.splitlines()
        for index, line in enumerate(lines):
            if f"def {test_name}" in line:
                return "\n".join(lines[index : index + 12])
        return "\n".join(lines[:12])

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
            logger.warning(f"Test coverage finding references file not in PR: {finding.file_path}")
            return False

        return True


# Singleton instance
test_coverage_agent = TestCoverageAgent()
