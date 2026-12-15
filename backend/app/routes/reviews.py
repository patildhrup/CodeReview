"""Review API routes."""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.core.security import get_current_user, get_optional_db
from backend.app.database.connection import get_db
from backend.app.database.models import (
    ReviewSession, Repository, User, AgentFinding, Conflict, ConflictResolution, 
    FinalReview, Approval, ReviewStatus, AgentName, ApprovalStatus
)
from backend.app.graph.workflow import run_review_workflow
from backend.app.schemas import (
    PRSubmissionRequest, PRSubmissionResponse, ReviewSessionResponse,
    AgentFindingResponse, ConflictResponse, ConflictResolutionResponse,
    FinalReviewResponse, ApprovalRequest, ApprovalResponse,
    ReviewProgress, AgentProgress, AgentStatus, AgentName as SchemaAgentName
)
from backend.app.github.client import GitHubClient, parse_pr_url, verify_commit_unchanged

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.post("", response_model=PRSubmissionResponse)
async def create_review(
    request: PRSubmissionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a PR for review."""
    if not current_user.access_token:
        raise HTTPException(
            status_code=401,
            detail="GitHub access token missing. Please log out and sign in again with GitHub.",
        )

    try:
        owner, repo_name, pr_number = parse_pr_url(str(request.pr_url))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    full_name = f"{owner}/{repo_name}"
    repository = db.query(Repository).filter(Repository.full_name == full_name).first()
    if not repository:
        import httpx
        try:
            async with GitHubClient(current_user.access_token) as client:
                repo_data = await client.get_repository(owner, repo_name)
        except httpx.HTTPStatusError as gh_exc:
            if gh_exc.response.status_code == 401:
                raise HTTPException(
                    status_code=401,
                    detail="GitHub token is invalid or expired. Please log out and sign in again with GitHub.",
                ) from gh_exc
            raise HTTPException(
                status_code=gh_exc.response.status_code,
                detail=f"Failed to access GitHub repository {full_name}: {gh_exc}",
            ) from gh_exc
        repository = Repository(
            user_id=current_user.id,
            github_repository_id=str(repo_data["id"]),
            repository_name=repo_data["name"],
            repository_owner=repo_data["owner"]["login"],
            full_name=repo_data["full_name"],
            private=repo_data.get("private", False),
            default_branch=repo_data.get("default_branch", "main"),
        )
        db.add(repository)
        db.commit()
        db.refresh(repository)

    # Reuse or reset existing review session for this repository + PR number
    review = db.query(ReviewSession).filter(
        ReviewSession.repository_id == repository.id,
        ReviewSession.pr_number == pr_number,
    ).first()

    if review:
        # Clear previous run artifacts so re-running the PR never hits unique key conflicts
        db.query(AgentFinding).filter(AgentFinding.review_id == review.id).delete()
        db.query(Conflict).filter(Conflict.review_id == review.id).delete()
        db.query(FinalReview).filter(FinalReview.review_id == review.id).delete()
        db.query(Approval).filter(Approval.review_id == review.id).delete()
        review.user_id = current_user.id
        review.pr_url = str(request.pr_url)
        review.status = ReviewStatus.PENDING
        review.error_message = None
        review.started_at = None
        review.completed_at = None
    else:
        review = ReviewSession(
            user_id=current_user.id,
            repository_id=repository.id,
            pr_number=pr_number,
            pr_url=str(request.pr_url),
            commit_sha="",
            status=ReviewStatus.PENDING,
        )
        db.add(review)

    db.commit()
    db.refresh(review)

    # Run workflow in background
    background_tasks.add_task(
        run_review_workflow_background,
        str(review.id),
        str(current_user.id),
        str(request.pr_url),
        current_user.access_token,
    )

    return PRSubmissionResponse(
        review_id=review.id,
        status=review.status,
        message="Review started. Check progress via GET /reviews/{review_id}"
    )


async def run_review_workflow_background(
    review_id: str,
    user_id: str,
    pr_url: str,
    access_token: str
):
    """Background task to run review workflow."""
    try:
        await run_review_workflow(review_id, user_id, pr_url, access_token)
    except Exception as e:
        logger.error(f"Background workflow failed for {review_id}: {e}")


@router.get("", response_model=List[ReviewSessionResponse])
async def list_reviews(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: Optional[ReviewStatus] = None,
    db: Optional[Session] = Depends(get_optional_db),
    current_user: User = Depends(get_current_user),
):
    """List user's review sessions."""
    if db is None:
        return []
    query = db.query(ReviewSession).filter(ReviewSession.user_id == current_user.id)
    
    if status:
        query = query.filter(ReviewSession.status == status)
    
    reviews = query.order_by(desc(ReviewSession.created_at)).offset(skip).limit(limit).all()
    
    return [
        ReviewSessionResponse(
            id=r.id,
            user_id=r.user_id,
            repository_id=r.repository_id,
            pr_number=r.pr_number,
            pr_url=r.pr_url,
            commit_sha=r.commit_sha,
            pr_title=r.pr_title,
            pr_description=r.pr_description,
            source_branch=r.source_branch,
            target_branch=r.target_branch,
            status=r.status,
            error_message=r.error_message,
            started_at=r.started_at,
            completed_at=r.completed_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in reviews
    ]


@router.get("/{review_id}", response_model=ReviewSessionResponse)
async def get_review(
    review_id: UUID,
    db: Session = Depends(get_db),
):
    """Get review session details."""
    review = db.query(ReviewSession).filter(ReviewSession.id == review_id).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    return ReviewSessionResponse(
        id=review.id,
        user_id=review.user_id,
        repository_id=review.repository_id,
        pr_number=review.pr_number,
        pr_url=review.pr_url,
        commit_sha=review.commit_sha,
        pr_title=review.pr_title,
        pr_description=review.pr_description,
        source_branch=review.source_branch,
        target_branch=review.target_branch,
        status=review.status,
        error_message=review.error_message,
        started_at=review.started_at,
        completed_at=review.completed_at,
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


@router.get("/{review_id}/progress", response_model=ReviewProgress)
async def get_review_progress(
    review_id: UUID,
    db: Session = Depends(get_db),
):
    """Get real-time review progress."""
    review = db.query(ReviewSession).filter(ReviewSession.id == review_id).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    # Get agent progress from database
    agents = []
    for agent_name in SchemaAgentName:
        if agent_name in [SchemaAgentName.BUG_DETECTION, SchemaAgentName.SECURITY, 
                          SchemaAgentName.PERFORMANCE, SchemaAgentName.TEST_COVERAGE]:
            findings_count = db.query(AgentFinding).filter(
                AgentFinding.review_id == review_id,
                AgentFinding.agent_name == AgentName(agent_name.value)
            ).count()
            
            # Determine status based on review status and findings
            if review.status in [ReviewStatus.PENDING, ReviewStatus.FETCHING_PR, ReviewStatus.ANALYZING_CODE]:
                status = AgentStatus.PENDING
            elif review.status == ReviewStatus.RUNNING_AGENTS:
                status = AgentStatus.RUNNING if findings_count == 0 else AgentStatus.COMPLETED
            elif review.status in [ReviewStatus.DETECTING_CONFLICTS, ReviewStatus.RESOLVING_CONFLICTS, ReviewStatus.SYNTHESIZING]:
                status = AgentStatus.COMPLETED
            elif review.status == ReviewStatus.FAILED:
                status = AgentStatus.FAILED
            else:
                status = AgentStatus.COMPLETED
            
            agents.append(AgentProgress(
                agent_name=agent_name,
                status=status,
                progress=100 if status == AgentStatus.COMPLETED else (50 if status == AgentStatus.RUNNING else 0),
                findings_count=findings_count,
            ))
    
    # Calculate overall progress
    completed_agents = sum(1 for a in agents if a.status == AgentStatus.COMPLETED)
    status_progress = {
        ReviewStatus.PENDING: 5,
        ReviewStatus.FETCHING_PR: 15,
        ReviewStatus.ANALYZING_CODE: 25,
        ReviewStatus.RUNNING_AGENTS: 30 + int((completed_agents / 4) * 35),
        ReviewStatus.DETECTING_CONFLICTS: 70,
        ReviewStatus.RESOLVING_CONFLICTS: 80,
        ReviewStatus.SYNTHESIZING: 90,
        ReviewStatus.AWAITING_APPROVAL: 100,
        ReviewStatus.APPROVED: 100,
        ReviewStatus.REJECTED: 100,
        ReviewStatus.PUBLISHING: 95,
        ReviewStatus.PUBLISHED: 100,
        ReviewStatus.FAILED: 0,
    }
    
    return ReviewProgress(
        review_id=review.id,
        status=review.status,
        current_step=review.status.value,
        overall_progress=status_progress.get(review.status, 0),
        agents=agents,
        started_at=review.started_at,
    )


@router.get("/{review_id}/agents", response_model=List[AgentProgress])
async def get_agent_status(
    review_id: UUID,
    db: Session = Depends(get_db),
):
    """Get status of all specialist agents."""
    review = db.query(ReviewSession).filter(ReviewSession.id == review_id).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    agents = []
    for agent_name in [SchemaAgentName.BUG_DETECTION, SchemaAgentName.SECURITY, 
                       SchemaAgentName.PERFORMANCE, SchemaAgentName.TEST_COVERAGE]:
        findings_count = db.query(AgentFinding).filter(
            AgentFinding.review_id == review_id,
            AgentFinding.agent_name == AgentName(agent_name.value)
        ).count()
        
        if review.status in [ReviewStatus.PENDING, ReviewStatus.FETCHING_PR, ReviewStatus.ANALYZING_CODE]:
            status = AgentStatus.PENDING
        elif review.status == ReviewStatus.RUNNING_AGENTS:
            status = AgentStatus.RUNNING if findings_count == 0 else AgentStatus.COMPLETED
        elif review.status in [ReviewStatus.DETECTING_CONFLICTS, ReviewStatus.RESOLVING_CONFLICTS, ReviewStatus.SYNTHESIZING, ReviewStatus.AWAITING_APPROVAL, ReviewStatus.APPROVED]:
            status = AgentStatus.COMPLETED
        elif review.status == ReviewStatus.FAILED:
            status = AgentStatus.FAILED
        else:
            status = AgentStatus.COMPLETED
        
        agents.append(AgentProgress(
            agent_name=agent_name,
            status=status,
            progress=100 if status == AgentStatus.COMPLETED else (50 if status == AgentStatus.RUNNING else 0),
            findings_count=findings_count,
        ))
    
    return agents


@router.get("/{review_id}/findings", response_model=List[AgentFindingResponse])
async def get_findings(
    review_id: UUID,
    agent_name: Optional[SchemaAgentName] = None,
    severity: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Get all findings for a review."""
    review = db.query(ReviewSession).filter(ReviewSession.id == review_id).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    query = db.query(AgentFinding).filter(AgentFinding.review_id == review_id)
    
    if agent_name:
        query = query.filter(AgentFinding.agent_name == AgentName(agent_name.value))
    
    if severity:
        query = query.filter(AgentFinding.severity == severity.upper())
    
    findings = query.order_by(AgentFinding.severity.desc()).all()
    
    return [
        AgentFindingResponse(
            id=f.id,
            review_id=f.review_id,
            agent_name=SchemaAgentName(f.agent_name.value),
            finding_id=f.finding_id,
            category=f.category,
            title=f.title,
            description=f.description,
            file_path=f.file_path,
            line_start=f.line_start,
            line_end=f.line_end,
            severity=f.severity,
            confidence=f.confidence,
            claim=f.claim,
            evidence=f.evidence,
            recommendation=f.recommendation,
            related_test=f.related_test,
            related_finding_ids=f.related_finding_ids,
            raw_output=f.raw_output,
            created_at=f.created_at,
        )
        for f in findings
    ]


@router.get("/{review_id}/conflicts", response_model=List[ConflictResponse])
async def get_conflicts(
    review_id: UUID,
    db: Session = Depends(get_db),
):
    """Get all conflicts for a review."""
    review = db.query(ReviewSession).filter(ReviewSession.id == review_id).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    conflicts = db.query(Conflict).filter(Conflict.review_id == review_id).all()
    
    return [
        ConflictResponse(
            id=c.id,
            review_id=c.review_id,
            conflict_id=c.conflict_id,
            conflicting_finding_ids=c.conflicting_finding_ids,
            conflict_type=c.conflict_type,
            status=c.status,
            detected_at=c.detected_at,
            resolved_at=c.resolved_at,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in conflicts
    ]


@router.get("/{review_id}/conflicts/{conflict_id}/resolution", response_model=ConflictResolutionResponse)
async def get_conflict_resolution(
    review_id: UUID,
    conflict_id: UUID,
    db: Session = Depends(get_db),
):
    """Get conflict resolution details."""
    conflict = db.query(Conflict).filter(
        Conflict.review_id == review_id,
        Conflict.id == conflict_id
    ).first()
    
    if not conflict:
        raise HTTPException(status_code=404, detail="Conflict not found")
    
    resolution = db.query(ConflictResolution).filter(
        ConflictResolution.conflict_id == conflict.id
    ).first()
    
    if not resolution:
        raise HTTPException(status_code=404, detail="Resolution not found")
    
    return ConflictResolutionResponse(
        id=resolution.id,
        conflict_id=resolution.conflict_id,
        supporting_evidence=resolution.supporting_evidence,
        opposing_evidence=resolution.opposing_evidence,
        verification_results=resolution.verification_results,
        adjudicator_reasoning=resolution.adjudicator_reasoning,
        decision=resolution.decision,
        final_severity=resolution.final_severity,
        confidence=resolution.confidence,
        resolution_status=resolution.resolution_status,
        resolved_by=resolution.resolved_by,
        created_at=resolution.created_at,
        updated_at=resolution.updated_at,
    )


@router.get("/{review_id}/result", response_model=FinalReviewResponse)
async def get_final_review(
    review_id: UUID,
    db: Session = Depends(get_db),
):
    """Get final synthesized review."""
    review = db.query(ReviewSession).filter(ReviewSession.id == review_id).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    final_review = db.query(FinalReview).filter(FinalReview.review_id == review_id).first()
    
    if not final_review:
        raise HTTPException(status_code=404, detail="Final review not found")
    
    return FinalReviewResponse(
        id=final_review.id,
        review_id=final_review.review_id,
        review_data=final_review.review_data,
        severity_summary=final_review.severity_summary,
        total_findings=final_review.total_findings,
        critical_count=final_review.critical_count,
        high_count=final_review.high_count,
        medium_count=final_review.medium_count,
        low_count=final_review.low_count,
        info_count=final_review.info_count,
        unresolved_conflicts=final_review.unresolved_conflicts,
        created_at=final_review.created_at,
        updated_at=final_review.updated_at,
    )


@router.post("/{review_id}/approve", response_model=ApprovalResponse)
async def approve_review(
    review_id: UUID,
    request: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Approve or reject a review for publishing."""
    user_id = current_user.id
    
    review = db.query(ReviewSession).filter(
        ReviewSession.id == review_id,
        ReviewSession.user_id == user_id,
    ).first()
    
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    
    if review.status != ReviewStatus.AWAITING_APPROVAL:
        raise HTTPException(status_code=400, detail="Review not awaiting approval")
    
    # Check if approval already exists
    approval = db.query(Approval).filter(Approval.review_id == review_id).first()

    # Convert the Pydantic model to a JSON-serializable dict for the JSONB column
    edited_data = (
        request.edited_review_data.model_dump(mode="json")
        if request.edited_review_data is not None
        else None
    )

    if not approval:
        approval = Approval(
            review_id=review_id,
            user_id=user_id,
            approval_status=ApprovalStatus(request.approval_status),
            edited_review_data=edited_data,
            rejection_reason=request.rejection_reason,
        )
        if request.approval_status in ["approved", "edited"]:
            approval.approved_at = datetime.utcnow()
        db.add(approval)
    else:
        approval.approval_status = ApprovalStatus(request.approval_status)
        approval.edited_review_data = edited_data
        approval.rejection_reason = request.rejection_reason
        if request.approval_status in ["approved", "edited"]:
            approval.approved_at = datetime.utcnow()
    
    # Update review status
    if request.approval_status == "approved":
        review.status = ReviewStatus.APPROVED
    elif request.approval_status == "rejected":
        review.status = ReviewStatus.REJECTED
    elif request.approval_status == "edited":
        review.status = ReviewStatus.APPROVED
        # Update final review with edited version
        final_review = db.query(FinalReview).filter(FinalReview.review_id == review_id).first()
        if final_review and edited_data:
            final_review.review_data = edited_data
    
    db.commit()
    db.refresh(approval)
    
    return ApprovalResponse(
        id=approval.id,
        review_id=approval.review_id,
        user_id=approval.user_id,
        approval_status=approval.approval_status,
        edited_review_data=approval.edited_review_data,
        rejection_reason=approval.rejection_reason,
        approved_at=approval.approved_at,
        created_at=approval.created_at,
        updated_at=approval.updated_at,
    )


@router.post("/{review_id}/publish", response_model=dict)
async def publish_review(
    review_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Publish approved review to GitHub."""
    user_id = current_user.id

    review = db.query(ReviewSession).filter(
        ReviewSession.id == review_id,
        ReviewSession.user_id == user_id,
    ).first()

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if not current_user.access_token:
        raise HTTPException(status_code=400, detail="GitHub access token missing for user")

    # Verify explicit human decision (approved, edited, or rejected with reason)
    approval = db.query(Approval).filter(
        Approval.review_id == review_id,
        Approval.user_id == user_id
    ).first()

    if not approval or approval.approval_status not in [
        ApprovalStatus.APPROVED,
        ApprovalStatus.EDITED,
        ApprovalStatus.REJECTED,
    ]:
        raise HTTPException(
            status_code=400,
            detail="Review must be explicitly approved, edited, or rejected before publishing to GitHub",
        )

    repository = db.query(Repository).filter(Repository.id == review.repository_id).first()
    if not repository:
        raise HTTPException(status_code=404, detail="Repository not found")

    # Verify commit hasn't changed since analysis
    unchanged = await verify_commit_unchanged(
        current_user.access_token,
        repository.repository_owner,
        repository.repository_name,
        review.pr_number,
        review.commit_sha,
    )
    if not unchanged:
        raise HTTPException(
            status_code=409,
            detail="PR head commit has changed since this review was generated. Please re-run the review."
        )

    # Get final review
    final_review = db.query(FinalReview).filter(FinalReview.review_id == review_id).first()
    if not final_review:
        raise HTTPException(status_code=404, detail="Final review not found")

    review_data = approval.edited_review_data or final_review.review_data
    active_findings = [
        item for item in review_data.get("findings", [])
        if not item.get("_excluded")
    ]

    # Build a rich Markdown summary for the GitHub PR review body
    overall_status = str(review_data.get("overall_status", "comment")).lower()
    pr_title = review_data.get("pr_title") or review.pr_title or f"PR #{review.pr_number}"
    is_rejected = approval.approval_status == ApprovalStatus.REJECTED
    body_lines = [
        f"## {'Changes Requested' if is_rejected else 'AI CodeReview Summary'} — {pr_title}",
        "",
        f"**Commit:** `{review.commit_sha[:12]}` | **Findings:** {len(active_findings)}",
        "",
    ]
    if is_rejected and approval.rejection_reason:
        body_lines.extend([
            "### Reviewer Feedback",
            approval.rejection_reason,
            "",
        ])
    custom_summary = review_data.get("summary") or review_data.get("overall_summary")
    if custom_summary:
        body_lines.extend([custom_summary, ""])

    if active_findings:
        body_lines.append("### Findings")
        for item in active_findings:
            sev = str(item.get("severity", "info")).upper()
            title = item.get("title", "Finding")
            fp = item.get("file_path", "")
            ls = item.get("line_start")
            loc = f"`{fp}:{ls}`" if fp and ls else (f"`{fp}`" if fp else "")
            desc = item.get("description", "")
            rec = item.get("recommendation", "")
            body_lines.append(f"- **[{sev}] {title}** {loc}")
            if desc:
                body_lines.append(f"  - {desc}")
            if rec:
                body_lines.append(f"  - *Recommendation:* {rec}")
    elif not is_rejected:
        body_lines.append("No blocking issues found.")

    body = "\n".join(body_lines)

    # Map human decision / overall_status to GitHub review event
    if is_rejected:
        github_event = "REQUEST_CHANGES"
    else:
        event_map = {
            "request_changes": "REQUEST_CHANGES",
            "approve": "APPROVE",
            "no_issues_found": "COMMENT",
            "comment": "COMMENT",
        }
        github_event = event_map.get(overall_status, "COMMENT")

    review.status = ReviewStatus.PUBLISHING
    db.commit()

    try:
        import httpx
        from unidiff import PatchSet

        async with GitHubClient(current_user.access_token) as client:
            # Determine valid right-side diff lines per file so GitHub doesn't reject with 422
            valid_diff_lines: dict[str, set[int]] = {}
            try:
                pr_files = await client.get_pull_request_files(
                    repository.repository_owner, repository.repository_name, review.pr_number
                )
                for fdata in pr_files:
                    patch_txt = fdata.get("patch")
                    if not patch_txt:
                        continue
                    fname = fdata["filename"]
                    valid_diff_lines[fname] = set()
                    try:
                        for pfile in PatchSet(patch_txt):
                            for hunk in pfile:
                                for line in hunk:
                                    if line.target_line_no is not None:
                                        valid_diff_lines[fname].add(line.target_line_no)
                    except Exception:
                        pass
            except Exception as diff_err:
                logger.warning(f"Could not fetch PR diff lines for inline filtering: {diff_err}")

            inline_comments = []
            for item in active_findings:
                file_path = item.get("file_path")
                line = item.get("line_start") or item.get("line")
                if not (file_path and isinstance(line, int) and line > 0):
                    continue
                if valid_diff_lines and line not in valid_diff_lines.get(file_path, set()):
                    continue
                severity = str(item.get("severity", "info")).upper()
                title = item.get("title", "Finding")
                desc = item.get("description", "")
                rec = item.get("recommendation", "")
                comment_body = f"**[{severity}] {title}**\n\n{desc}"
                if rec:
                    comment_body += f"\n\n**Recommendation:** {rec}"
                inline_comments.append({
                    "path": file_path,
                    "line": line,
                    "body": comment_body,
                })

            try:
                gh_response = await client.create_review(
                    owner=repository.repository_owner,
                    repo=repository.repository_name,
                    pr_number=review.pr_number,
                    commit_sha=review.commit_sha,
                    event=github_event,
                    body=body,
                    comments=inline_comments,
                )
            except httpx.HTTPStatusError as gh_err:
                if gh_err.response.status_code == 422:
                    # Retry without inline comments (line positions can be invalid for GitHub).
                    # Preserve the intended event (REQUEST_CHANGES / APPROVE / COMMENT) so a
                    # rejected review still posts as "Changes requested" on GitHub.
                    logger.warning(
                        f"GitHub 422 on review publish (event={github_event}, comments={len(inline_comments)}), "
                        f"retrying without inline comments: {gh_err.response.text}"
                    )
                    try:
                        gh_response = await client.create_review(
                            owner=repository.repository_owner,
                            repo=repository.repository_name,
                            pr_number=review.pr_number,
                            commit_sha=review.commit_sha,
                            event=github_event,
                            body=body,
                            comments=[],
                        )
                    except httpx.HTTPStatusError as retry_err:
                        # Some events are disallowed in certain cases (e.g. requesting changes
                        # on your own PR). Fall back to COMMENT so the feedback is still posted.
                        if retry_err.response.status_code == 422 and github_event != "COMMENT":
                            logger.warning(
                                f"GitHub rejected event={github_event} ({retry_err.response.text}); "
                                "falling back to COMMENT"
                            )
                            gh_response = await client.create_review(
                                owner=repository.repository_owner,
                                repo=repository.repository_name,
                                pr_number=review.pr_number,
                                commit_sha=review.commit_sha,
                                event="COMMENT",
                                body=body,
                                comments=[],
                            )
                        else:
                            raise
                else:
                    raise
    except Exception as exc:
        review.status = ReviewStatus.REJECTED if is_rejected else ReviewStatus.APPROVED
        db.commit()
        logger.error(f"Failed to publish review {review_id} to GitHub: {exc}")
        raise HTTPException(status_code=502, detail=f"GitHub review publish failed: {exc}") from exc

    github_review_id = gh_response.get("id")
    github_review_url = gh_response.get("html_url") or (
        f"https://github.com/{repository.repository_owner}/{repository.repository_name}/pull/{review.pr_number}#pullrequestreview-{github_review_id}"
    )

    review.status = ReviewStatus.PUBLISHED
    db.commit()

    action = "Changes requested on GitHub" if is_rejected else "Review published to GitHub"
    return {
        "message": action,
        "github_review_id": github_review_id,
        "github_review_url": github_review_url,
        "event": github_event,
    }


@router.post("/{review_id}/reject", response_model=ApprovalResponse)
async def reject_review(
    review_id: UUID,
    request: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Reject a review."""
    request.approval_status = "rejected"
    return await approve_review(review_id, request, db, current_user)