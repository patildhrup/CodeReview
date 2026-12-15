"""LangGraph workflow nodes for the review pipeline."""
import logging
from typing import Dict, Any, List
from uuid import UUID
from datetime import datetime


from backend.app.graph.state import ReviewState
from backend.app.github.client import fetch_pr_context, verify_commit_unchanged
from backend.app.agents import (
    code_analysis_agent,
    bug_detection_agent,
    security_agent,
    performance_agent,
    test_coverage_agent,
    conflict_resolution_agent,
    review_synthesizer_agent,
)
from backend.app.database.connection import get_db_context
from backend.app.database.models import (
    ReviewSession, AgentFinding, Conflict, ConflictResolution, 
    FinalReview, ReviewStatus, AgentName, FindingSeverity, FindingCategory,
    ConflictStatus, ConflictType
)

logger = logging.getLogger(__name__)


async def fetch_pr_node(state: ReviewState) -> ReviewState:
    """Fetch PR data from GitHub."""
    logger.info(f"Fetching PR for review {state['review_id']}")
    
    try:
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.FETCHING_PR
                review.started_at = datetime.utcnow()
                db.commit()
        
        pr_context = await fetch_pr_context(state["access_token"], state["pr_url"])
        
        # Verify commit hasn't changed
        if not await verify_commit_unchanged(
            state["access_token"],
            pr_context["owner"],
            pr_context["repo"],
            pr_context["pr_number"],
            pr_context["head_sha"]
        ):
            raise ValueError("PR commit has changed since submission")
        
        state["pr_context"] = pr_context
        state["current_step"] = "analyze_code"
        state["status"] = ReviewStatus.ANALYZING_CODE
        
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.ANALYZING_CODE
                review.pr_title = pr_context["pr_title"]
                review.pr_description = pr_context["pr_description"]
                review.source_branch = pr_context["source_branch"]
                review.target_branch = pr_context["target_branch"]
                review.commit_sha = pr_context["head_sha"]
                db.commit()
        
        logger.info(f"PR fetched successfully: {pr_context['pr_title']}")
        return state
        
    except Exception as e:
        err_msg = str(e)
        if "401" in err_msg and "Unauthorized" in err_msg:
            err_msg = "GitHub 401 Unauthorized: your GitHub token is missing or expired. Please log out and sign in again with GitHub."
        logger.error(f"PR fetch failed: {err_msg}")
        state["error_message"] = err_msg
        state["status"] = ReviewStatus.FAILED
        
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.FAILED
                review.error_message = err_msg
                db.commit()
        
        return state


async def analyze_code_node(state: ReviewState) -> ReviewState:
    """Run code analysis agent."""
    logger.info(f"Analyzing code for review {state['review_id']}")
    
    try:
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.ANALYZING_CODE
                db.commit()
        
        pr_context = state["pr_context"]
        code_analysis = await code_analysis_agent.analyze(pr_context)
        
        state["code_analysis"] = code_analysis
        state["current_step"] = "run_agents"
        state["status"] = ReviewStatus.RUNNING_AGENTS
        
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.RUNNING_AGENTS
                db.commit()
        
        logger.info(f"Code analysis complete")
        return state
        
    except Exception as e:
        logger.error(f"Code analysis failed: {e}")
        state["error_message"] = str(e)
        state["status"] = ReviewStatus.FAILED
        
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.FAILED
                review.error_message = str(e)
                db.commit()
        
        return state


async def bug_agent_node(state: ReviewState) -> Dict[str, Any]:
    """Run bug detection agent."""
    logger.info(f"Running bug detection for review {state['review_id']}")
    
    try:
        pr_context = state["pr_context"]
        code_analysis = state["code_analysis"]
        
        result = await bug_detection_agent.analyze(pr_context, code_analysis.model_dump() if code_analysis else {})
        
        # Save to database
        _save_findings(state["review_id"], "bug_detection", result.findings)
        
        logger.info(f"Bug detection complete: {len(result.findings)} findings")
        return {"bug_findings": result.findings}
        
    except Exception as e:
        logger.error(f"Bug detection failed: {e}")
        return {"bug_findings": []}


