"""LangGraph state definition for the review workflow."""
from typing import Dict, List, Any, Optional, TypedDict
from uuid import UUID
from datetime import datetime

from backend.app.schemas.agent_output import (
    AgentFinding, CodeAnalysisOutput, ConflictDetection, 
    ConflictResolutionOutput, FinalReviewOutput
)
from backend.app.database.models import ReviewStatus


class PRContext(TypedDict):
    """PR context fetched from GitHub."""
    owner: str
    repo: str
    pr_number: int
    pr_title: str
    pr_description: str
    source_branch: str
    target_branch: str
    head_sha: str
    base_sha: str
    files: List[Dict[str, Any]]
    patches: Dict[str, Any]
    source_files: Dict[str, str]
    test_files: Dict[str, str]
    pr_url: str
    repository: Dict[str, Any]


class ReviewState(TypedDict):
    """Complete state for the review workflow."""
    # Input
    review_id: UUID
    user_id: UUID
    pr_url: str
    access_token: str
    
    # PR Context (populated by fetch_pr)
    pr_context: Optional[PRContext]
    
    # Code Analysis (populated by analyze_code)
    code_analysis: Optional[CodeAnalysisOutput]
    
    # Specialist Agent Findings
    bug_findings: List[AgentFinding]
    security_findings: List[AgentFinding]
    performance_findings: List[AgentFinding]
    test_coverage_findings: List[AgentFinding]
    
    # All findings combined
    all_findings: List[AgentFinding]
    
    # Conflict Detection & Resolution
    conflicts: List[ConflictDetection]
    conflict_resolutions: List[ConflictResolutionOutput]
    
    # Final Review
    final_review: Optional[FinalReviewOutput]
    
    # Workflow Control
    status: ReviewStatus
    current_step: str
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    
    # Human Approval
    approval_status: Optional[str]  # pending, approved, rejected, edited
    edited_review: Optional[FinalReviewOutput]
    
    # GitHub Publishing
    github_review_id: Optional[int]
    github_review_url: Optional[str]


def create_initial_state(
    review_id: UUID,
    user_id: UUID,
    pr_url: str,
    access_token: str
) -> ReviewState:
    """Create initial workflow state."""
    return ReviewState(
        review_id=review_id,
        user_id=user_id,
        pr_url=pr_url,
        access_token=access_token,
        pr_context=None,
        code_analysis=None,
        bug_findings=[],
        security_findings=[],
        performance_findings=[],
        test_coverage_findings=[],
        all_findings=[],
        conflicts=[],
        conflict_resolutions=[],
        final_review=None,
        status=ReviewStatus.PENDING,
        current_step="fetch_pr",
        error_message=None,
        started_at=None,
        completed_at=None,
        approval_status=None,
        edited_review=None,
        github_review_id=None,
        github_review_url=None,
    )