"""GitHub OAuth authentication service."""
import logging
import secrets
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.database.models import User, Repository
from backend.app.database.connection import get_db_context
from backend.app.schemas import GitHubUserInfo

logger = logging.getLogger(__name__)
settings = get_settings()


class GitHubOAuthService:
    """Handle GitHub OAuth flow and token management."""
    
    def __init__(self):
        self.client_id = settings.GITHUB_CLIENT_ID
        self.client_secret = settings.GITHUB_CLIENT_SECRET
        self.redirect_uri = settings.GITHUB_REDIRECT_URI
        self.oauth_url = "https://github.com/login/oauth/authorize"
        self.token_url = "https://github.com/login/oauth/access_token"
        self.api_url = settings.GITHUB_API_URL
    
    def get_authorization_url(self, state: Optional[str] = None) -> str:
        """Generate GitHub OAuth authorization URL."""
        if not state:
            state = secrets.token_urlsafe(32)
        
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "repo read:user user:email",
            "state": state,
            "allow_signup": "true",
        }
        
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{self.oauth_url}?{query}"
    
    async def exchange_code_for_token(self, code: str) -> Dict[str, Any]:
        """Exchange authorization code for access token."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.token_url,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
                headers={"Accept": "application/json"},
                timeout=10.0,
            )
            response.raise_for_status()
            return response.json()
    
    async def get_user_info(self, access_token: str) -> GitHubUserInfo:
        """Fetch user info from GitHub API."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/user",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                timeout=10.0,
            )
            response.raise_for_status()
            return GitHubUserInfo(**response.json())
    
    async def get_user_emails(self, access_token: str) -> list:
        """Fetch user emails from GitHub API."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.api_url}/user/emails",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                timeout=10.0,
            )
            response.raise_for_status()
            return response.json()
    
    def create_or_update_user(
        self,
        db: Session,
        github_user: GitHubUserInfo,
        token_data: Dict[str, Any],
        primary_email: Optional[str] = None
    ) -> User:
        """Create or update user from GitHub OAuth data."""
        # Check if user exists
        user = db.query(User).filter(User.github_user_id == str(github_user.id)).first()
        
        # Calculate token expiry
        expires_in = token_data.get("expires_in", 28800)  # Default 8 hours
        token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        if user:
            # Update existing user
            user.username = github_user.login
            user.email = primary_email or github_user.email
            user.avatar_url = github_user.avatar_url
            user.access_token = token_data["access_token"]  # Should be encrypted in production
            user.refresh_token = token_data.get("refresh_token")
            user.token_expires_at = token_expires_at
            user.updated_at = datetime.utcnow()
        else:
            # Create new user
            user = User(
                github_user_id=str(github_user.id),
                username=github_user.login,
                email=primary_email or github_user.email,
                avatar_url=github_user.avatar_url,
                access_token=token_data["access_token"],
                refresh_token=token_data.get("refresh_token"),
                token_expires_at=token_expires_at,
                role="user",
                is_active=True,
            )
            db.add(user)
        
        db.commit()
        db.refresh(user)
        return user
    
    def get_user_repositories(self, db: Session, user_id: str) -> list:
        """Get user's repositories from database."""
        return db.query(Repository).filter(Repository.user_id == user_id).all()
    
    async def sync_user_repositories(
        self, 
        db: Session, 
        user: User, 
        access_token: str
    ) -> list:
        """Sync user's repositories from GitHub."""
        async with httpx.AsyncClient() as client:
            repos = []
            page = 1
            per_page = 100
            
            while True:
                response = await client.get(
                    f"{self.api_url}/user/repos",
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                    params={"per_page": per_page, "page": page, "sort": "updated"},
                    timeout=10.0,
                )
                response.raise_for_status()
                data = response.json()
                
                if not data:
                    break
                
                for repo_data in data:
                    repo = db.query(Repository).filter(
                        Repository.github_repository_id == str(repo_data["id"])
                    ).first()
                    
                    if repo:
                        repo.repository_name = repo_data["name"]
                        repo.repository_owner = repo_data["owner"]["login"]
                        repo.full_name = repo_data["full_name"]
                        repo.private = repo_data["private"]
                        repo.default_branch = repo_data["default_branch"]
                        repo.updated_at = datetime.utcnow()
                    else:
                        repo = Repository(
                            user_id=user.id,
                            github_repository_id=str(repo_data["id"]),
                            repository_name=repo_data["name"],
                            repository_owner=repo_data["owner"]["login"],
                            full_name=repo_data["full_name"],
                            private=repo_data["private"],
                            default_branch=repo_data["default_branch"],
                        )
                        db.add(repo)
                    
                    repos.append(repo)
                
                if len(data) < per_page:
                    break
                page += 1
            
            db.commit()
            return repos


# Singleton instance
github_oauth = GitHubOAuthService()