async def security_agent_node(state: ReviewState) -> Dict[str, Any]:
    """Run security agent."""
    logger.info(f"Running security analysis for review {state['review_id']}")
    
    try:
        pr_context = state["pr_context"]
        code_analysis = state["code_analysis"]
        
        result = await security_agent.analyze(pr_context, code_analysis.model_dump() if code_analysis else {})
        
        _save_findings(state["review_id"], "security", result.findings)
        
        logger.info(f"Security analysis complete: {len(result.findings)} findings")
        return {"security_findings": result.findings}
        
    except Exception as e:
        logger.error(f"Security analysis failed: {e}")
        return {"security_findings": []}


async def performance_agent_node(state: ReviewState) -> Dict[str, Any]:
    """Run performance agent."""
    logger.info(f"Running performance analysis for review {state['review_id']}")
    
    try:
        pr_context = state["pr_context"]
        code_analysis = state["code_analysis"]
        
        result = await performance_agent.analyze(pr_context, code_analysis.model_dump() if code_analysis else {})
        
        _save_findings(state["review_id"], "performance", result.findings)
        
        logger.info(f"Performance analysis complete: {len(result.findings)} findings")
        return {"performance_findings": result.findings}
        
    except Exception as e:
        logger.error(f"Performance analysis failed: {e}")
        return {"performance_findings": []}


async def test_coverage_agent_node(state: ReviewState) -> Dict[str, Any]:
    """Run test coverage agent."""
    logger.info(f"Running test coverage analysis for review {state['review_id']}")
    
    try:
        pr_context = state["pr_context"]
        code_analysis = state["code_analysis"]
        
        result = await test_coverage_agent.analyze(pr_context, code_analysis.model_dump() if code_analysis else {})
        
        _save_findings(state["review_id"], "test_coverage", result.findings)
        
        logger.info(f"Test coverage analysis complete: {len(result.findings)} findings")
        return {"test_coverage_findings": result.findings}
        
    except Exception as e:
        logger.error(f"Test coverage analysis failed: {e}")
        return {"test_coverage_findings": []}


async def aggregate_findings_node(state: ReviewState) -> Dict[str, Any]:
    """Aggregate findings from all agents."""
    logger.info(f"Aggregating findings for review {state['review_id']}")
    
    all_findings = (
        list(state.get("bug_findings", []))
        + list(state.get("security_findings", []))
        + list(state.get("performance_findings", []))
        + list(state.get("test_coverage_findings", []))
    )
    
    with get_db_context() as db:
        review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
        if review:
            review.status = ReviewStatus.DETECTING_CONFLICTS
            db.commit()
    
    logger.info(f"Total findings: {len(all_findings)}")
    return {
        "all_findings": all_findings,
        "current_step": "detect_conflicts",
        "status": ReviewStatus.DETECTING_CONFLICTS,
    }


async def detect_conflicts_node(state: ReviewState) -> ReviewState:
    """Detect conflicts between agent findings."""
    logger.info(f"Detecting conflicts for review {state['review_id']}")
    
    try:
        conflicts = conflict_resolution_agent.detect_conflicts(state["all_findings"])
        state["conflicts"] = conflicts
        
        # Save conflicts to database
        _save_conflicts(state["review_id"], conflicts)
        
        if conflicts:
            state["current_step"] = "resolve_conflicts"
            state["status"] = ReviewStatus.RESOLVING_CONFLICTS
            
            with get_db_context() as db:
                review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
                if review:
                    review.status = ReviewStatus.RESOLVING_CONFLICTS
                    db.commit()
        else:
            state["current_step"] = "synthesize_review"
            state["status"] = ReviewStatus.SYNTHESIZING
            
            with get_db_context() as db:
                review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
                if review:
                    review.status = ReviewStatus.SYNTHESIZING
                    db.commit()
        
        logger.info(f"Detected {len(conflicts)} conflicts")
        return state
        
    except Exception as e:
        logger.error(f"Conflict detection failed: {e}", exc_info=True)
        state["error_message"] = str(e)
        state["status"] = ReviewStatus.FAILED
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.FAILED
                review.error_message = str(e)
                db.commit()
        return state


