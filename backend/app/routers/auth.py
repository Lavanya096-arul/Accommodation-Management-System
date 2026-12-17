from email.message import EmailMessage
import smtplib

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Resident, User
from app.schemas import (
    AdminPasswordResetRequest,
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    SignUpRequest,
    UserOut,
    UserRoleUpdate,
)
from app.security import (
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Users"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        resident_id=user.resident_profile.id if user.resident_profile else None,
        created_at=user.created_at,
    )


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignUpRequest, db: Session = Depends(get_db)):
    """Register an unlinked resident account. Staff must provision access to employee records."""
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    # Public signup cannot prove ownership of a staff record. Do not let a
    # caller claim a resident profile using a known email or employee ID.
    if db.query(Resident).filter(Resident.email == normalized_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email belongs to an employee record. Ask an administrator to provision your resident account.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="resident",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=_user_out(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate with email and password and return a JWT bearer token."""
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is deactivated.",
        )

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=_user_out(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile and linked resident ID."""
    return _user_out(current_user)


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """Admin-only: list all user accounts."""
    users = db.query(User).order_by(User.id.asc()).all()
    return [_user_out(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    """Admin-only: update a user's role or active status."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.id == current_user.id and payload.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot demote their own active account.",
        )

    user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return _user_out(user)


def _send_reset_email(to_email: str, full_name: str, reset_token: str) -> bool:
    """Send password reset code via SMTP if configured; returns True on success."""
    settings = get_settings()
    if not settings.smtp_host.strip():
        return False

    msg = EmailMessage()
    msg["Subject"] = f"{settings.app_name} - Password Reset Code"
    msg["From"] = settings.smtp_from_email.strip() or settings.smtp_user.strip() or "noreply@habitoria.local"
    msg["To"] = to_email
    msg.set_content(
        f"Hello {full_name},\n\n"
        "Use the password reset code below within 15 minutes to set a new password:\n\n"
        f"{reset_token}\n\n"
        "If you did not request this, you can safely ignore this message.\n"
    )
    try:
        with smtplib.SMTP(settings.smtp_host.strip(), settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user.strip():
                server.login(settings.smtp_user.strip(), settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception:
        return False


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Initiate password reset for any active user (Admin, Manager, or Resident)."""
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user or not user.is_active:
        return {
            "message": "If an active account exists for that email, a reset code has been sent.",
            "delivery": "email" if settings.smtp_host.strip() else "simulated",
        }

    reset_token = create_password_reset_token(user, expires_minutes=15)
    if _send_reset_email(user.email, user.full_name, reset_token):
        return {
            "message": "Password reset code sent to your email address.",
            "delivery": "email",
        }

    if settings.app_env.lower() != "production":
        return {
            "message": "Local dev email preview ready (no SMTP configured). Use this reset code within 15 minutes.",
            "delivery": "simulated",
            "reset_token": reset_token,
        }

    return {
        "message": "If an active account exists for that email, a reset code has been sent.",
        "delivery": "email",
    }


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Verify the reset code and store the new bcrypt-hashed password."""
    user = decode_password_reset_token(payload.token, db)
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password updated successfully. You can now sign in with your new password."}


@router.patch("/users/{user_id}/password", response_model=UserOut)
def admin_reset_user_password(
    user_id: int,
    payload: AdminPasswordResetRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    """Admin-only: set a new password for any user account."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    db.refresh(user)
    return _user_out(user)
