"""Security Agent - detects security vulnerabilities."""
import logging
from typing import Dict, List, Any

from backend.app.schemas.agent_output import AgentOutput, AgentFinding, FindingSeverity, FindingCategory, EvidenceItem, EvidenceType
from backend.app.services.llm import llm_service, SECURITY_SYSTEM_PROMPT, HUMAN_PROMPT_TEMPLATES

logger = logging.getLogger(__name__)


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
            
            result = await self.chain.ainvoke({
                "pr_context": self._format_pr_context(pr_context),
                "code_analysis": self._format_code_analysis(code_analysis),
                "changed_files_content": changed_files_content,
            })
            
            result.agent_name = "security"
            
            # Validate findings
            validated_findings = []
            for finding in result.findings:
                if self._validate_finding(finding, pr_context):
                    validated_findings.append(finding)
                else:
                    logger.warning(f"Dropping security finding {finding.finding_id} - insufficient evidence")
            
            result.findings = validated_findings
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
            
            content_parts.append(f"\n--- FULL FILE CONTEXT ---")
            content_parts.append(file_content[:5000])
            if len(file_content) > 5000:
                content_parts.append(f"... (truncated, {len(file_content)} total chars)")
        
        return "\n".join(content_parts)
    
    def _validate_finding(self, finding: AgentFinding, pr_context: Dict[str, Any]) -> bool:
        if not finding.file_path:
            return False
        
        if not finding.evidence:
            return False
        
        has_code_evidence = any(
            e.type == EvidenceType.CODE_SNIPPET and e.content.strip()
            for e in finding.evidence
        )
        
        if not has_code_evidence:
            return False
        
        source_files = pr_context.get("source_files", {})
        test_files = pr_context.get("test_files", {})
        
        if finding.file_path not in source_files and finding.file_path not in test_files:
            logger.warning(f"Security finding references file not in PR: {finding.file_path}")
            return False
        
        return True


# Singleton instance
security_agent = SecurityAgent()