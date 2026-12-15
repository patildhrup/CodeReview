"""LLM service for interacting with NVIDIA NIM API."""
import logging
from typing import Type, TypeVar
from pydantic import BaseModel

try:  # Preferred provider integration required by the project brief.
    from langchain_nvidia_ai_endpoints import ChatNVIDIA
except Exception:  # pragma: no cover - optional fallback for older environments
    ChatNVIDIA = None

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

T = TypeVar("T", bound=BaseModel)


def _build_chat_model():
    """Create the NVIDIA chat model.

    ``ChatNVIDIA`` is the supported LangChain integration for NVIDIA NIM. The
    OpenAI-compatible client is kept as a fallback so the review pipeline can
    still boot if the optional package is unavailable.
    """
    if ChatNVIDIA is not None:
        return ChatNVIDIA(
            api_key=settings.NVIDIA_API_KEY,
            base_url=settings.NVIDIA_BASE_URL,
            model=settings.NVIDIA_MODEL,
            temperature=settings.NVIDIA_TEMPERATURE,
            max_completion_tokens=settings.NVIDIA_MAX_TOKENS,
            timeout=settings.NVIDIA_TIMEOUT,
        )
    logger.warning(
        "langchain-nvidia-ai-endpoints not installed; falling back to the "
        "OpenAI-compatible client"
    )
    return ChatOpenAI(
        api_key=settings.NVIDIA_API_KEY or "not-configured",
        base_url=settings.NVIDIA_BASE_URL,
        model=settings.NVIDIA_MODEL,
        temperature=settings.NVIDIA_TEMPERATURE,
        max_tokens=settings.NVIDIA_MAX_TOKENS,
        timeout=settings.NVIDIA_TIMEOUT,
        max_retries=2,
    )


class LLMService:
    """Service for structured LLM interactions."""

    def __init__(self):
        self.llm = _build_chat_model()
    
    def create_structured_chain(
        self,
        system_prompt: str,
        output_schema: Type[T],
        human_prompt_template: str
    ):
        """Create a chain that outputs structured Pydantic objects."""
        parser = PydanticOutputParser(pydantic_object=output_schema)
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", f"{system_prompt}\n\n{{format_instructions}}"),
            ("human", human_prompt_template),
        ]).partial(format_instructions=parser.get_format_instructions())
        
        chain = prompt | self.llm | parser
        return chain
    
    async def invoke_structured(
        self,
        system_prompt: str,
        output_schema: Type[T],
        human_prompt: str,
        **kwargs
    ) -> T:
        """Invoke LLM and parse output as structured Pydantic object."""
        parser = PydanticOutputParser(pydantic_object=output_schema)
        format_instructions = parser.get_format_instructions()
        
        # Add format instructions to system prompt
        full_system_prompt = f"{system_prompt}\n\n{format_instructions}"
        
        messages = [
            SystemMessage(content=full_system_prompt),
            HumanMessage(content=human_prompt.format(**kwargs)),
        ]
        
        try:
            response = await self.llm.ainvoke(messages)
            parsed = parser.parse(response.content)
            return parsed
        except Exception as e:
            logger.error(f"LLM structured output failed: {e}")
            logger.error(f"Response content: {response.content if 'response' in locals() else 'No response'}")
            raise
    
    async def invoke_raw(
        self,
        system_prompt: str,
        human_prompt: str,
        **kwargs
    ) -> str:
        """Invoke LLM and return raw string response."""
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt.format(**kwargs)),
        ]
        
        response = await self.llm.ainvoke(messages)
        return response.content
    
    async def invoke_with_fallback(
        self,
        system_prompt: str,
        output_schema: Type[T],
        human_prompt: str,
        fallback_value: T,
        **kwargs
    ) -> T:
        """Invoke with fallback on failure."""
        try:
            return await self.invoke_structured(system_prompt, output_schema, human_prompt, **kwargs)
        except Exception as e:
            logger.warning(f"LLM invocation failed, using fallback: {e}")
            return fallback_value


# Singleton instance
llm_service = LLMService()


