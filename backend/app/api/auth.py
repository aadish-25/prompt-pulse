from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.db import get_db
from app import models
from app.auth import (
    ADMIN_USERNAME,
    ADMIN_PASSWORD,
    DEMO_USERNAME,
    FREE_TIER_PROMPT_LIMIT,
    create_access_token,
    get_current_user_optional,
    UserContext,
)
from app.logger import logger

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


@router.post("/login", response_model=AuthResponse)
def login(creds: LoginRequest):
    # Verify admin credentials
    if creds.username == ADMIN_USERNAME and creds.password == ADMIN_PASSWORD:
        token = create_access_token({"sub": ADMIN_USERNAME, "role": "admin"})
        logger.info(f"Admin user successfully authenticated: {ADMIN_USERNAME}")
        return AuthResponse(
            access_token=token,
            user={"username": ADMIN_USERNAME, "role": "admin", "is_admin": True, "is_demo": False},
        )

    # Demo credentials check
    if creds.username == "demo" and creds.password == "demo":
        token = create_access_token({"sub": "demo", "role": "demo"})
        logger.info("Demo user authenticated via credentials")
        return AuthResponse(
            access_token=token,
            user={"username": "demo", "role": "demo", "is_admin": False, "is_demo": True},
        )

    logger.warning(f"Failed login attempt for username: {creds.username}")
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect username or password",
    )


@router.post("/demo-login", response_model=AuthResponse)
def demo_login():
    """Provides instant guest/demo session for visitors and portfolio reviewers."""
    token = create_access_token({"sub": DEMO_USERNAME, "role": "demo"})
    logger.info("Guest session generated for portfolio reviewer/demo user")
    return AuthResponse(
        access_token=token,
        user={"username": DEMO_USERNAME, "role": "demo", "is_admin": False, "is_demo": True},
    )


@router.get("/me")
def get_profile(user: UserContext = Depends(get_current_user_optional)):
    return {
        "username": user.username,
        "role": user.role,
        "is_admin": user.is_admin,
        "is_demo": user.is_demo,
        "free_prompt_limit": FREE_TIER_PROMPT_LIMIT,
    }


@router.get("/quota/{project_id}")
def get_project_quota(project_id: int, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user_optional)):
    total_runs = (
        db.query(models.PromptExecution)
        .join(models.Prompt)
        .filter(models.Prompt.project_id == project_id)
        .count()
    )
    return {
        "project_id": project_id,
        "used_prompts": total_runs,
        "limit": FREE_TIER_PROMPT_LIMIT,
        "remaining": max(0, FREE_TIER_PROMPT_LIMIT - total_runs) if not user.is_admin else 999999,
        "is_unlimited": user.is_admin,
    }
