"""Bug Detection Agent - detects logical errors and runtime issues."""
import logging
from typing import Dict, Any

from backend.app.schemas.agent_output import AgentOutput, AgentFinding, EvidenceType
from backend.app.services.llm import llm_service, BUG_DETECTION_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES

logger = logging.getLogger(__name__)


class BugDetectionAgent:
    """Agent that detects bugs and logical errors in code changes."""
    
    def __init__(self):
        self.chain = llm_service.create_structured_chain(
            system_prompt=BUG_DETECTION_SYSTEM_PROMPT,
            output_schema=AgentOutput,
            human_prompt_template=HUMAN_PROMPT_TEMPLATES["bug_detection"]
        )
    
    async def analyze(
        self, 
        pr_context: Dict[str, Any], 
        code_analysis: Dict[str, Any]
    ) -> AgentOutput:
        """Analyze PR for bugs."""
        try:
            # Prepare content for analysis
            changed_files_content = self._prepare_changed_files(pr_context)
            
            result = await self.chain.ainvoke({
                "pr_context": self._format_pr_context(pr_context),
                "code_analysis": self._format_code_analysis(code_analysis),
                "changed_files_content": changed_files_content,
            })
            
            # Ensure agent_name is set on the output and on every finding
            result.agent_name = "bug_detection"
            for finding in result.findings:
                finding.agent_name = "bug_detection"
            
            # Validate findings have evidence
            validated_findings = []
            for finding in result.findings:
                if self._validate_finding(finding, pr_context):
                    validated_findings.append(finding)
                else:
                    logger.warning(f"Dropping finding {finding.finding_id} - insufficient evidence")
            
            result.findings = validated_findings
            logger.info(f"Bug detection complete: {len(validated_findings)} findings")
            return result
            
        except Exception as e:
            logger.error(f"Bug detection failed: {e}")
            return AgentOutput(
                agent_name="bug_detection",
                findings=[],
                summary=f"Analysis failed: {str(e)}",
                errors=[str(e)]
            )
    
    def _format_pr_context(self, pr_context: Dict[str, Any]) -> str:
        """Format PR context for prompt."""
        return f"""
PR Title: {pr_context.get('pr_title', '')}
PR Description: {pr_context.get('pr_description', '')}
Source Branch: {pr_context.get('source_branch', '')}
Target Branch: {pr_context.get('target_branch', '')}
Head Commit: {pr_context.get('head_sha', '')}
Changed Files: {len(pr_context.get('files', []))}
"""
    
    def _format_code_analysis(self, code_analysis: Dict[str, Any]) -> str:
        """Format code analysis for prompt."""
        if isinstance(code_analysis, dict):
            return f"""
Changed Functions: {len(code_analysis.get('changed_functions', []))}
Changed Classes: {len(code_analysis.get('changed_classes', []))}
Imports: {len(code_analysis.get('imports', []))}
Test Files: {len(code_analysis.get('test_files', []))}
"""
        return str(code_analysis)
    
    def _prepare_changed_files(self, pr_context: Dict[str, Any]) -> str:
        """Prepare changed files content for analysis."""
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
            
            # Show the patch/hunks
            for hunk in patch.get("hunks", [])[:10]:
                content_parts.append(f"\n@@ -{hunk['source_start']},{hunk['source_length']} +{hunk['target_start']},{hunk['target_length']} @@")
                for line in hunk.get("lines", []):
                    content_parts.append(f"{line['line_type']}{line['target_line_no'] or ''}: {line['value']}")
            
            # Show surrounding context
            content_parts.append(f"\n--- FULL FILE CONTEXT ---")
            content_parts.append(file_content[:5000])
            if len(file_content) > 5000:
                content_parts.append(f"... (truncated, {len(file_content)} total chars)")
        
        return "\n".join(content_parts)
    
    def _validate_finding(self, finding: AgentFinding, pr_context: Dict[str, Any]) -> bool:
        """Validate that finding has proper evidence and location."""
        # Must have file path
        if not finding.file_path:
            return False
        
        # Must have at least one piece of evidence
        if not finding.evidence:
            return False
        
        # Evidence should reference actual code
        has_code_evidence = any(
            e.type == EvidenceType.CODE_SNIPPET and e.content.strip()
            for e in finding.evidence
        )
        
        if not has_code_evidence:
            return False
        
        # File should exist in PR
        source_files = pr_context.get("source_files", {})
        if finding.file_path not in source_files:
            # Check if it's a test file
            test_files = pr_context.get("test_files", {})
            if finding.file_path not in test_files:
                logger.warning(f"Finding references file not in PR: {finding.file_path}")
                return False
        
        return True


# Singleton instance
bug_detection_agent = BugDetectionAgent()