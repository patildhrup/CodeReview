"""Agent package initialization."""
from backend.app.agents.code_analysis import code_analysis_agent, CodeAnalysisAgent
from backend.app.agents.bug_detection import bug_detection_agent, BugDetectionAgent
from backend.app.agents.security import security_agent, SecurityAgent
from backend.app.agents.performance import performance_agent, PerformanceAgent
from backend.app.agents.test_coverage import test_coverage_agent, TestCoverageAgent
from backend.app.agents.conflict_resolution import conflict_resolution_agent, ConflictResolutionAgent
from backend.app.agents.synthesizer import review_synthesizer_agent, ReviewSynthesizerAgent

__all__ = [
    "code_analysis_agent",
    "CodeAnalysisAgent",
    "bug_detection_agent",
    "BugDetectionAgent",
    "security_agent",
    "SecurityAgent",
    "performance_agent",
    "PerformanceAgent",
    "test_coverage_agent",
    "TestCoverageAgent",
    "conflict_resolution_agent",
    "ConflictResolutionAgent",
    "review_synthesizer_agent",
    "ReviewSynthesizerAgent",
]