"""Pydantic schemas for API requests, responses, and agent outputs."""
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, HttpUrl, validator
from uuid import UUID


# Enums matching database
class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    FETCHING_PR = "fetching_pr"
    ANALYZING_CODE = "analyzing_code"
    RUNNING_AGENTS = "running_agents"
    DETECTING_CONFLICTS = "detecting_conflicts"
    RESOLVING_CONFLICTS = "resolving_conflicts"
    SYNTHESIZING = "synthesizing"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    FAILED = "failed"


class AgentName(str, Enum):
    BUG_DETECTION = "bug_detection"
    SECURITY = "security"
    PERFORMANCE = "performance"
    TEST_COVERAGE = "test_coverage"
    CODE_ANALYSIS = "code_analysis"
    SYNTHESIZER = "synthesizer"
    CONFLICT_RESOLUTION = "conflict_resolution"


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


class ConflictStatus(str, Enum):
    DETECTED = "detected"
    RESOLVING = "resolving"
    RESOLVED = "resolved"
    PARTIALLY_RESOLVED = "partially_resolved"
    UNRESOLVED = "unresolved"


class ConflictType(str, Enum):
    CONTRADICTORY_CLAIMS = "contradictory_claims"
    OVERLAPPING_FINDINGS = "overlapping_findings"
    DIFFERENT_SEVERITY = "different_severity"
    MISSING_EVIDENCE = "missing_evidence"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"


# GitHub OAuth
class GitHubAuthRequest(BaseModel):
    code: str


class GitHubAuthResponse(BaseModel):
    access_token: str
    token_type: str
    scope: str
    user: "UserResponse"


class GitHubUserInfo(BaseModel):
    id: int
    login: str
    name: Optional[str] = None
    email: Optional[str] = None
    avatar_url: str


# User schemas
class UserBase(BaseModel):
    github_user_id: str
    username: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None


class UserCreate(UserBase):
    access_token: str
    refresh_token: Optional[str] = None
    token_expires_at: Optional[datetime] = None


class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    is_active: Optional[bool] = None


class UserResponse(UserBase):
    id: UUID
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Repository schemas
class RepositoryBase(BaseModel):
    github_repository_id: str
    repository_name: str
    repository_owner: str
    full_name: str
    private: bool = False
    default_branch: str = "main"


class RepositoryCreate(RepositoryBase):
    pass


class RepositoryResponse(RepositoryBase):
    id: UUID
    user_id: UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Review Session schemas
class ReviewSessionBase(BaseModel):
    pr_number: int
    pr_url: HttpUrl
    commit_sha: str
    pr_title: Optional[str] = None
    pr_description: Optional[str] = None
    source_branch: Optional[str] = None
    target_branch: Optional[str] = None


class ReviewSessionCreate(ReviewSessionBase):
    repository_id: UUID


class ReviewSessionUpdate(BaseModel):
    status: Optional[ReviewStatus] = None
    error_message: Optional[str] = None
    pr_title: Optional[str] = None
    pr_description: Optional[str] = None
    source_branch: Optional[str] = None
    target_branch: Optional[str] = None
    commit_sha: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class ReviewSessionResponse(ReviewSessionBase):
    id: UUID
    user_id: UUID
    repository_id: UUID
    status: ReviewStatus
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    repository: Optional[RepositoryResponse] = None

    class Config:
        from_attributes = True


# PR Submission
class PRSubmissionRequest(BaseModel):
    pr_url: HttpUrl = Field(..., description="GitHub Pull Request URL")
    
    @validator("pr_url")
    def validate_pr_url(cls, v):
        url_str = str(v)
        if "github.com" not in url_str or "/pull/" not in url_str:
            raise ValueError("Invalid GitHub PR URL format")
        return v


class PRSubmissionResponse(BaseModel):
    review_id: UUID
    status: ReviewStatus
    message: str


# Agent Finding schemas
class EvidenceItem(BaseModel):
    """Structured evidence for a finding."""
    type: str = Field(..., description="Type of evidence: code_snippet, test_result, static_analysis, documentation")
    content: str = Field(..., description="Evidence content")
    file_path: Optional[str] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    tool: Optional[str] = None  # semgrep, bandit, pytest, etc.
    rule_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class AgentFindingBase(BaseModel):
    finding_id: str = Field(..., description="Unique finding ID from agent")
    agent_name: AgentName
    category: FindingCategory
    title: str
    description: str
    file_path: str
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    severity: FindingSeverity
    confidence: int = Field(..., ge=0, le=100)
    claim: str = Field(..., description="The agent's claim about the code")
    evidence: Optional[List[EvidenceItem]] = None
    recommendation: Optional[str] = None
    related_test: Optional[str] = None
    related_finding_ids: Optional[List[str]] = None


