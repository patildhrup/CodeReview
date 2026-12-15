"""Review Synthesizer Agent - creates final prioritized review."""
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
from collections import defaultdict

from backend.app.schemas.agent_output import (
    AgentFinding, FinalReviewOutput, SynthesizedFinding, ConflictSummary,
    FindingSeverity
)
from backend.app.services.llm import llm_service, SYNTHESIZER_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES

logger = logging.getLogger(__name__)


class ReviewSynthesizerAgent:
    """Agent that synthesizes final review from all findings and conflict resolutions."""
    
    def __init__(self):
        self.chain = llm_service.create_structured_chain(
            system_prompt=SYNTHESIZER_SYSTEM_PROMPT,
            output_schema=FinalReviewOutput,
            human_prompt_template=HUMAN_PROMPT_TEMPLATES["synthesizer"]
        )
    
    def synthesize(
        self,
        review_id: str,
        pr_context: Optional[Dict[str, Any]],
        all_findings: List[AgentFinding],
        conflict_resolutions: List[Any],  # ConflictResolutionOutput
        code_analysis: Optional[Dict[str, Any]]
    ) -> FinalReviewOutput:
        """Synthesize final review (non-LLM, deterministic)."""
        pr_context = pr_context or {}
        code_analysis = code_analysis or {}
        try:
            # Process findings
            synthesized_findings = self._process_findings(all_findings, conflict_resolutions)
            
            # Process conflicts
            conflict_summaries = self._process_conflicts(conflict_resolutions)
            
            # Calculate severity summary
            severity_summary = self._calculate_severity_summary(synthesized_findings)
            
            # Determine overall status
            overall_status = self._determine_overall_status(
                synthesized_findings, conflict_summaries
            )
            
            # Count unresolved conflicts
            unresolved_count = sum(
                1 for c in conflict_summaries 
                if c.resolution_status == "unresolved"
            )
            
            return FinalReviewOutput(
                review_id=review_id,
                pr_url=pr_context.get("pr_url", ""),
                pr_title=pr_context.get("pr_title", ""),
                commit_sha=pr_context.get("head_sha", ""),
                generated_at=datetime.utcnow().isoformat(),
                findings=synthesized_findings,
                conflicts=conflict_summaries,
                severity_summary=severity_summary,
                total_findings=len(synthesized_findings),
                unresolved_conflicts_count=unresolved_count,
                overall_status=overall_status,
                metadata={
                    "agents_run": list(set(
                        f.agent_name or (f.finding_id.split('_')[0] if '_' in f.finding_id else "unknown")
                        for f in all_findings
                    )),
                    "files_analyzed": len(pr_context.get("source_files", {})),
                    "code_analysis_summary": {
                        "changed_functions": len(code_analysis.get("changed_functions", [])),
                        "changed_files": len(code_analysis.get("changed_files", [])),
                    }
                }
            )
            
        except Exception as e:
            logger.error(f"Review synthesis failed: {e}")
            return FinalReviewOutput(
                review_id=review_id,
                pr_url=pr_context.get("pr_url", ""),
                pr_title=pr_context.get("pr_title", ""),
                commit_sha=pr_context.get("head_sha", ""),
                generated_at=datetime.utcnow().isoformat(),
                findings=[],
                conflicts=[],
                severity_summary={},
                total_findings=0,
                unresolved_conflicts_count=0,
                overall_status="failed",
                metadata={"error": str(e)}
            )
    
    def _process_findings(
        self, 
        all_findings: List[AgentFinding],
        conflict_resolutions: List[Any]
    ) -> List[SynthesizedFinding]:
        """Process and deduplicate findings."""
        # Map conflict resolutions by finding ID
        conflict_map = {}
        for resolution in conflict_resolutions:
            for finding_id in resolution.conflicting_finding_ids:
                conflict_map[finding_id] = resolution
        
        # Group findings by (file, line_start, line_end, category) to detect duplicates
        finding_groups = defaultdict(list)
        for finding in all_findings:
            key = (
                finding.file_path,
                finding.line_start or 0,
                finding.line_end or 0,
                finding.category.value
            )
            finding_groups[key].append(finding)
        
        synthesized = []
        
        for key, findings in finding_groups.items():
            if len(findings) == 1:
                # Single finding, include as-is
                f = findings[0]
                resolution = conflict_map.get(f.finding_id)
                synthesized.append(self._to_synthesized(f, resolution))
            else:
                # Multiple findings at same location - deduplicate
                # Keep the one with highest severity, merge others
                primary = max(findings, key=lambda f: self._severity_rank(f.severity))
                others = [f for f in findings if f != primary]
                
                resolution = conflict_map.get(primary.finding_id)
                synth = self._to_synthesized(primary, resolution)
                
                # Merge related finding IDs
                for other in others:
                    synth.related_finding_ids.append(other.finding_id)
                    if other.recommendation and other.recommendation not in (synth.recommendation or ""):
                        if synth.recommendation:
                            synth.recommendation += f"\n\n[From {other.finding_id}]: {other.recommendation}"
                        else:
                            synth.recommendation = f"[From {other.finding_id}]: {other.recommendation}"
                
                synthesized.append(synth)
        
        # Sort by severity (critical first)
        synthesized.sort(key=lambda f: self._severity_rank(f.severity), reverse=True)
        
        return synthesized
    
    def _to_synthesized(
        self, 
        finding: AgentFinding, 
        resolution: Optional[Any]
    ) -> SynthesizedFinding:
        """Convert AgentFinding to SynthesizedFinding."""
        is_from_conflict = resolution is not None
        conflict_status = None
        
        if resolution:
            conflict_status = resolution.resolution_status
            # If resolved, use the resolution's severity
            if resolution.resolution_status == "resolved" and resolution.final_severity:
                severity = resolution.final_severity
            else:
                severity = finding.severity
        else:
            severity = finding.severity
        
        return SynthesizedFinding(
            finding_id=finding.finding_id,
            agent_name=(
                finding.agent_name
                or (finding.finding_id.split('_')[0] if '_' in finding.finding_id else "unknown")
            ),
            category=finding.category,
            title=finding.title,
            description=finding.description,
            file_path=finding.file_path,
            line_start=finding.line_start,
            line_end=finding.line_end,
            severity=severity,
            confidence=finding.confidence,
            claim=finding.claim,
            evidence=finding.evidence,
            recommendation=finding.recommendation,
            related_test=finding.related_test,
            is_from_conflict=is_from_conflict,
            conflict_resolution_status=conflict_status
        )
    
    def _process_conflicts(self, conflict_resolutions: List[Any]) -> List[ConflictSummary]:
        """Process conflict resolutions into summaries."""
        summaries = []
        
        for resolution in conflict_resolutions:
            # Determine conflicting agents from finding IDs
            aliases = {
                "bug": "bug_detection",
                "sec": "security",
                "perf": "performance",
                "test": "test_coverage",
                "tests": "test_coverage",
            }
            agents = set()
            for fid in resolution.conflicting_finding_ids:
                prefix = fid.split('_')[0].lower() if '_' in fid else "unknown"
                agents.add(aliases.get(prefix, prefix))

            # Check if this is an unresolved security conflict
            is_unresolved_security = (
                resolution.resolution_status == "unresolved" and
                any(
                    fid.lower().startswith(("sec", "security"))
                    or "security" in fid.lower()
                    or "injection" in fid.lower()
                    for fid in resolution.conflicting_finding_ids
                )
            )
            
            summaries.append(ConflictSummary(
                conflict_id=resolution.conflict_id,
                conflicting_agents=list(agents),
                conflict_type=resolution.conflict_type,
                summary=resolution.decision[:200] + "..." if len(resolution.decision) > 200 else resolution.decision,
                resolution_status=resolution.resolution_status,
                decision=resolution.decision,
                final_severity=resolution.final_severity,
                confidence=resolution.confidence,
                is_unresolved_security=is_unresolved_security
            ))
        
        return summaries
    
    def _calculate_severity_summary(self, findings: List[SynthesizedFinding]) -> Dict[str, int]:
        """Calculate finding counts by severity."""
        summary = defaultdict(int)
        for f in findings:
            summary[f.severity.value] += 1
        return dict(summary)
    
    def _determine_overall_status(
        self, 
        findings: List[SynthesizedFinding],
        conflicts: List[ConflictSummary]
    ) -> str:
        """Determine overall review status."""
        if not findings:
            return "no_issues_found"
        
        # Check for critical findings
        critical_count = sum(1 for f in findings if f.severity == FindingSeverity.CRITICAL)
        high_count = sum(1 for f in findings if f.severity == FindingSeverity.HIGH)
        
        # Check for unresolved security conflicts
        unresolved_security = any(c.is_unresolved_security for c in conflicts)
        
        if critical_count > 0 or unresolved_security:
            return "request_changes"
        elif high_count > 0:
            return "request_changes"
        elif len(findings) > 0:
            return "comment"
        else:
            return "approved"
    
    def _severity_rank(self, severity: FindingSeverity) -> int:
        """Get numeric rank for severity sorting."""
        ranks = {
            FindingSeverity.CRITICAL: 5,
            FindingSeverity.HIGH: 4,
            FindingSeverity.MEDIUM: 3,
            FindingSeverity.LOW: 2,
            FindingSeverity.INFO: 1,
        }
        return ranks.get(severity, 0)


# Singleton instance
review_synthesizer_agent = ReviewSynthesizerAgent()