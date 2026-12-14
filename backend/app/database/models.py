"""Database models for CodeReview application using SQLAlchemy."""
import uuid
from datetime import datetime
from enum import Enum as PyEnum
from sqlalchemy import (
    Column, String, DateTime, ForeignKey, Enum, Text, Integer, 
    Index, JSON, Boolean
)
from sqlalchemy.dialects.postgresql import UUID, ENUM as PGEnum
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


def _pg_enum(enum_cls, name: str) -> PGEnum:
    """Map a Python enum to an existing PostgreSQL enum using its *values*.

    SQLAlchemy's default Enum behavior persists member *names* (e.g. ``USER``)
    while the database enums/constraints use the lowercase member *values*
    (e.g. ``user``).  Passing ``values_callable`` keeps both sides aligned.
    """
    return PGEnum(
        enum_cls,
        name=name,
        values_callable=lambda enum: [member.value for member in enum],
        create_type=False,
    )


def _string_enum(enum_cls, length: int) -> Enum:
    """Map a Python enum to a VARCHAR column guarded by a DB CHECK constraint."""
    return Enum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda enum: [member.value for member in enum],
    )


class UserRole(str, PyEnum):
    """User roles in the system."""
    USER = "user"
    ADMIN = "admin"


class ReviewStatus(str, PyEnum):
    """Review session status."""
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


class AgentName(str, PyEnum):
    """Specialist agent names."""
    BUG_DETECTION = "bug_detection"
    SECURITY = "security"
    PERFORMANCE = "performance"
    TEST_COVERAGE = "test_coverage"
    CODE_ANALYSIS = "code_analysis"
    SYNTHESIZER = "synthesizer"
    CONFLICT_RESOLUTION = "conflict_resolution"


class FindingSeverity(str, PyEnum):
    """Finding severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingCategory(str, PyEnum):
    """Finding categories."""
    BUG = "bug"
    SECURITY = "security"
    PERFORMANCE = "performance"
    TEST_COVERAGE = "test_coverage"
    CODE_STYLE = "code_style"
    DOCUMENTATION = "documentation"
    ARCHITECTURE = "architecture"


class ConflictStatus(str, PyEnum):
    """Conflict resolution status."""
    DETECTED = "detected"
    RESOLVING = "resolving"
    RESOLVED = "resolved"
    PARTIALLY_RESOLVED = "partially_resolved"
    UNRESOLVED = "unresolved"


class ConflictType(str, PyEnum):
    """Types of conflicts between findings."""
    CONTRADICTORY_CLAIMS = "contradictory_claims"
    OVERLAPPING_FINDINGS = "overlapping_findings"
    DIFFERENT_SEVERITY = "different_severity"
    MISSING_EVIDENCE = "missing_evidence"


class ApprovalStatus(str, PyEnum):
    """Human approval status."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EDITED = "edited"