class AgentFindingCreate(AgentFindingBase):
    review_id: UUID


class AgentFindingResponse(AgentFindingBase):
    id: UUID
    review_id: UUID
    raw_output: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


# Conflict schemas
class ConflictBase(BaseModel):
    conflict_id: str
    conflicting_finding_ids: List[str]
    conflict_type: ConflictType


class ConflictCreate(ConflictBase):
    review_id: UUID


class ConflictResponse(ConflictBase):
    id: UUID
    review_id: UUID
    status: ConflictStatus
    detected_at: datetime
    resolved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConflictResolutionBase(BaseModel):
    supporting_evidence: Optional[List[EvidenceItem]] = None
    opposing_evidence: Optional[List[EvidenceItem]] = None
    verification_results: Optional[Dict[str, Any]] = None
    adjudicator_reasoning: Optional[str] = None
    decision: str
    final_severity: Optional[FindingSeverity] = None
    confidence: int = Field(..., ge=0, le=100)
    resolution_status: ConflictStatus
    resolved_by: Optional[str] = None


class ConflictResolutionCreate(ConflictResolutionBase):
    conflict_id: UUID


class ConflictResolutionResponse(ConflictResolutionBase):
    id: UUID
    conflict_id: UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Final Review schemas
class ReviewFinding(BaseModel):
    """Simplified finding for final review output."""
    finding_id: str
    agent_name: AgentName
    category: FindingCategory
    title: str
    description: str
    file_path: str
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    severity: FindingSeverity
    confidence: int
    claim: str
    evidence: Optional[List[EvidenceItem]] = None
    recommendation: Optional[str] = None
    related_test: Optional[str] = None
    is_from_conflict: bool = False
    conflict_resolution_status: Optional[ConflictStatus] = None


class ConflictSummary(BaseModel):
    """Summary of a conflict for final review."""
    conflict_id: str
    conflicting_agents: List[AgentName]
    conflict_type: ConflictType
    summary: str
    resolution_status: ConflictStatus
    decision: str
    final_severity: Optional[FindingSeverity] = None
    confidence: int
    is_unresolved_security: bool = False


class FinalReviewData(BaseModel):
    """Complete final review structure."""
    review_id: UUID
    pr_url: str
    pr_title: str
    commit_sha: str
    generated_at: datetime
    findings: List[ReviewFinding]
    conflicts: List[ConflictSummary]
    severity_summary: Dict[str, int]
    total_findings: int
    unresolved_conflicts_count: int
    overall_status: str
    metadata: Dict[str, Any] = {}


class FinalReviewResponse(BaseModel):
    id: UUID
    review_id: UUID
    review_data: Dict[str, Any]  # stored JSON from FinalReviewData; passed through to frontend
    severity_summary: Dict[str, int]
    total_findings: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    info_count: int
    unresolved_conflicts: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Approval schemas
class ApprovalRequest(BaseModel):
    approval_status: ApprovalStatus
    edited_review_data: Optional[FinalReviewData] = None
    rejection_reason: Optional[str] = None


class ApprovalResponse(BaseModel):
    id: UUID
    review_id: UUID
    user_id: UUID
    approval_status: ApprovalStatus
    edited_review_data: Optional[FinalReviewData] = None
    rejection_reason: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# GitHub Review Publishing
class GitHubReviewComment(BaseModel):
    """Comment to post on GitHub PR."""
    path: str
    line: int
    body: str
    side: Literal["LEFT", "RIGHT"] = "RIGHT"


class GitHubReviewRequest(BaseModel):
    """Request to publish review to GitHub."""
    event: Literal["COMMENT", "APPROVE", "REQUEST_CHANGES"] = "COMMENT"
    body: str
    comments: List[GitHubReviewComment] = []


class GitHubReviewResponse(BaseModel):
    id: int
    html_url: str
    state: str
    submitted_at: datetime


# Agent Status for monitoring
class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentProgress(BaseModel):
    agent_name: AgentName
    status: AgentStatus
    progress: int = Field(default=0, ge=0, le=100)
    message: Optional[str] = None
    findings_count: int = 0
    error: Optional[str] = None


class ReviewProgress(BaseModel):
    review_id: UUID
    status: ReviewStatus
    current_step: str
    overall_progress: int = Field(default=0, ge=0, le=100)
    agents: List[AgentProgress]
    started_at: Optional[datetime] = None
    estimated_completion: Optional[datetime] = None


# Webhook
class GitHubWebhookEvent(BaseModel):
    action: str
    pull_request: Dict[str, Any]
    repository: Dict[str, Any]
    sender: Dict[str, Any]


# Error Response
class ErrorResponse(BaseModel):
    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# Health Check
class HealthCheckResponse(BaseModel):
    status: str
    version: str
    timestamp: datetime
    database: str
    github_api: str
    groq_api: str