# Prompt templates for each agent
CODE_ANALYSIS_SYSTEM_PROMPT = """You are a Code Analysis Agent for a PR review system. Your job is to understand the PR structure and prepare context for specialist agents.

Analyze the provided PR data including:
- Changed files and their patches
- Complete source files at the PR head commit
- Existing test files

Your output must be structured according to the CodeAnalysisOutput schema.

Focus on:
1. Identifying all changed functions, classes, and methods
2. Mapping imports and dependencies
3. Finding surrounding context for changed code
4. Identifying related test files
5. Building a comprehensive shared context

Do NOT perform deep analysis - that's for specialist agents. Your role is structural understanding and context preparation."""


BUG_DETECTION_SYSTEM_PROMPT = """You are a Bug Detection Agent for a PR review system. Analyze the provided code changes for potential bugs.

Your expertise includes:
- Logical errors and incorrect conditional statements
- Null/empty value handling issues
- Edge case handling
- Exception handling correctness
- Possible runtime errors
- Off-by-one errors
- Incorrect loop conditions
- Type mismatches
- Resource leaks

For each finding, you MUST:
1. Provide a unique finding_id
2. Identify the exact file_path and line numbers
3. State a clear claim about the buggy behavior
4. Provide specific code evidence (snippets from the actual code)
5. Rate severity (critical/high/medium/low/info)
6. Rate confidence (0-100)
7. Provide a concrete recommendation

Only report findings with identifiable code locations. If evidence is unavailable, explicitly note this.

Output must conform to the AgentOutput schema with findings as AgentFinding objects."""


SECURITY_SYSTEM_PROMPT = """You are a Security Agent for a PR review system. Analyze the provided code changes for security vulnerabilities.

Your expertise includes:
- SQL injection vulnerabilities
- Command injection vulnerabilities
- Authentication/authorization flaws
- Exposed secrets (API keys, passwords, tokens)
- Unsafe input handling (XSS, path traversal, etc.)
- Insecure dependencies and configurations
- Cryptographic weaknesses
- Information disclosure
- Insecure deserialization
- SSRF vulnerabilities

For each finding, you MUST:
1. Provide a unique finding_id
2. Identify the exact file_path and line numbers
3. State a clear claim about the security issue
4. Provide specific code evidence showing the vulnerability
5. Rate severity (critical/high/medium/low/info) - security issues tend to be higher
6. Rate confidence (0-100)
7. Provide a concrete remediation recommendation
8. Reference related test files if they exist

CRITICAL: Never assume code is safe just because it executes. Look for vulnerability patterns regardless of apparent functionality.

Output must conform to the AgentOutput schema with findings as AgentFinding objects."""


PERFORMANCE_SYSTEM_PROMPT = """You are a Performance Agent for a PR review system. Analyze the provided code changes for performance issues.

Your expertise includes:
- Inefficient loops and algorithmic complexity
- N+1 database query problems
- Unnecessary API calls or network requests
- Blocking operations in async contexts
- Memory-intensive operations
- Inefficient data structures
- Missing caching opportunities
- Database index issues
- Excessive object allocation
- Synchronous I/O in hot paths

For each finding, you MUST:
1. Provide a unique finding_id
2. Identify the exact file_path and line numbers
3. State a clear claim about the performance issue
4. Provide specific code evidence
5. Rate severity (critical/high/medium/low/info)
6. Rate confidence (0-100)
7. Provide a concrete optimization recommendation
8. Estimate impact if possible

Focus on changes introduced in the PR, not pre-existing issues unless they're exacerbated.

Output must conform to the AgentOutput schema with findings as AgentFinding objects."""


TEST_COVERAGE_SYSTEM_PROMPT = """You are a Test Coverage Agent for a PR review system. Analyze the provided code changes for test coverage gaps.

Your expertise includes:
- Identifying newly added functionality without tests
- Finding related existing tests
- Checking if new functionality has corresponding tests
- Identifying missing edge-case tests
- Recommending additional test scenarios
- Detecting test quality issues (flaky, brittle, insufficient assertions)

For each finding, you MUST:
1. Provide a unique finding_id
2. Identify the exact file_path and line numbers of untested code
3. State a clear claim about the coverage gap
4. Provide specific code evidence showing what's untested
5. Rate severity (critical/high/medium/low/info)
6. Rate confidence (0-100)
7. Provide concrete test recommendations
8. Reference related test files if they exist

Consider both unit tests and integration tests. Look for edge cases like empty inputs, boundary values, error conditions.

Output must conform to the AgentOutput schema with findings as AgentFinding objects."""


