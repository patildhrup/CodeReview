"""LangGraph workflow definition for the review pipeline."""
import logging
from typing import Dict, Any, Literal

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from backend.app.graph.state import ReviewState, create_initial_state
from backend.app.graph.nodes import (
    fetch_pr_node,
    analyze_code_node,
    bug_agent_node,
    security_agent_node,
    performance_agent_node,
    test_coverage_agent_node,
    aggregate_findings_node,
    detect_conflicts_node,
    resolve_conflicts_node,
    synthesize_review_node,
)
from backend.app.database.models import ReviewStatus

logger = logging.getLogger(__name__)


def should_resolve_conflicts(state: ReviewState) -> Literal["resolve_conflicts", "synthesize_review"]:
    """Conditional routing: resolve conflicts if any detected, else synthesize."""
    if state.get("conflicts") and len(state["conflicts"]) > 0:
        return "resolve_conflicts"
    return "synthesize_review"


def should_continue_after_error(state: ReviewState) -> Literal["continue", "end"]:
    """Check if workflow should continue after an error."""
    if state.get("error_message") or state.get("status") == ReviewStatus.FAILED:
        return "end"
    return "continue"


def route_after_analyze(state: ReviewState) -> list[str]:
    """Fan out to all 4 specialist agents in parallel, or stop on error."""
    if state.get("error_message") or state.get("status") == ReviewStatus.FAILED:
        return [END]
    return ["bug_agent", "security_agent", "performance_agent", "test_coverage_agent"]


def create_review_workflow() -> StateGraph:
    """Create the complete review workflow graph."""
    
    # Create graph with state schema
    workflow = StateGraph(ReviewState)
    
    # Add nodes
    workflow.add_node("fetch_pr", fetch_pr_node)
    workflow.add_node("analyze_code", analyze_code_node)
    workflow.add_node("bug_agent", bug_agent_node)
    workflow.add_node("security_agent", security_agent_node)
    workflow.add_node("performance_agent", performance_agent_node)
    workflow.add_node("test_coverage_agent", test_coverage_agent_node)
    workflow.add_node("aggregate_findings", aggregate_findings_node)
    workflow.add_node("detect_conflicts", detect_conflicts_node)
    workflow.add_node("resolve_conflicts", resolve_conflicts_node)
    workflow.add_node("synthesize_review", synthesize_review_node)
    
    # Define edges
    workflow.set_entry_point("fetch_pr")

    workflow.add_conditional_edges(
        "fetch_pr",
        should_continue_after_error,
        {
            "continue": "analyze_code",
            "end": END,
        },
    )
    workflow.add_conditional_edges(
        "analyze_code",
        route_after_analyze,
        ["bug_agent", "security_agent", "performance_agent", "test_coverage_agent", END],
    )
    
    # Fan-in: all specialist agents -> aggregate_findings
    workflow.add_edge("bug_agent", "aggregate_findings")
    workflow.add_edge("security_agent", "aggregate_findings")
    workflow.add_edge("performance_agent", "aggregate_findings")
    workflow.add_edge("test_coverage_agent", "aggregate_findings")
    
    workflow.add_edge("aggregate_findings", "detect_conflicts")
    
    # Conditional: resolve conflicts or skip to synthesis
    workflow.add_conditional_edges(
        "detect_conflicts",
        should_resolve_conflicts,
        {
            "resolve_conflicts": "resolve_conflicts",
            "synthesize_review": "synthesize_review"
        }
    )
    
    workflow.add_edge("resolve_conflicts", "synthesize_review")
    workflow.add_edge("synthesize_review", END)
    
    # Compile with checkpointer for human-in-the-loop
    checkpointer = MemorySaver()
    app = workflow.compile(checkpointer=checkpointer)
    
    return app


# Create the workflow app
review_workflow = create_review_workflow()


async def run_review_workflow(
    review_id: str,
    user_id: str,
    pr_url: str,
    access_token: str
) -> Dict[str, Any]:
    """Run the complete review workflow."""
    from uuid import UUID
    
    initial_state = create_initial_state(
        review_id=UUID(review_id),
        user_id=UUID(user_id),
        pr_url=pr_url,
        access_token=access_token
    )
    
    config = {"configurable": {"thread_id": review_id}}
    
    try:
        # Run workflow
        final_state = await review_workflow.ainvoke(initial_state, config=config)
        return final_state
    except Exception as e:
        logger.error(f"Workflow execution failed: {e}")
        return {
            "error": str(e),
            "status": ReviewStatus.FAILED.value
        }


async def resume_workflow_after_approval(
    review_id: str,
    approval_status: str,
    edited_review: Dict[str, Any] = None
) -> Dict[str, Any]:
    """Resume workflow after human approval."""
    config = {"configurable": {"thread_id": review_id}}
    
    # Get current state
    state = await review_workflow.aget_state(config)
    
    if not state:
        raise ValueError(f"No workflow state found for review {review_id}")
    
    # Update state with approval
    state.values["approval_status"] = approval_status
    state.values["edited_review"] = edited_review
    
    if approval_status == "approved":
        state.values["status"] = ReviewStatus.APPROVED
    elif approval_status == "rejected":
        state.values["status"] = ReviewStatus.REJECTED
    elif approval_status == "edited":
        state.values["status"] = ReviewStatus.APPROVED
        state.values["final_review"] = edited_review
    
    # Resume from synthesize_review (or wherever we left off)
    # For now, we just update and return - actual publishing is separate
    await review_workflow.aupdate_state(config, state.values)
    
    return state.values