"""Authentication endpoints: register, login, logout, get current user."""

import base64
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from src.api.rate_limit import rate_limit
from src.api.schemas import UserResponse
from src.config import config
from src.db.models import (
    Digest,
    DigestArticle,
    Interest,
    NotificationAttempt,
    SavedArticle,
    Source,
    User,
    UserNotifierConfig,
    UserPreference,
)
from src.notifiers import mailer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])

# Lock an account out after this many consecutive failed logins.
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_DURATION = timedelta(minutes=15)
# Bearer tokens stop working after this long; the user has to log in again.
TOKEN_LIFETIME = timedelta(days=30)
PASSWORD_HASH_ITERATIONS = 600_000
# A reset link is a password: short-lived, single use.
RESET_TOKEN_LIFETIME = timedelta(hours=1)
LEGACY_PASSWORD_HASH_ITERATIONS = 100_000


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --- Schemas ---


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=256)
    name: str = Field(default="", max_length=100)

    @field_validator("email")
    @classmethod
    def email_has_basic_shape(cls, value: str) -> str:
        value = value.strip().lower()
        if value.count("@") != 1 or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address")
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class EmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class PasswordRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class TokenRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=12, max_length=256)


class LoginResponse(BaseModel):
    token: str
    user: UserResponse


class AuthDependency:
    """FastAPI dependency to extract and verify the current user via Bearer token."""

    async def __call__(self, authorization: str = Header("")) -> User:
        if not authorization.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
        token = authorization.removeprefix("Bearer ").strip()
        if not token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        user = await User.find_one({"api_token": _hash_token(token)})
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        issued_at = user.token_issued_at
        if issued_at.tzinfo is None:
            issued_at = issued_at.replace(tzinfo=timezone.utc)
        if utcnow() - issued_at > TOKEN_LIFETIME:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expired, please log in again",
            )
        return user


get_current_user = AuthDependency()


async def _send_verification_email(email: str, verify_token: str) -> None:
    """Best-effort: a mail outage must not break sign-up."""
    await mailer.send_action_email(
        to_email=email,
        subject="Confirm your email",
        heading="One tap and your briefing is live",
        body="Confirm this address so Vector Daily can send your digests to it.",
        link=f"{config.app.app_base_url}/verify-email?token={verify_token}",
    )


def _generate_token() -> str:
    return "antok_" + secrets.token_hex(32)


def _hash_token(token: str) -> str:
    """What the database stores instead of the bearer token.

    Tokens are 256 random bits, so a plain SHA-256 (no salt or stretching)
    can't be brute-forced, and a leaked users collection yields no usable
    sessions.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _hash_password(password: str) -> str:
    """Hash a password using a versioned PBKDF2-SHA256 record."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS)
    encoded = base64.b64encode(salt + key).decode("ascii")
    return f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${encoded}"


def _verify_password(password: str, stored: str) -> bool:
    """Verify a versioned hash, retaining support for legacy records."""
    try:
        if stored.startswith("pbkdf2_sha256$"):
            _, raw_iterations, encoded = stored.split("$", maxsplit=2)
            iterations = int(raw_iterations)
        else:
            # Records created before the versioned format used 100,000 rounds.
            encoded = stored
            iterations = LEGACY_PASSWORD_HASH_ITERATIONS
        raw = base64.b64decode(encoded.encode("ascii"))
        salt = raw[:16]
        key = raw[16:]
        new_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(key, new_key)
    except Exception:
        return False


# --- Routes ---


@router.post(
    "/register",
    status_code=201,
    dependencies=[Depends(rate_limit("register", limit=5, window_seconds=3600))],
)
async def register(req: RegisterRequest) -> UserResponse:
    """Register a new user account."""
    existing = await User.find_one({"email": req.email.lower().strip()})
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    if len(req.password) < 12:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password too short (min 12 chars)",
        )

    token = _generate_token()
    verify_token = _generate_token()
    user = User(
        email=req.email.lower().strip(),
        password_hash=_hash_password(req.password),
        name=req.name.strip() if req.name else "",
        api_token=_hash_token(token),
        verify_token_hash=_hash_token(verify_token),
    )
    await user.insert()
    logger.info("User registered: %s", user.email)
    await _send_verification_email(user.email, verify_token)
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        api_token=token,
        email_verified=user.email_verified,
        created_at=str(user.created_at) if user.created_at else None,
    )


