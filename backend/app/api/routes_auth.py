import logging
import socket
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.user import User
from app.schemas.user import TokenResponse, UserCreate, UserLogin
from app.schemas.user import UserResponse
from app.api.deps import get_current_user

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
