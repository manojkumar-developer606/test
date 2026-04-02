"""
Git Service Models - Standalone version for testing
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from datetime import datetime
from pydantic import BaseModel, Field
from uuid import UUID, uuid4


# Enums
class GitProvider(str, Enum):
    GITHUB = "github"
    GITLAB = "gitlab"
    BITBUCKET = "bitbucket"


class FileMode(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class PRState(str, Enum):
    OPEN = "open"
    CLOSED = "closed"
    MERGED = "merged"


class PipelineStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


# Pydantic Models
class GitCredentials(BaseModel):
    """Credentials for Git provider authentication."""
    token: str
    base_url: Optional[str] = None
    username: Optional[str] = None


class GitFile(BaseModel):
    """Represents a file in a Git repository."""
    path: str
    name: str
    type: str  # "file" or "dir"
    size: Optional[int] = None
    sha: Optional[str] = None
    content: Optional[str] = None
    encoding: Optional[str] = None
    url: Optional[str] = None


class GitBranch(BaseModel):
    """Represents a Git branch."""
    name: str
    sha: str
    protected: bool = False
    default: bool = False
    url: Optional[str] = None


class GitCommit(BaseModel):
    """Represents a Git commit."""
    sha: str
    message: str
    author_name: str
    author_email: str
    authored_date: datetime
    committer_name: Optional[str] = None
    committer_email: Optional[str] = None
    committed_date: Optional[datetime] = None
    url: Optional[str] = None
    parents: List[str] = Field(default_factory=list)


class GitPullRequest(BaseModel):
    """Represents a pull request / merge request."""
    id: int
    number: int
    title: str
    body: Optional[str] = None
    state: PRState
    source_branch: str
    target_branch: str
    author: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    merged_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    url: Optional[str] = None
    mergeable: Optional[bool] = None
    draft: bool = False
    labels: List[str] = Field(default_factory=list)
    reviewers: List[str] = Field(default_factory=list)


class GitPipeline(BaseModel):
    """Represents a CI/CD pipeline run."""
    id: str
    name: Optional[str] = None
    status: PipelineStatus
    ref: str
    sha: str
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    duration: Optional[int] = None
    url: Optional[str] = None
    jobs: List[Dict[str, Any]] = Field(default_factory=list)


class GitPipelineConfig(BaseModel):
    """Represents a pipeline/workflow configuration."""
    id: str
    name: str
    path: str
    state: Optional[str] = None


class GitWebhookEvent(BaseModel):
    """Normalized webhook event."""
    event_type: str
    action: Optional[str] = None
    repository: str
    sender: str
    ref: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)


class FileCommitRequest(BaseModel):
    """Request to commit a file."""
    path: str
    content: str
    mode: str = "100644"  # file mode


class GitRepository(BaseModel):
    """Represents a Git repository."""
    id: str
    name: str
    full_name: str
    description: Optional[str] = None
    default_branch: str = "main"
    private: bool = False
    url: Optional[str] = None
    clone_url: Optional[str] = None
    ssh_url: Optional[str] = None


# SQLAlchemy Models for storing credentials
from sqlalchemy import Column, String, Boolean, DateTime, Text, Enum as SQLEnum
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class StoredCredential(Base):
    """SQLite model for storing Git credentials."""
    __tablename__ = "credentials"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = Column(String(255), nullable=False)
    provider = Column(String(50), nullable=False)
    token = Column(Text, nullable=False)
    base_url = Column(String(500), nullable=True)
    username = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class TestResult(Base):
    """SQLite model for storing test results."""
    __tablename__ = "test_results"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    credential_id = Column(String(36), nullable=False)
    method_name = Column(String(100), nullable=False)
    success = Column(Boolean, nullable=False)
    response_data = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    execution_time_ms = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=func.now())


class OAuthConfig(Base):
    """SQLite model for storing OAuth app configurations."""
    __tablename__ = "oauth_configs"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name = Column(String(255), nullable=False)
    provider = Column(String(50), nullable=False)
    client_id = Column(String(500), nullable=False)
    client_secret = Column(Text, nullable=False)
    redirect_uri = Column(String(500), nullable=True)
    scopes = Column(Text, nullable=True)  # Comma-separated scopes
    auth_url = Column(String(500), nullable=True)  # Custom auth URL for enterprise
    token_url = Column(String(500), nullable=True)  # Custom token URL for enterprise
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())


class OAuthToken(Base):
    """SQLite model for storing OAuth tokens obtained from flow."""
    __tablename__ = "oauth_tokens"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    oauth_config_id = Column(String(36), nullable=False)
    access_token = Column(Text, nullable=False)
    refresh_token = Column(Text, nullable=True)
    token_type = Column(String(50), nullable=True)
    expires_in = Column(String(50), nullable=True)
    scope = Column(Text, nullable=True)
    raw_response = Column(Text, nullable=True)  # Full token response JSON
    created_at = Column(DateTime, default=func.now())