class User(Base):
    """User model for GitHub OAuth authentication."""
    __tablename__ = "cw_users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    github_user_id = Column(String(100), unique=True, nullable=False, index=True)
    username = Column(String(255), nullable=False)
    email = Column(String(255), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    access_token = Column(Text, nullable=True)  # Encrypted GitHub access token
    refresh_token = Column(Text, nullable=True)  # Encrypted GitHub refresh token
    token_expires_at = Column(DateTime, nullable=True)
    role = Column(_string_enum(UserRole, 20), default=UserRole.USER, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    repositories = relationship("Repository", back_populates="owner", cascade="all, delete-orphan")
    review_sessions = relationship("ReviewSession", back_populates="user", cascade="all, delete-orphan")
    approvals = relationship("Approval", back_populates="user", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_cw_users_github_user_id", "github_user_id"),
        Index("ix_cw_users_email", "email"),
    )


class Repository(Base):
    """GitHub repository model."""
    __tablename__ = "cw_repositories"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("cw_users.id", ondelete="CASCADE"), nullable=False, index=True)
    github_repository_id = Column(String(100), unique=True, nullable=False, index=True)
    repository_name = Column(String(255), nullable=False)
    repository_owner = Column(String(255), nullable=False)
    full_name = Column(String(500), nullable=False, index=True)  # owner/repo
    private = Column(Boolean, default=False, nullable=False)
    default_branch = Column(String(100), default="main", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    owner = relationship("User", back_populates="repositories")
    review_sessions = relationship("ReviewSession", back_populates="repository", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_cw_repositories_user_id", "user_id"),
        Index("ix_cw_repositories_full_name", "full_name"),
    )


class ReviewSession(Base):
    """Pull request review session model."""
    __tablename__ = "cw_review_sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("cw_users.id", ondelete="CASCADE"), nullable=False, index=True)
    repository_id = Column(UUID(as_uuid=True), ForeignKey("cw_repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    pr_number = Column(Integer, nullable=False)
    pr_url = Column(String(500), nullable=False)
    commit_sha = Column(String(100), nullable=False, index=True)
    pr_title = Column(String(500), nullable=True)
    pr_description = Column(Text, nullable=True)
    source_branch = Column(String(255), nullable=True)
    target_branch = Column(String(255), nullable=True)
    status = Column(_pg_enum(ReviewStatus, "review_status"), default=ReviewStatus.PENDING, nullable=False, index=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="review_sessions")
    repository = relationship("Repository", back_populates="review_sessions")
    agent_findings = relationship("AgentFinding", back_populates="review_session", cascade="all, delete-orphan")
    conflicts = relationship("Conflict", back_populates="review_session", cascade="all, delete-orphan")
    final_review = relationship("FinalReview", back_populates="review_session", uselist=False, cascade="all, delete-orphan")
    approval = relationship("Approval", back_populates="review_session", uselist=False, cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_cw_review_sessions_user_id", "user_id"),
        Index("ix_cw_review_sessions_repository_id", "repository_id"),
        Index("ix_cw_review_sessions_status", "status"),
        Index("ix_cw_review_sessions_commit_sha", "commit_sha"),
        Index("ix_cw_review_sessions_pr", "repository_id", "pr_number", unique=True),
    )


class AgentFinding(Base):
    """Agent finding model."""
    __tablename__ = "cw_agent_findings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id = Column(UUID(as_uuid=True), ForeignKey("cw_review_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(_pg_enum(AgentName, "agent_name"), nullable=False, index=True)
    finding_id = Column(String(100), nullable=False)  # Unique ID from agent
    category = Column(_pg_enum(FindingCategory, "finding_category"), nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=False)
    file_path = Column(String(500), nullable=False)
    line_start = Column(Integer, nullable=True)
    line_end = Column(Integer, nullable=True)
    severity = Column(_pg_enum(FindingSeverity, "finding_severity"), nullable=False, index=True)
    confidence = Column(Integer, nullable=False)  # 0-100
    claim = Column(Text, nullable=False)
    evidence = Column(JSON, nullable=True)  # Structured evidence
    recommendation = Column(Text, nullable=True)
    related_test = Column(String(500), nullable=True)
    related_finding_ids = Column(JSON, nullable=True)  # List of finding IDs
    raw_output = Column(JSON, nullable=True)  # Full agent output
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    review_session = relationship("ReviewSession", back_populates="agent_findings")
    
    __table_args__ = (
        Index("ix_cw_agent_findings_review_id", "review_id"),
        Index("ix_cw_agent_findings_agent_name", "agent_name"),
        Index("ix_cw_agent_findings_severity", "severity"),
        Index("ix_cw_agent_findings_file_path", "file_path"),
    )


class Conflict(Base):
    """Conflict between agent findings."""
    __tablename__ = "cw_conflicts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id = Column(UUID(as_uuid=True), ForeignKey("cw_review_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    conflict_id = Column(String(100), nullable=False, unique=True)
    conflicting_finding_ids = Column(JSON, nullable=False)  # List of finding IDs
    conflict_type = Column(_pg_enum(ConflictType, "conflict_type"), nullable=False)
    status = Column(_pg_enum(ConflictStatus, "conflict_status"), default=ConflictStatus.DETECTED, nullable=False, index=True)
    detected_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    review_session = relationship("ReviewSession", back_populates="conflicts")
    resolution = relationship("ConflictResolution", back_populates="conflict", uselist=False, cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("ix_cw_conflicts_review_id", "review_id"),
        Index("ix_cw_conflicts_status", "status"),
    )


class ConflictResolution(Base):
    """Conflict resolution details."""
    __tablename__ = "cw_conflict_resolutions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conflict_id = Column(UUID(as_uuid=True), ForeignKey("cw_conflicts.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    supporting_evidence = Column(JSON, nullable=True)
    opposing_evidence = Column(JSON, nullable=True)
    verification_results = Column(JSON, nullable=True)  # Results from Semgrep, Bandit, Pytest
    adjudicator_reasoning = Column(Text, nullable=True)
    decision = Column(Text, nullable=False)
    final_severity = Column(_pg_enum(FindingSeverity, "finding_severity"), nullable=True)
    confidence = Column(Integer, nullable=False)  # 0-100
    resolution_status = Column(_pg_enum(ConflictStatus, "conflict_status"), nullable=False)
    resolved_by = Column(String(100), nullable=True)  # "adjudicator" or "human"
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    conflict = relationship("Conflict", back_populates="resolution")
    
    __table_args__ = (
        Index("ix_cw_conflict_resolutions_conflict_id", "conflict_id"),
    )


class FinalReview(Base):
    """Final synthesized review."""
    __tablename__ = "cw_final_reviews"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id = Column(UUID(as_uuid=True), ForeignKey("cw_review_sessions.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    review_data = Column(JSON, nullable=False)  # Complete review structure
    severity_summary = Column(JSON, nullable=False)  # Count by severity
    total_findings = Column(Integer, default=0, nullable=False)
    critical_count = Column(Integer, default=0, nullable=False)
    high_count = Column(Integer, default=0, nullable=False)
    medium_count = Column(Integer, default=0, nullable=False)
    low_count = Column(Integer, default=0, nullable=False)
    info_count = Column(Integer, default=0, nullable=False)
    unresolved_conflicts = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    review_session = relationship("ReviewSession", back_populates="final_review")
    
    __table_args__ = (
        Index("ix_cw_final_reviews_review_id", "review_id"),
    )


class Approval(Base):
    """Human approval for review publication."""
    __tablename__ = "cw_approvals"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id = Column(UUID(as_uuid=True), ForeignKey("cw_review_sessions.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("cw_users.id", ondelete="CASCADE"), nullable=False, index=True)
    approval_status = Column(_pg_enum(ApprovalStatus, "approval_status"), default=ApprovalStatus.PENDING, nullable=False)
    edited_review_data = Column(JSON, nullable=True)  # User-edited version
    rejection_reason = Column(Text, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    review_session = relationship("ReviewSession", back_populates="approval")
    user = relationship("User", back_populates="approvals")
    
    __table_args__ = (
        Index("ix_cw_approvals_review_id", "review_id"),
        Index("ix_cw_approvals_user_id", "user_id"),
    )