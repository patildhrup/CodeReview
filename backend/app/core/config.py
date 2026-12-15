"""Core configuration settings for the CodeReview application."""
from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Application
    APP_NAME: str = "CodeReview - AI Pull Request Reviewer"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Supabase / PostgreSQL
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    SUPABASE_SERVICE_KEY: Optional[str] = None
    DATABASE_URL: str = ""
    
    # GitHub OAuth
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_PAT_TOKEN: str = ""  # optional, used by local scripts and end-to-end checks
    GITHUB_REDIRECT_URI: str = "http://localhost:5173/auth/callback"
    GITHUB_API_URL: str = "https://api.github.com"
    
    # NVIDIA NIM LLM
    NVIDIA_API_KEY: str = ""
    NVIDIA_MODEL: str = "nvidia/nemotron-3-ultra-550b-a55b"
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NVIDIA_TEMPERATURE: float = 0.1
    NVIDIA_MAX_TOKENS: int = 4000
    NVIDIA_TIMEOUT: int = 180
    
    # JWT
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    
    # Rate limiting
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW: int = 60  # seconds
    
    # File processing limits
    MAX_FILE_SIZE: int = 100 * 1024  # 100KB
    MAX_DIFF_SIZE: int = 500 * 1024  # 500KB
    MAX_CONTEXT_LINES: int = 200
    
    # LangGraph
    LANGGRAPH_CHECKPOINT_DIR: str = "./checkpoints"
    
    # Frontend URL (for CORS)
    FRONTEND_URL: str = "http://localhost:5173"
    
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()