async def resolve_conflicts_node(state: ReviewState) -> ReviewState:
    """Resolve detected conflicts."""
    logger.info(f"Resolving conflicts for review {state['review_id']}")
    
    try:
        resolutions = await conflict_resolution_agent.resolve_all_conflicts(
            state["conflicts"],
            state["all_findings"],
            state["pr_context"],
            state["code_analysis"].model_dump() if state["code_analysis"] else {}
        )
        
        state["conflict_resolutions"] = resolutions
        _save_conflict_resolutions(state["review_id"], resolutions)
        
        state["current_step"] = "synthesize_review"
        state["status"] = ReviewStatus.SYNTHESIZING
        
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.SYNTHESIZING
                db.commit()
        
        logger.info(f"Resolved {len(resolutions)} conflicts")
        return state
        
    except Exception as e:
        logger.error(f"Conflict resolution failed: {e}", exc_info=True)
        state["error_message"] = str(e)
        state["status"] = ReviewStatus.FAILED
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.FAILED
                review.error_message = str(e)
                db.commit()
        return state


async def synthesize_review_node(state: ReviewState) -> ReviewState:
    """Synthesize final review."""
    logger.info(f"Synthesizing review for review {state['review_id']}")
    
    try:
        final_review = review_synthesizer_agent.synthesize(
            review_id=str(state["review_id"]),
            pr_context=state["pr_context"],
            all_findings=state["all_findings"],
            conflict_resolutions=state["conflict_resolutions"],
            code_analysis=state["code_analysis"].model_dump() if state["code_analysis"] else {}
        )
        
        state["final_review"] = final_review
        _save_final_review(state["review_id"], final_review)
        
        state["current_step"] = "human_approval"
        state["status"] = ReviewStatus.AWAITING_APPROVAL
        state["completed_at"] = datetime.utcnow()
        state["approval_status"] = "pending"
        
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.AWAITING_APPROVAL
                review.completed_at = datetime.utcnow()
                db.commit()
        
        logger.info(f"Review synthesized: {final_review.total_findings} findings, {final_review.unresolved_conflicts_count} unresolved conflicts")
        return state
        
    except Exception as e:
        logger.error(f"Review synthesis failed: {e}", exc_info=True)
        state["error_message"] = str(e)
        state["status"] = ReviewStatus.FAILED
        with get_db_context() as db:
            review = db.query(ReviewSession).filter(ReviewSession.id == state["review_id"]).first()
            if review:
                review.status = ReviewStatus.FAILED
                review.error_message = str(e)
                db.commit()
        return state


def _save_findings(review_id: UUID, agent_name: str, findings: List[Any]):
    """Save agent findings to database."""
    with get_db_context() as db:
        for finding in findings:
            db_finding = AgentFinding(
                review_id=review_id,
                agent_name=AgentName(agent_name),
                finding_id=finding.finding_id,
                category=FindingCategory(finding.category.value),
                title=finding.title,
                description=finding.description,
                file_path=finding.file_path,
                line_start=finding.line_start,
                line_end=finding.line_end,
                severity=FindingSeverity(finding.severity.value),
                confidence=finding.confidence,
                claim=finding.claim,
                evidence=[e.model_dump() for e in finding.evidence] if finding.evidence else [],
                recommendation=finding.recommendation,
                related_test=finding.related_test,
                related_finding_ids=finding.related_finding_ids,
                raw_output=finding.model_dump() if hasattr(finding, 'model_dump') else None,
            )
            db.add(db_finding)
        db.commit()


def _save_conflicts(review_id: UUID, conflicts: List[Any]):
    """Save conflicts to database."""
    with get_db_context() as db:
        for conflict in conflicts:
            db_conflict = Conflict(
                review_id=review_id,
                conflict_id=conflict.conflict_id,
                conflicting_finding_ids=conflict.conflicting_finding_ids,
                conflict_type=ConflictType(conflict.conflict_type.value),
                status=ConflictStatus.DETECTED,
            )
            db.add(db_conflict)
        db.commit()