CONFLICT_RESOLUTION_SYSTEM_PROMPT = """You are a Conflict Resolution Adjudicator for a PR review system. 
Your job is to investigate disagreements between specialist agents using actual source-code evidence.

You will be given:
1. Conflicting findings from different agents
2. The exact source code and surrounding context
3. Related functions and tests
4. Results from deterministic tools (Semgrep, Bandit, Pytest)

Your process:
1. Verify both findings refer to the same code behavior
2. Check if submitted evidence supports each claim
3. Evaluate deterministic tool results
4. Make an evidence-based decision

Output must conform to ConflictResolutionOutput schema.

Resolution statuses:
- "resolved": Evidence clearly supports one finding
- "partially_resolved": Some claims supported, uncertainty remains
- "unresolved": Evidence insufficient or contradictory

NEVER automatically classify unresolved security findings as safe.
Preserve unresolved conflicts for human review."""


SYNTHESIZER_SYSTEM_PROMPT = """You are a Review Synthesizer Agent for a PR review system.
Your job is to create a final, prioritized review from all agent findings and conflict resolutions.

Your responsibilities:
1. Collect findings from all specialist agents
2. Collect conflict-resolution results
3. Remove duplicate findings (same issue, different agents)
4. Include supported findings
5. Clearly mark unresolved findings
6. Prioritize by severity (critical > high > medium > low > info)
7. Generate concrete code-fix recommendations
8. Produce a structured final review

Constraints:
- Do NOT invent evidence
- Do NOT override verified conflict decisions
- Do NOT silently remove unresolved security concerns
- Output must be grounded in original agent findings and verified evidence

Output must conform to FinalReviewOutput schema."""


HUMAN_PROMPT_TEMPLATES = {
    "code_analysis": """Analyze this PR and prepare context for specialist agents.

PR Title: {pr_title}
PR Description: {pr_description}
Source Branch: {source_branch}
Target Branch: {target_branch}
Head Commit: {head_sha}

Changed Files:
{changed_files_summary}

Patches:
{patches_summary}

Source Files (at head commit):
{source_files_summary}

Test Files:
{test_files_summary}

Provide structured analysis per CodeAnalysisOutput schema.""",

    "bug_detection": """Analyze this PR for bugs and logical errors.

PR Context:
{pr_context}

Code Analysis Context:
{code_analysis}

Changed Files Content:
{changed_files_content}

Focus on the CHANGED code only. Provide findings per AgentOutput schema.""",

    "security": """Analyze this PR for security vulnerabilities.

PR Context:
{pr_context}

Code Analysis Context:
{code_analysis}

Changed Files Content:
{changed_files_content}

Static Analysis Results (Semgrep, Bandit, Ruff):
{static_analysis_results}

Focus on the CHANGED code only. Cite concrete evidence and provide findings per AgentOutput schema.""",

    "performance": """Analyze this PR for performance issues.

PR Context:
{pr_context}

Code Analysis Context:
{code_analysis}

Changed Files Content:
{changed_files_content}

Focus on the CHANGED code only. Provide findings per AgentOutput schema.""",

    "test_coverage": """Analyze this PR for test coverage gaps.

PR Context:
{pr_context}

Code Analysis Context:
{code_analysis}

Changed Files Content:
{changed_files_content}

Test Files:
{test_files_content}

Test Execution Results (pytest):
{test_execution_results}

Focus on NEW/MODIFIED functionality. Cite concrete evidence and provide findings per AgentOutput schema.""",

    "conflict_resolution": """Resolve this conflict between agent findings.

Conflict Details:
{conflict_details}

Conflicting Findings:
{conflicting_findings}

Source Code Context:
{source_code_context}

Related Functions:
{related_functions}

Related Tests:
{related_tests}

Verification Results (Semgrep, Bandit, Pytest):
{verification_results}

Provide resolution per ConflictResolutionOutput schema.""",

    "synthesizer": """Synthesize final review from all agent findings and conflict resolutions.

All Agent Findings:
{all_findings}

Conflict Resolutions:
{conflict_resolutions}

Code Analysis Context:
{code_analysis}

Provide final review per FinalReviewOutput schema.""",
}