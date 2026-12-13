"""Authentication routes for GitHub OAuth and Supabase Auth."""
import logging
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Optional
from uuid import uuid5, NAMESPACE_URL
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.security import (
    create_access_token,
    get_current_user,
    get_optional_db,
    register_in_memory_user,
)
from backend.app.database.connection import get_db
from backend.app.database.models import User, UserRole
from backend.app.github.oauth import github_oauth
from backend.app.schemas import GitHubAuthRequest, GitHubAuthResponse, UserResponse, ErrorResponse

logger = logging.getLogger(__name__)
settings = get_settings()

router = APIRouter(prefix="/auth", tags=["authentication"])


class SupabaseAuthRequest(BaseModel):
    supabase_access_token: str
    github_access_token: Optional[str] = None


@router.get("/config")
async def get_auth_config():
    """Return public authentication configuration for the frontend."""
    return {
        "supabase_url": settings.SUPABASE_URL if settings.SUPABASE_URL.startswith("http") else "",
        "supabase_key": settings.SUPABASE_KEY,
        "supabase_auth_enabled": bool(settings.SUPABASE_URL.startswith("http") and settings.SUPABASE_KEY),
        "github_oauth_enabled": bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET),
    }


@router.post("/supabase", response_model=GitHubAuthResponse)
async def supabase_github_login(
    payload: SupabaseAuthRequest,
    db: Optional[Session] = Depends(get_optional_db),
):
    """Verify Supabase OAuth session, persist user + GitHub token, and issue backend JWT."""
    if not settings.SUPABASE_URL.startswith("http") or not settings.SUPABASE_KEY:
        raise HTTPException(status_code=500, detail="Supabase Auth is not configured on backend")

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/user",
            headers={
                "apikey": settings.SUPABASE_KEY,
                "Authorization": f"Bearer {payload.supabase_access_token}",
            },
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid Supabase session token")

    sb_user = resp.json()
    meta = sb_user.get("user_metadata") or {}
    github_id = str(meta.get("provider_id") or meta.get("sub") or sb_user.get("id"))
    username = meta.get("user_name") or meta.get("preferred_username") or meta.get("name") or sb_user.get("email") or "github_user"
    email = sb_user.get("email") or meta.get("email")
    avatar_url = meta.get("avatar_url")

    if db is not None:
        user = db.query(User).filter(User.github_user_id == github_id).first()
        if user:
            user.username = username
            user.email = email
            user.avatar_url = avatar_url
            if payload.github_access_token:
                user.access_token = payload.github_access_token
            user.updated_at = datetime.utcnow()
        else:
            user = User(
                github_user_id=github_id,
                username=username,
                email=email,
                avatar_url=avatar_url,
                access_token=payload.github_access_token,
                role=UserRole.USER,
                is_active=True,
            )
            db.add(user)
        db.commit()
        db.refresh(user)
    else:
        now = datetime.now(timezone.utc)
        user = SimpleNamespace(
            id=uuid5(NAMESPACE_URL, f"github:{github_id}"),
            github_user_id=github_id,
            username=username,
            email=email,
            avatar_url=avatar_url,
            access_token=payload.github_access_token,
            role=UserRole.USER,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        register_in_memory_user(user)

    jwt_token = create_access_token({
        "sub": str(user.id),
        "github_user_id": user.github_user_id,
        "username": user.username,
    })

    user_response = UserResponse(
        id=user.id,
        github_user_id=user.github_user_id,
        username=user.username,
        email=user.email,
        avatar_url=user.avatar_url,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )

    return GitHubAuthResponse(
        access_token=jwt_token,
        token_type="bearer",
        scope="repo read:user user:email",
        user=user_response,
    )


@router.get("/github/login")
async def github_login():
    """Initiate GitHub OAuth flow."""
    auth_url = github_oauth.get_authorization_url()
    return RedirectResponse(url=auth_url)


@router.get("/github/callback")
async def github_callback(
    code: str,
    state: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Handle GitHub OAuth callback."""
    try:
        # Exchange code for token
        token_data = await github_oauth.exchange_code_for_token(code)
        
        # Get user info
        github_user = await github_oauth.get_user_info(token_data["access_token"])
        
        # Get primary email
        emails = await github_oauth.get_user_emails(token_data["access_token"])
        primary_email = next((e["email"] for e in emails if e["primary"]), None)
        
        # Create or update user
        user = github_oauth.create_or_update_user(
            db, github_user, token_data, primary_email
        )
        
        # Sync repositories
        await github_oauth.sync_user_repositories(db, user, token_data["access_token"])
        
        # Issue application JWT (GitHub OAuth token remains stored securely on User)
        jwt_token = create_access_token({
            "sub": str(user.id),
            "github_user_id": user.github_user_id,
            "username": user.username,
        })
        
        # Redirect to frontend with JWT
        frontend_url = settings.FRONTEND_URL
        redirect_url = f"{frontend_url}/auth/callback?token={jwt_token}&user_id={user.id}"
        
        return RedirectResponse(url=redirect_url)
        
    except Exception as e:
        logger.error(f"GitHub OAuth callback failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/github/token", response_model=GitHubAuthResponse)
async def github_token_exchange(
    request: GitHubAuthRequest,
    db: Session = Depends(get_db)
):
    """Exchange GitHub OAuth code for token (for frontend)."""
    try:
        token_data = await github_oauth.exchange_code_for_token(request.code)
        github_user = await github_oauth.get_user_info(token_data["access_token"])
        
        emails = await github_oauth.get_user_emails(token_data["access_token"])
        primary_email = next((e["email"] for e in emails if e["primary"]), None)
        
        user = github_oauth.create_or_update_user(db, github_user, token_data, primary_email)
        await github_oauth.sync_user_repositories(db, user, token_data["access_token"])
        
        user_response = UserResponse(
            id=user.id,
            github_user_id=user.github_user_id,
            username=user.username,
            email=user.email,
            avatar_url=user.avatar_url,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )
        
        jwt_token = create_access_token({
            "sub": str(user.id),
            "github_user_id": user.github_user_id,
            "username": user.username,
        })
        
        return GitHubAuthResponse(
            access_token=jwt_token,
            token_type="bearer",
            scope=token_data.get("scope", "repo read:user user:email"),
            user=user_response
        )
        
    except Exception as e:
        logger.error(f"Token exchange failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
):
    """Get current authenticated user."""
    return UserResponse(
        id=current_user.id,
        github_user_id=current_user.github_user_id,
        username=current_user.username,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        role=current_user.role,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
        updated_at=current_user.updated_at,
    )


@router.post("/logout")
async def logout():
    """Logout user."""
    # Client-side token removal
    return {"message": "Logged out successfully"}