def _save_conflict_resolutions(review_id: UUID, resolutions: List[Any]):
    """Save conflict resolutions to database."""
    with get_db_context() as db:
        for resolution in resolutions:
            # Find the conflict
            conflict = db.query(Conflict).filter(
                Conflict.review_id == review_id,
                Conflict.conflict_id == resolution.conflict_id
            ).first()
            
            if conflict:
                raw_status = str(getattr(resolution.resolution_status, "value", resolution.resolution_status)).lower().replace(" ", "_")
                try:
                    norm_status = ConflictStatus(raw_status)
                except ValueError:
                    norm_status = ConflictStatus.UNRESOLVED

                conflict.status = norm_status
                conflict.resolved_at = datetime.utcnow()

                existing_res = db.query(ConflictResolution).filter(
                    ConflictResolution.conflict_id == conflict.id
                ).first()
                if existing_res:
                    existing_res.supporting_evidence = [e.model_dump() for e in resolution.supporting_evidence] if resolution.supporting_evidence else []
                    existing_res.opposing_evidence = [e.model_dump() for e in resolution.opposing_evidence] if resolution.opposing_evidence else []
                    existing_res.verification_results = [v.model_dump() for v in resolution.verification_results] if resolution.verification_results else []
                    existing_res.adjudicator_reasoning = resolution.adjudicator_reasoning
                    existing_res.decision = resolution.decision
                    existing_res.final_severity = FindingSeverity(resolution.final_severity.value) if resolution.final_severity else None
                    existing_res.confidence = resolution.confidence
                    existing_res.resolution_status = norm_status
                    existing_res.resolved_by = resolution.resolved_by
                else:
                    db_resolution = ConflictResolution(
                        conflict_id=conflict.id,
                        supporting_evidence=[e.model_dump() for e in resolution.supporting_evidence] if resolution.supporting_evidence else [],
                        opposing_evidence=[e.model_dump() for e in resolution.opposing_evidence] if resolution.opposing_evidence else [],
                        verification_results=[v.model_dump() for v in resolution.verification_results] if resolution.verification_results else [],
                        adjudicator_reasoning=resolution.adjudicator_reasoning,
                        decision=resolution.decision,
                        final_severity=FindingSeverity(resolution.final_severity.value) if resolution.final_severity else None,
                        confidence=resolution.confidence,
                        resolution_status=norm_status,
                        resolved_by=resolution.resolved_by,
                    )
                    db.add(db_resolution)
        db.commit()


def _save_final_review(review_id: UUID, final_review: Any):
    """Save or update final review in database."""
    review_data = final_review.model_dump() if hasattr(final_review, 'model_dump') else final_review.__dict__
    with get_db_context() as db:
        existing = db.query(FinalReview).filter(FinalReview.review_id == review_id).first()
        if existing:
            existing.review_data = review_data
            existing.severity_summary = final_review.severity_summary
            existing.total_findings = final_review.total_findings
            existing.critical_count = final_review.severity_summary.get("critical", 0)
            existing.high_count = final_review.severity_summary.get("high", 0)
            existing.medium_count = final_review.severity_summary.get("medium", 0)
            existing.low_count = final_review.severity_summary.get("low", 0)
            existing.info_count = final_review.severity_summary.get("info", 0)
            existing.unresolved_conflicts = final_review.unresolved_conflicts_count
        else:
            db_review = FinalReview(
                review_id=review_id,
                review_data=review_data,
                severity_summary=final_review.severity_summary,
                total_findings=final_review.total_findings,
                critical_count=final_review.severity_summary.get("critical", 0),
                high_count=final_review.severity_summary.get("high", 0),
                medium_count=final_review.severity_summary.get("medium", 0),
                low_count=final_review.severity_summary.get("low", 0),
                info_count=final_review.severity_summary.get("info", 0),
                unresolved_conflicts=final_review.unresolved_conflicts_count,
            )
            db.add(db_review)
        db.commit()