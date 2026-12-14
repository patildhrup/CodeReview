"""Structured output schemas for AI agents using Pydantic."""
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field
from enum import Enum


class FindingSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingCategory(str, Enum):
    BUG = "bug"
    SECURITY = "security"
    PERFORMANCE = "performance"
    TEST_COVERAGE = "test_coverage"
    CODE_STYLE = "code_style"
    DOCUMENTATION = "documentation"
    ARCHITECTURE = "architecture"


class EvidenceType(str, Enum):
    CODE_SNIPPET = "code_snippet"
    TEST_RESULT = "test_result"
    STATIC_ANALYSIS = "static_analysis"
    DOCUMENTATION = "documentation"
    PATTERN_MATCH = "pattern_match"


class EvidenceItem(BaseModel):
    """Structured evidence for a finding."""
    type: EvidenceType = Field(..., description="Type of evidence")
    content: str = Field(..., description="Evidence content (code snippet, error message, etc.)")
    file_path: Optional[str] = Field(None, description="Source file path")
    line_start: Optional[int] = Field(None, description="Starting line number")
    line_end: Optional[int] = Field(None, description="Ending line number")
    tool: Optional[str] = Field(None, description="Tool that generated this evidence (semgrep, bandit, pytest, etc.)")
    rule_id: Optional[str] = Field(None, description="Rule ID from static analysis tool")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


class AgentFinding(BaseModel):
    """Structured finding from a specialist agent."""
    finding_id: str = Field(..., description="Unique identifier for this finding")
    agent_name: str = Field("", description="Specialist agent that produced the finding")
    category: FindingCategory
    title: str = Field(..., max_length=200, description="Brief title of the finding")
    description: str = Field(..., description="Detailed description of the issue")
    file_path: str = Field(..., description="Path to the file containing the issue")
    line_start: Optional[int] = Field(None, ge=1, description="Starting line number")
    line_end: Optional[int] = Field(None, ge=1, description="Ending line number")
    severity: FindingSeverity
    confidence: int = Field(..., ge=0, le=100, description="Confidence score 0-100")
    claim: str = Field(..., description="The agent's specific claim about the code behavior")
    evidence: List[EvidenceItem] = Field(default_factory=list, description="Supporting evidence")
    recommendation: Optional[str] = Field(None, description="Suggested fix or improvement")
    related_test: Optional[str] = Field(None, description="Path to related test file if applicable")
    related_finding_ids: List[str] = Field(default_factory=list, description="IDs of related findings from other agents")


class AgentOutput(BaseModel):
    """Complete output from a specialist agent."""
    agent_name: str
    findings: List[AgentFinding] = Field(default_factory=list)
    summary: str = Field(..., description="Summary of analysis")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)


# Code Analysis Agent Output
class CodeStructure(BaseModel):
    """Represents a code structure (function, class, etc.)."""
    name: str
    type: Literal["function", "class", "method", "variable", "import"]
    file_path: str
    line_start: int
    line_end: int
    signature: Optional[str] = None
    docstring: Optional[str] = None
    dependencies: List[str] = Field(default_factory=list)


class ImportInfo(BaseModel):
    """Information about an import."""
    module: str
    names: List[str]
    file_path: str
    line: int


class ChangedFunction(BaseModel):
    """A function that was modified in the PR."""
    name: str
    file_path: str
    line_start: int
    line_end: int
    change_type: Literal["added", "modified", "removed"]
    signature: Optional[str] = None
    surrounding_context: Optional[str] = None


class CodeAnalysisOutput(BaseModel):
    """Output from the Code Analysis Agent."""
    agent_name: Literal["code_analysis"] = "code_analysis"
    pr_structure: Dict[str, Any] = Field(default_factory=dict)
    changed_files: List[str] = Field(default_factory=list)
    changed_functions: List[ChangedFunction] = Field(default_factory=list)
    changed_classes: List[CodeStructure] = Field(default_factory=list)
    imports: List[ImportInfo] = Field(default_factory=list)
    dependencies: Dict[str, List[str]] = Field(default_factory=dict)
    test_files: List[str] = Field(default_factory=list)
    related_test_files: Dict[str, List[str]] = Field(default_factory=dict)
    summary: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)


# Conflict Resolution Schemas
class ConflictType(str, Enum):
    CONTRADICTORY_CLAIMS = "contradictory_claims"
    OVERLAPPING_FINDINGS = "overlapping_findings"
    DIFFERENT_SEVERITY = "different_severity"
    MISSING_EVIDENCE = "missing_evidence"


class VerificationResult(BaseModel):
    """Result from deterministic verification tool."""
    tool: str
    rule_id: Optional[str] = None
    passed: bool
    output: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ConflictDetection(BaseModel):
    """Detected conflict between findings."""
    conflict_id: str
    conflicting_finding_ids: List[str]
    conflict_type: ConflictType
    description: str
    agents_involved: List[str]
    code_location: Dict[str, Any]  # file_path, line_start, line_end


class ConflictResolutionOutput(BaseModel):
    """Output from conflict resolution process."""
    conflict_id: str
    conflicting_finding_ids: List[str]
    conflict_type: ConflictType
    supporting_evidence: List[EvidenceItem] = Field(default_factory=list)
    opposing_evidence: List[EvidenceItem] = Field(default_factory=list)
    verification_results: List[VerificationResult] = Field(default_factory=list)
    adjudicator_reasoning: str
    decision: str
    final_severity: Optional[FindingSeverity] = None
    confidence: int = Field(..., ge=0, le=100)
    resolution_status: Literal["resolved", "partially_resolved", "unresolved"]
    resolved_by: Literal["adjudicator", "human"] = "adjudicator"


# Review Synthesis
class SynthesizedFinding(BaseModel):
    """Finding in the final synthesized review."""
    finding_id: str
    agent_name: str
    category: FindingCategory
    title: str
    description: str
    file_path: str
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    severity: FindingSeverity
    confidence: int
    claim: str
    evidence: List[EvidenceItem] = Field(default_factory=list)
    recommendation: Optional[str] = None
    related_test: Optional[str] = None
    related_finding_ids: List[str] = Field(default_factory=list)
    is_from_conflict: bool = False
    conflict_resolution_status: Optional[str] = None


class ConflictSummary(BaseModel):
    """Conflict summary for final review."""
    conflict_id: str
    conflicting_agents: List[str]
    conflict_type: ConflictType
    summary: str
    resolution_status: Literal["resolved", "partially_resolved", "unresolved"]
    decision: str
    final_severity: Optional[FindingSeverity] = None
    confidence: int
    is_unresolved_security: bool = False


class FinalReviewOutput(BaseModel):
    """Complete final review output."""
    review_id: str
    pr_url: str
    pr_title: str
    commit_sha: str
    generated_at: str
    findings: List[SynthesizedFinding] = Field(default_factory=list)
    conflicts: List[ConflictSummary] = Field(default_factory=list)
    severity_summary: Dict[str, int] = Field(default_factory=dict)
    total_findings: int = 0
    unresolved_conflicts_count: int = 0
    overall_status: str
    metadata: Dict[str, Any] = Field(default_factory=dict)