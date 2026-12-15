"""Conflict Resolution Agent - resolves disagreements between specialist agents."""
import logging
import uuid
from typing import Dict, List, Any, Optional, Set

from backend.app.schemas.agent_output import (
    AgentFinding, ConflictDetection, ConflictResolutionOutput,
    ConflictType, FindingCategory, FindingSeverity, VerificationResult
)
from backend.app.services.llm import llm_service, CONFLICT_RESOLUTION_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES
from backend.app.services.static_analysis import static_analysis

logger = logging.getLogger(__name__)


class ConflictResolutionAgent:
    """Agent that detects and resolves conflicts between specialist agent findings."""
    
    def __init__(self):
        self.chain = llm_service.create_structured_chain(
            system_prompt=CONFLICT_RESOLUTION_SYSTEM_PROMPT,
            output_schema=ConflictResolutionOutput,
            human_prompt_template=HUMAN_PROMPT_TEMPLATES["conflict_resolution"]
        )
    
    def detect_conflicts(self, all_findings: List[AgentFinding]) -> List[ConflictDetection]:
        """Detect conflicts between findings from different agents.

        Findings are compared pairwise within the same file when their line
        ranges overlap. This catches disagreements that use slightly different
        line spans, not only exact location matches.
        """
        conflicts: List[ConflictDetection] = []
        seen_pairs: Set[tuple] = set()

        for index, first in enumerate(all_findings):
            for second in all_findings[index + 1:]:
                first_agent = self._agent_for(first)
                second_agent = self._agent_for(second)

                # A conflict requires two different specialist perspectives.
                if not first_agent or not second_agent or first_agent == second_agent:
                    continue
                if first.file_path != second.file_path:
                    continue
                if not self._ranges_overlap(first, second):
                    continue

                pair = tuple(sorted([first.finding_id, second.finding_id]))
                if pair in seen_pairs:
                    continue

                conflict_type, description = self._classify_conflict(
                    first, second, first_agent, second_agent
                )
                if conflict_type is None:
                    continue

                seen_pairs.add(pair)
                line_start = min(
                    first.line_start or 0, second.line_start or 0
                )
                line_end = max(
                    first.line_end or first.line_start or 0,
                    second.line_end or second.line_start or 0,
                )
                conflicts.append(ConflictDetection(
                    conflict_id=str(uuid.uuid4())[:8],
                    conflicting_finding_ids=[first.finding_id, second.finding_id],
                    conflict_type=conflict_type,
                    description=description,
                    agents_involved=[first_agent, second_agent],
                    code_location={
                        "file_path": first.file_path,
                        "line_start": line_start,
                        "line_end": line_end,
                    },
                ))

                if len(conflicts) >= 50:
                    logger.warning("Conflict limit reached; truncating conflict list")
                    logger.info(
                        "Detected %s conflicts from %s findings",
                        len(conflicts), len(all_findings),
                    )
                    return conflicts

        logger.info(f"Detected {len(conflicts)} conflicts from {len(all_findings)} findings")
        return conflicts

    def _classify_conflict(
        self,
        first: AgentFinding,
        second: AgentFinding,
        first_agent: str,
        second_agent: str,
    ) -> tuple[Optional[ConflictType], str]:
        """Return the conflict type and a human-readable description."""
        first_has_evidence = bool(first.evidence)
        second_has_evidence = bool(second.evidence)
        if first_has_evidence != second_has_evidence:
            return (
                ConflictType.MISSING_EVIDENCE,
                f"{first_agent} and {second_agent} disagree, but only one claim "
                "is backed by evidence",
            )

        if self._claims_contradict(first.claim, second.claim):
            return (
                ConflictType.CONTRADICTORY_CLAIMS,
                f"{first_agent} and {second_agent} make contradictory claims "
                f"about the same code: '{first.claim[:120]}' vs "
                f"'{second.claim[:120]}'",
            )

        if first.category == second.category:
            return (
                ConflictType.OVERLAPPING_FINDINGS,
                f"{first_agent} and {second_agent} both report a "
                f"{first.category.value} issue at the same location",
            )

        severity_order = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
        difference = abs(
            severity_order.get(first.severity.value, 0)
            - severity_order.get(second.severity.value, 0)
        )
        if difference >= 2:
            return (
                ConflictType.DIFFERENT_SEVERITY,
                f"{first_agent} rates this {first.severity.value} while "
                f"{second_agent} rates it {second.severity.value}",
            )

        return None, ""

    @staticmethod
    def _agent_for(finding: AgentFinding) -> str:
        """Resolve the specialist that produced a finding."""
        if getattr(finding, "agent_name", ""):
            return str(finding.agent_name).lower()

        prefix = finding.finding_id.split("_")[0].lower() if "_" in finding.finding_id else ""
        aliases = {
            "bug": "bug_detection",
            "sec": "security",
            "security": "security",
            "perf": "performance",
            "performance": "performance",
            "test": "test_coverage",
            "tests": "test_coverage",
            "coverage": "test_coverage",
        }
        if prefix in aliases:
            return aliases[prefix]

        return {
            FindingCategory.BUG: "bug_detection",
            FindingCategory.SECURITY: "security",
            FindingCategory.PERFORMANCE: "performance",
            FindingCategory.TEST_COVERAGE: "test_coverage",
        }.get(finding.category, "")

    @staticmethod
    def _ranges_overlap(first: AgentFinding, second: AgentFinding) -> bool:
        if first.line_start is None or second.line_start is None:
            # Without a line range, same-file findings are treated as overlapping.
            return True
        first_start = first.line_start
        first_end = first.line_end or first.line_start
        second_start = second.line_start
        second_end = second.line_end or second.line_start
        return first_start <= second_end and second_start <= first_end
    
    def _claims_contradict(self, claim1: str, claim2: str) -> bool:
        """Simple heuristic to detect contradictory claims."""
        claim1_lower = claim1.lower()
        claim2_lower = claim2.lower()
        
        # Security vulnerability vs correct behavior
        vuln_keywords = ["vulnerab", "injection", "exploit", "unsafe", "insecure", "attack"]
        safe_keywords = ["correct", "works", "safe", "secure", "valid", "proper", "handles"]
        
        has_vuln = any(k in claim1_lower for k in vuln_keywords)
        has_safe = any(k in claim2_lower for k in safe_keywords)
        
        if has_vuln and has_safe:
            return True
        
        has_vuln2 = any(k in claim2_lower for k in vuln_keywords)
        has_safe2 = any(k in claim1_lower for k in safe_keywords)
        
        if has_vuln2 and has_safe2:
            return True
        
        return False
    
    async def resolve_conflict(
        self,
        conflict: ConflictDetection,
        all_findings: List[AgentFinding],
        pr_context: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> ConflictResolutionOutput:
        """Resolve a single conflict using evidence and deterministic tools."""
        try:
            # Get the conflicting findings
            conflicting_findings = [
                f for f in all_findings 
                if f.finding_id in conflict.conflicting_finding_ids
            ]
            
            if len(conflicting_findings) < 2:
                logger.warning(f"Could not find all conflicting findings for {conflict.conflict_id}")
                return self._create_unresolved_resolution(conflict, "Missing findings")
            
            # Get source code context
            source_code_context = self._get_source_code_context(
                conflict.code_location, 
                pr_context
            )
            
            # Get related functions and tests
            related_functions = self._get_related_functions(
                conflict.code_location, 
                code_analysis
            )
            
            related_tests = self._get_related_tests(
                conflict.code_location, 
                pr_context,
                code_analysis
            )
            
            # Run deterministic verification
            verification_results = await self._run_verification(
                conflict,
                conflicting_findings,
                source_code_context,
                pr_context
            )
            
            # Prepare prompt for adjudicator
            result = await self.chain.ainvoke({
                "conflict_details": {
                    "conflict_id": conflict.conflict_id,
                    "type": conflict.conflict_type.value,
                    "description": conflict.description,
                    "agents": conflict.agents_involved
                },
                "conflicting_findings": [
                    {
                        "finding_id": f.finding_id,
                        "agent": self._agent_for(f),
                        "category": f.category.value,
                        "title": f.title,
                        "claim": f.claim,
                        "severity": f.severity.value,
                        "confidence": f.confidence,
                        "evidence": [
                            {"type": e.type.value, "content": e.content, "file": e.file_path}
                            for e in f.evidence
                        ]
                    }
                    for f in conflicting_findings
                ],
                "source_code_context": source_code_context,
                "related_functions": related_functions,
                "related_tests": related_tests,
                "verification_results": [
                    {
                        "tool": v.tool,
                        "rule_id": v.rule_id,
                        "passed": v.passed,
                        "output": v.output[:1000] if v.output else ""
                    }
                    for v in verification_results
                ],
            })
            
            result.conflict_id = conflict.conflict_id
            result.conflicting_finding_ids = conflict.conflicting_finding_ids
            result.conflict_type = conflict.conflict_type

            # Tool output is authoritative: never let the adjudicator rewrite it.
            result.verification_results = verification_results

            result = self._enforce_security_safety(
                conflict, conflicting_findings, verification_results, result
            )

            return result
            
        except Exception as e:
            logger.error(f"Conflict resolution failed for {conflict.conflict_id}: {e}")
            return self._create_unresolved_resolution(conflict, str(e))
    
    def _get_source_code_context(
        self, 
        code_location: Dict[str, Any], 
        pr_context: Dict[str, Any]
    ) -> str:
        """Get source code around the conflict location."""
        file_path = code_location.get("file_path")
        line_start = code_location.get("line_start", 0)
        line_end = code_location.get("line_end", 0)
        
        source_files = pr_context.get("source_files", {})
        test_files = pr_context.get("test_files", {})
        
        content = source_files.get(file_path) or test_files.get(file_path)
        if not content:
            return f"File {file_path} not available in PR context"
        
        lines = content.split('\n')
        start = max(0, line_start - 20)
        end = min(len(lines), line_end + 20)
        
        context_lines = []
        for i in range(start, end):
            marker = ">>> " if line_start <= i+1 <= line_end else "    "
            context_lines.append(f"{marker}{i+1:4d}: {lines[i]}")
        
        return f"File: {file_path}\nLines {start+1}-{end}:\n" + "\n".join(context_lines)
    
    def _get_related_functions(
        self, 
        code_location: Dict[str, Any], 
        code_analysis: Dict[str, Any]
    ) -> str:
        """Get functions related to the conflict location."""
        file_path = code_location.get("file_path")
        line_start = code_location.get("line_start", 0)
        
        changed_functions = code_analysis.get("changed_functions", [])
        related = []
        
        for func in changed_functions:
            func_file = self._field(func, "file_path")
            func_start = self._field(func, "line_start", 0)
            func_end = self._field(func, "line_end", 0)
            if func_file == file_path:
                if func_start <= line_start <= func_end:
                    related.append(
                        f"- {self._field(func, 'name')} (lines {func_start}-{func_end})"
                    )
        
        if not related:
            return "No changed functions directly at this location"
        
        return "\n".join(related)

    @staticmethod
    def _field(item: Any, name: str, default: Any = "") -> Any:
        """Read a field from a Pydantic model or a plain dict."""
        if isinstance(item, dict):
            return item.get(name, default)
        return getattr(item, name, default)

    def _get_related_tests(
        self, 
        code_location: Dict[str, Any], 
        pr_context: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> str:
        """Get tests related to the conflict location."""
        file_path = code_location.get("file_path")
        
        related_test_files = code_analysis.get("related_test_files", {})
        tests = related_test_files.get(file_path, [])
        
        if not tests:
            return "No directly related test files found"
        
        test_files = pr_context.get("test_files", {})
        result = []
        
        for test_file in tests[:3]:
            content = test_files.get(test_file, "")
            if content:
                result.append(f"--- {test_file} ---")
                result.append(content[:1500])
        
        return "\n".join(result) if result else "Test files found but content unavailable"
    
    async def _run_verification(
        self,
        conflict: ConflictDetection,
        conflicting_findings: List[AgentFinding],
        source_code_context: str,
        pr_context: Dict[str, Any]
    ) -> List[VerificationResult]:
        """Run deterministic verification tools."""
        results = []
        
        # Get the file content
        file_path = conflict.code_location.get("file_path")
        source_files = pr_context.get("source_files", {})
        test_files = pr_context.get("test_files", {})
        
        file_content = source_files.get(file_path) or test_files.get(file_path)
        if not file_content:
            return results
        
        files_to_check = {file_path: file_content}
        line_start = conflict.code_location.get("line_start")
        line_end = conflict.code_location.get("line_end")

        def build_result(tool: str, analysis) -> VerificationResult:
            relevant = self._relevant_tool_findings(
                tool, analysis.findings, line_start, line_end
            )
            summary = self._summarize_tool_output(tool, relevant)
            return VerificationResult(
                tool=tool,
                passed=not relevant and not analysis.error,
                output=summary,
                metadata={
                    "findings_count": len(relevant),
                    "total_findings": len(analysis.findings),
                    "error": analysis.error,
                },
            )

        # Run Semgrep for security patterns if security agent involved
        if "security" in conflict.agents_involved:
            semgrep_result = await static_analysis.run_semgrep(files_to_check)
            results.append(build_result("semgrep", semgrep_result))

        # Run Bandit for Python security
        if "security" in conflict.agents_involved and file_path.endswith('.py'):
            bandit_result = await static_analysis.run_bandit(files_to_check)
            results.append(build_result("bandit", bandit_result))

        # Run Ruff for code quality
        if file_path.endswith('.py'):
            ruff_result = await static_analysis.run_ruff(files_to_check)
            results.append(build_result("ruff", ruff_result))

        return results

    @staticmethod
    def _tool_finding_line(tool: str, finding: Dict[str, Any]) -> Optional[int]:
        if tool == "semgrep":
            return (finding.get("start") or {}).get("line")
        if tool == "bandit":
            return finding.get("line_number")
        if tool == "ruff":
            return (finding.get("location") or {}).get("row")
        return None

    def _relevant_tool_findings(
        self,
        tool: str,
        findings: List[Dict[str, Any]],
        line_start: Optional[int],
        line_end: Optional[int],
    ) -> List[Dict[str, Any]]:
        """Keep tool findings that overlap the disputed line range."""
        if line_start is None:
            return list(findings)
        upper = line_end or line_start
        relevant = []
        for finding in findings:
            line = self._tool_finding_line(tool, finding)
            if line is None or line_start - 3 <= line <= upper + 3:
                relevant.append(finding)
        return relevant

    def _summarize_tool_output(
        self, tool: str, findings: List[Dict[str, Any]]
    ) -> str:
        if not findings:
            return f"{tool} reported no issues in the disputed range."
        lines = [f"{tool} reported {len(findings)} issue(s):"]
        for finding in findings[:10]:
            if tool == "semgrep":
                rule_id = finding.get("check_id", "?")
                marker = "codereview."
                if marker in rule_id:
                    rule_id = rule_id[rule_id.find(marker):]
                message = (finding.get("extra") or {}).get("message", "")
                line = self._tool_finding_line(tool, finding)
                lines.append(f"- {rule_id} at line {line}: {message}")
            elif tool == "bandit":
                lines.append(
                    f"- {finding.get('test_id', '?')} at line "
                    f"{finding.get('line_number', '?')}: "
                    f"{finding.get('issue_text', '')}"
                )
            else:
                lines.append(
                    f"- {finding.get('code', '?')} at line "
                    f"{self._tool_finding_line(tool, finding)}: "
                    f"{finding.get('message', '')}"
                )
        return "\n".join(lines)

    
    _DISMISSIVE_TERMS = (
        "safe",
        "no vulnerability",
        "not vulnerable",
        "false positive",
        "no issue",
        "not a security",
        "handled correctly",
        "is secure",
        "sanitized",
    )

    @staticmethod
    def _severity_rank(severity: Optional[FindingSeverity]) -> int:
        if severity is None:
            return -1
        return {
            FindingSeverity.CRITICAL: 4,
            FindingSeverity.HIGH: 3,
            FindingSeverity.MEDIUM: 2,
            FindingSeverity.LOW: 1,
            FindingSeverity.INFO: 0,
        }.get(severity, -1)

    def _enforce_security_safety(
        self,
        conflict: ConflictDetection,
        conflicting_findings: List[AgentFinding],
        verification_results: List[VerificationResult],
        result: ConflictResolutionOutput,
    ) -> ConflictResolutionOutput:
        """Guardrail: automated adjudication may never clear a security finding.

        The adjudicator may *escalate* or confirm a security issue, but a
        resolution that dismisses one is always converted to ``unresolved`` and
        routed to the human checkpoint. Confirmed tool evidence is recorded in
        the reasoning so the human sees why.
        """
        security_findings = [
            finding
            for finding in conflicting_findings
            if finding.category == FindingCategory.SECURITY
            or self._agent_for(finding) == "security"
        ]
        if not security_findings:
            return result

        max_security_severity = max(
            (finding.severity for finding in security_findings),
            key=self._severity_rank,
        )
        tool_hits = [
            result_item
            for result_item in verification_results
            if result_item.tool in {"semgrep", "bandit"}
            and (
                result_item.metadata.get("findings_count", 0) > 0
                or result_item.metadata.get("total_findings", 0) > 0
            )
        ]
        decision_lower = (result.decision or "").lower()
        dismissive = any(term in decision_lower for term in self._DISMISSIVE_TERMS)
        downgraded = (
            self._severity_rank(result.final_severity)
            < self._severity_rank(max_security_severity)
        )

        if result.resolution_status == "unresolved":
            # Keep the reported severity at least as high as the specialists
            # claimed, and never let an unresolved conflict read as "safe".
            if downgraded:
                result.final_severity = max_security_severity
            if dismissive:
                result.decision = (
                    "Security concern remains unresolved and requires human "
                    "review before it can be dismissed."
                )
            return result

        if not (dismissive or downgraded):
            # Confirming or escalating a security finding is allowed.
            if self._severity_rank(result.final_severity) < self._severity_rank(
                max_security_severity
            ):
                result.final_severity = max_security_severity
            return result

        notes = [
            "Automated adjudication proposed dismissing a security finding; "
            "this is not permitted without human approval."
        ]
        if tool_hits:
            notes.append(
                "Deterministic tools still report security issues: "
                + "; ".join(
                    f"{item.tool} ({item.metadata.get('findings_count', 0)} in range)"
                    for item in tool_hits
                )
                + "."
            )
        if result.adjudicator_reasoning:
            notes.append(f"Adjudicator reasoning: {result.adjudicator_reasoning[:1000]}")

        result.resolution_status = "unresolved"
        result.final_severity = max_security_severity
        result.confidence = min(result.confidence, 50)
        result.decision = (
            "Security finding remains open. A human reviewer must approve or "
            "reject the dismissal before this PR can merge."
        )
        result.adjudicator_reasoning = "\n".join(notes)
        return result

    def _create_unresolved_resolution(
        self, 
        conflict: ConflictDetection, 
        reason: str
    ) -> ConflictResolutionOutput:
        """Create an unresolved resolution when resolution fails."""
        return ConflictResolutionOutput(
            conflict_id=conflict.conflict_id,
            conflicting_finding_ids=conflict.conflicting_finding_ids,
            conflict_type=conflict.conflict_type,
            adjudicator_reasoning=f"Resolution failed: {reason}. Requires human review.",
            decision="Unable to automatically resolve. Manual review required.",
            confidence=0,
            resolution_status="unresolved",
            resolved_by="adjudicator"
        )
    
    async def resolve_all_conflicts(
        self,
        conflicts: List[ConflictDetection],
        all_findings: List[AgentFinding],
        pr_context: Dict[str, Any],
        code_analysis: Dict[str, Any]
    ) -> List[ConflictResolutionOutput]:
        """Resolve all detected conflicts concurrently."""
        import asyncio

        semaphore = asyncio.Semaphore(3)

        async def _resolve_bounded(conflict: ConflictDetection) -> ConflictResolutionOutput:
            async with semaphore:
                logger.info(f"Resolving conflict {conflict.conflict_id} ({conflict.conflict_type.value})")
                return await self.resolve_conflict(
                    conflict, all_findings, pr_context, code_analysis
                )

        return list(await asyncio.gather(*(_resolve_bounded(c) for c in conflicts)))


# Singleton instance
conflict_resolution_agent = ConflictResolutionAgent()