"""Conflict Resolution Agent - resolves disagreements between specialist agents."""
import logging
import uuid
from typing import Dict, List, Any, Optional, Set
from collections import defaultdict

from backend.app.schemas.agent_output import (
    AgentFinding, ConflictDetection, ConflictResolutionOutput, 
    ConflictType, FindingSeverity, EvidenceItem, EvidenceType, VerificationResult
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
        """Detect conflicts between findings from different agents."""
        conflicts = []
        
        # Group findings by file and line range
        location_groups = defaultdict(list)
        for finding in all_findings:
            key = (finding.file_path, finding.line_start or 0, finding.line_end or 0)
            location_groups[key].append(finding)
        
        # Check each group for conflicts
        for (file_path, line_start, line_end), findings in location_groups.items():
            if len(findings) < 2:
                continue
            
            # Check for contradictory claims
            conflict = self._check_contradictory_claims(findings, file_path, line_start, line_end)
            if conflict:
                conflicts.append(conflict)
                continue
            
            # Check for overlapping findings (same issue, different agents)
            conflict = self._check_overlapping_findings(findings, file_path, line_start, line_end)
            if conflict:
                conflicts.append(conflict)
                continue
            
            # Check for different severity assessments
            conflict = self._check_severity_conflict(findings, file_path, line_start, line_end)
            if conflict:
                conflicts.append(conflict)
        
        logger.info(f"Detected {len(conflicts)} conflicts from {len(all_findings)} findings")
        return conflicts
    
    def _check_contradictory_claims(
        self, 
        findings: List[AgentFinding], 
        file_path: str, 
        line_start: int, 
        line_end: int
    ) -> Optional[ConflictDetection]:
        """Check if findings have contradictory claims."""
        # Group by agent
        by_agent = defaultdict(list)
        for f in findings:
            by_agent[f.finding_id.split('_')[0] if '_' in f.finding_id else 'unknown'].append(f)
        
        agents = list(by_agent.keys())
        if len(agents) < 2:
            return None
        
        # Look for security vs bug contradictions (common pattern)
        security_findings = [f for f in findings if f.category.value == "security"]
        bug_findings = [f for f in findings if f.category.value == "bug"]
        
        if security_findings and bug_findings:
            # Check if security says "vulnerable" and bug says "works correctly"
            for sec in security_findings:
                for bug in bug_findings:
                    if self._claims_contradict(sec.claim, bug.claim):
                        return ConflictDetection(
                            conflict_id=str(uuid.uuid4())[:8],
                            conflicting_finding_ids=[sec.finding_id, bug.finding_id],
                            conflict_type=ConflictType.CONTRADICTORY_CLAIMS,
                            description=f"Security agent claims vulnerability, bug agent claims correct behavior",
                            agents_involved=["security", "bug_detection"],
                            code_location={
                                "file_path": file_path,
                                "line_start": line_start,
                                "line_end": line_end
                            }
                        )
        
        # Check for other contradictory pairs
        for i, f1 in enumerate(findings):
            for f2 in findings[i+1:]:
                if self._claims_contradict(f1.claim, f2.claim):
                    return ConflictDetection(
                        conflict_id=str(uuid.uuid4())[:8],
                        conflicting_finding_ids=[f1.finding_id, f2.finding_id],
                        conflict_type=ConflictType.CONTRADICTORY_CLAIMS,
                        description=f"Contradictory claims between {f1.finding_id} and {f2.finding_id}",
                        agents_involved=[f1.finding_id.split('_')[0], f2.finding_id.split('_')[0]],
                        code_location={
                            "file_path": file_path,
                            "line_start": line_start,
                            "line_end": line_end
                        }
                    )
        
        return None
    
    def _check_overlapping_findings(
        self, 
        findings: List[AgentFinding], 
        file_path: str, 
        line_start: int, 
        line_end: int
    ) -> Optional[ConflictDetection]:
        """Check if findings are overlapping (same issue reported by multiple agents)."""
        # If multiple agents report same category issue at same location
        by_category = defaultdict(list)
        for f in findings:
            by_category[f.category.value].append(f)
        
        for category, cat_findings in by_category.items():
            if len(cat_findings) > 1:
                agents = list(set(f.finding_id.split('_')[0] for f in cat_findings))
                if len(agents) > 1:
                    return ConflictDetection(
                        conflict_id=str(uuid.uuid4())[:8],
                        conflicting_finding_ids=[f.finding_id for f in cat_findings],
                        conflict_type=ConflictType.OVERLAPPING_FINDINGS,
                        description=f"Multiple agents ({', '.join(agents)}) report {category} issue at same location",
                        agents_involved=agents,
                        code_location={
                            "file_path": file_path,
                            "line_start": line_start,
                            "line_end": line_end
                        }
                    )
        return None
    
    def _check_severity_conflict(
        self, 
        findings: List[AgentFinding], 
        file_path: str, 
        line_start: int, 
        line_end: int
    ) -> Optional[ConflictDetection]:
        """Check if agents assign significantly different severities."""
        severities = [f.severity for f in findings]
        unique_severities = set(severities)
        
        if len(unique_severities) > 1:
            # Check if difference is significant (e.g., critical vs low)
            severity_order = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
            severity_values = [severity_order.get(s.value, 0) for s in severities]
            
            if max(severity_values) - min(severity_values) >= 2:
                return ConflictDetection(
                    conflict_id=str(uuid.uuid4())[:8],
                    conflicting_finding_ids=[f.finding_id for f in findings],
                    conflict_type=ConflictType.DIFFERENT_SEVERITY,
                    description=f"Agents assign different severities: {', '.join(s.value for s in unique_severities)}",
                    agents_involved=list(set(f.finding_id.split('_')[0] for f in findings)),
                    code_location={
                        "file_path": file_path,
                        "line_start": line_start,
                        "line_end": line_end
                    }
                )
        return None
    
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
                        "agent": f.finding_id.split('_')[0],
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
            if func.file_path == file_path:
                if func.line_start <= line_start <= func.line_end:
                    related.append(f"- {func.name} (lines {func.line_start}-{func.line_end})")
        
        if not related:
            return "No changed functions directly at this location"
        
        return "\n".join(related)
    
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
        
        # Run Semgrep for security patterns if security agent involved
        if "security" in conflict.agents_involved:
            semgrep_result = await static_analysis.run_semgrep(files_to_check)
            results.append(VerificationResult(
                tool="semgrep",
                passed=semgrep_result.passed,
                output=semgrep_result.output,
                metadata={"findings_count": len(semgrep_result.findings)}
            ))
        
        # Run Bandit for Python security
        if "security" in conflict.agents_involved and file_path.endswith('.py'):
            bandit_result = await static_analysis.run_bandit(files_to_check)
            results.append(VerificationResult(
                tool="bandit",
                passed=bandit_result.passed,
                output=bandit_result.output,
                metadata={"findings_count": len(bandit_result.findings)}
            ))
        
        # Run Ruff for code quality
        if file_path.endswith('.py'):
            ruff_result = await static_analysis.run_ruff(files_to_check)
            results.append(VerificationResult(
                tool="ruff",
                passed=ruff_result.passed,
                output=ruff_result.output,
                metadata={"findings_count": len(ruff_result.findings)}
            ))
        
        return results
    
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
        """Resolve all detected conflicts."""
        resolutions = []
        
        for conflict in conflicts:
            logger.info(f"Resolving conflict {conflict.conflict_id} ({conflict.conflict_type.value})")
            resolution = await self.resolve_conflict(
                conflict, all_findings, pr_context, code_analysis
            )
            resolutions.append(resolution)
        
        return resolutions


# Singleton instance
conflict_resolution_agent = ConflictResolutionAgent()