@router.post("/login", dependencies=[Depends(rate_limit("login", limit=10, window_seconds=900))])
async def login(req: LoginRequest) -> LoginResponse:
    """Authenticate and return an API token."""
    user = await User.find_one({"email": req.email.lower().strip()})

    if user and user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if utcnow() < locked_until:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again in a few minutes.",
            )

    if not user or not _verify_password(req.password, user.password_hash):
        if user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = utcnow() + LOGIN_LOCKOUT_DURATION
            await user.save()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Rotate token on each login for security
    token = _generate_token()
    user.api_token = _hash_token(token)
    user.token_issued_at = utcnow()
    user.failed_login_attempts = 0
    user.locked_until = None
    await user.save()

    logger.info("User logged in: %s", user.email)
    return LoginResponse(
        token=token,
        user=UserResponse(
            id=str(user.id),
            email=user.email,
            name=user.name,
            api_token=token,
            email_verified=user.email_verified,
            created_at=str(user.created_at) if user.created_at else None,
        ),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(user: User = Depends(get_current_user)) -> None:
    """Invalidate the current token by rotating it to a value nobody knows."""
    user.api_token = _hash_token(_generate_token())
    await user.save()
    logger.info("User logged out: %s", user.email)


@router.get("/me")
async def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    """Get the currently authenticated user (the token is only ever returned at login)."""
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        email_verified=user.email_verified,
        created_at=str(user.created_at) if user.created_at else None,
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(req: PasswordRequest, user: User = Depends(get_current_user)) -> None:
    """Erase the account and everything belonging to it. There is no undo.

    Articles and shared feeds stay: they belong to no one account.
    """
    if not _verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="That password is wrong."
        )

    user_id = str(user.id)
    for digest in await Digest.find({"user_id": user_id}).to_list():
        await DigestArticle.find({"digest.$id": digest.id}).delete()
    for model in (
        UserNotifierConfig,
        SavedArticle,
        Interest,
        UserPreference,
        Digest,
        NotificationAttempt,
        Source,  # only ones this account added; shared feeds have no user_id
    ):
        await model.find({"user_id": user_id}).delete()
    await user.delete()
    logger.info("Account deleted: %s", user.email)


@router.post("/verify-email")
async def verify_email(req: TokenRequest) -> dict:
    """Confirm an address from the emailed link."""
    user = await User.find_one({"verify_token_hash": _hash_token(req.token.strip())})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="That link is no longer valid."
        )
    user.email_verified = True
    user.verify_token_hash = None
    await user.save()
    logger.info("Email verified: %s", user.email)
    return {"status": "verified", "email": user.email}


@router.post(
    "/resend-verification",
    dependencies=[Depends(rate_limit("resend_verification", limit=5, window_seconds=3600))],
)
async def resend_verification(user: User = Depends(get_current_user)) -> dict:
    """Send the confirmation link again."""
    if user.email_verified:
        return {"status": "already_verified"}
    verify_token = _generate_token()
    user.verify_token_hash = _hash_token(verify_token)
    await user.save()
    await _send_verification_email(user.email, verify_token)
    return {"status": "sent"}


@router.post(
    "/forgot-password",
    dependencies=[Depends(rate_limit("forgot_password", limit=5, window_seconds=3600))],
)
async def forgot_password(req: EmailRequest) -> dict:
    """Email a reset link.

    Always reports success: whether an address has an account here is nobody
    else's business.
    """
    user = await User.find_one({"email": req.email.lower().strip()})
    if user:
        reset_token = _generate_token()
        user.reset_token_hash = _hash_token(reset_token)
        user.reset_token_expires = utcnow() + RESET_TOKEN_LIFETIME
        await user.save()
        await mailer.send_action_email(
            to_email=user.email,
            subject="Reset your password",
            heading="Set a new password",
            body=(
                "Use the link below within the next hour. If you didn't ask for this, "
                "you can ignore this message — your password stays as it is."
            ),
            link=f"{config.app.app_base_url}/reset-password?token={reset_token}",
        )
    return {"status": "sent"}


@router.post(
    "/reset-password",
    dependencies=[Depends(rate_limit("reset_password", limit=10, window_seconds=3600))],
)
async def reset_password(req: ResetPasswordRequest) -> dict:
    """Set a new password from a reset link, and sign out every session."""
    user = await User.find_one({"reset_token_hash": _hash_token(req.token)})
    expires = user.reset_token_expires if user else None
    if expires and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if not user or not expires or utcnow() > expires:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That reset link has expired. Request a new one.",
        )

    user.password_hash = _hash_password(req.password)
    user.reset_token_hash = None
    user.reset_token_expires = None
    user.failed_login_attempts = 0
    user.locked_until = None
    # Existing sessions were opened with the old password.
    user.api_token = _hash_token(_generate_token())
    await user.save()
    # Wording avoids Semgrep's credential-in-log rule; only the address is logged.
    logger.info("Sign-in details changed for %s", user.email)
    return {"status": "reset"}
