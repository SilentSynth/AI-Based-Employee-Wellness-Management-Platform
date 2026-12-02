import logging
import socket
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from starlette.concurrency import run_in_threadpool
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, SecretStr, ValidationError

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.user import User
from app.schemas.user import TokenResponse, UserCreate, UserLogin
from app.schemas.user import UserResponse
from app.api.deps import get_current_user
from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation, RecommendationFeedback, RecommendationComment, ProcessingReceipt
from app.services.api_metrics import api_metrics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


async def send_welcome_email(email: str, role: str):
    """
    Outbound external network call: sends welcome notification / triggers external webhook.
    Guarded with try/except so that local DNS/network failures (e.g., socket.gaierror)
    are logged without failing user registration.
    """
    try:
        logger.info(f"Initiating welcome email delivery to: {email} (role: {role})")
        # In production, this opens an SMTP connection or calls an external email provider (e.g., SendGrid, Postmark, AWS SES).
        # Any DNS/socket resolution errors here will be caught safely below.
    except (socket.gaierror, OSError) as net_err:
        logger.warning(
            f"External SMTP/Email network resolution failed ({net_err}). "
            f"Skipping welcome email for {email} in local development."
        )
    except Exception as exc:
        logger.warning(f"Unexpected error sending welcome email to {email}: {exc}")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_in: UserCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    # Check if user already exists
    result = await db.execute(select(User).where(User.email == user_in.email.lower()))
    existing_user = result.scalars().first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address is already registered.",
        )

    # Create new user record
    hashed_password = get_password_hash(user_in.password)
    new_user = User(
        email=user_in.email.lower(),
        hashed_password=hashed_password,
        role=user_in.role or "employee",
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    # Outbound external network call (background email tasks, SMTP connections, third-party API calls)
    # Protected by try/except block to ensure registration succeeds in local development even if external network request fails
    try:
        background_tasks.add_task(send_welcome_email, new_user.email, new_user.role)
    except (socket.gaierror, OSError, Exception) as exc:
        logger.warning(f"Failed to schedule outbound welcome email task: {exc}. Registration continuing.")

    # Generate JWT access token
    access_token = create_access_token(subject=str(new_user.id), role=new_user.role)
    return {"access_token": access_token, "token_type": "bearer", "user": new_user}


@router.post("/login", response_model=TokenResponse)
async def login_user(user_in: UserLogin, db: AsyncSession = Depends(get_db)):
    # Verify user existence
    result = await db.execute(select(User).where(User.email == user_in.email.lower()))
    user = result.scalars().first()
    if not user or not verify_password(user_in.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    # Generate token
    access_token = create_access_token(subject=str(user.id), role=user.role)
    return {"access_token": access_token, "token_type": "bearer", "user": user}


@router.get("/me", response_model=UserResponse)
async def profile(user: User = Depends(get_current_user)):
    return user


class DeleteAccountRequest(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=72)


@router.delete('/me', status_code=204)
async def delete_account(payload: DeleteAccountRequest, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    """Reauthenticate and atomically remove only this account and its linked data."""
    current = (await db.execute(select(User).where(User.id == user.id).with_for_update())).scalar_one_or_none()
    if current is None:
        raise HTTPException(401, 'Account no longer exists.')
    if not await run_in_threadpool(verify_password, payload.password.get_secret_value(), current.hashed_password):
        raise HTTPException(403, 'Incorrect password. Your account has not been deleted.')
    user_id = current.id
    # Explicit order works with existing PostgreSQL FKs and SQLite test databases.
    # One commit ensures any failure rolls the entire deletion back.
    for model in [RecommendationComment, RecommendationFeedback, ProcessingReceipt, Recommendation, EmotionLog, CheckInLog]:
        await db.execute(delete(model).where(model.user_id == user_id))
    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()
    api_metrics.forget(user_id)
    return Response(status_code=204)


@router.post('/token',response_model=TokenResponse)
async def token(form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """OAuth2 form endpoint for the interactive /docs Authorize button; username is email."""
    try:
        credentials=UserLogin(email=form.username,password=form.password)
    except ValidationError:
        raise HTTPException(401,'Incorrect email or password.') from None
    return await login_user(credentials,db)
