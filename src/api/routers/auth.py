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

from src.api.schemas import UserResponse
from src.config import config
from src.db.models import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])

# Lock an account out after this many consecutive failed logins.
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_DURATION = timedelta(minutes=15)
# Bearer tokens stop working after this long; the user has to log in again.
TOKEN_LIFETIME = timedelta(days=30)
PASSWORD_HASH_ITERATIONS = 600_000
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


async def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """Require an explicitly configured administrator for operational routes.

    Failing closed when ``ADMIN_EMAILS`` is empty prevents a public deployment
    from accidentally granting source and pipeline control to every account.
    """
    if user.email.lower() not in config.app.admin_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required"
        )
    return user


def _generate_token() -> str:
    return "antok_" + secrets.token_hex(32)


def _hash_token(token: str) -> str:
    """What the database stores instead of the bearer token.

    Tokens are 256 random bits, so a plain SHA-256 (no salt or stretching)
    can't be brute-forced, and a leaked users collection yields no usable
    sessions.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def _signup_allowed(email: str) -> bool:
    """The first account (the owner) can always register; after that only
    addresses listed in ADMIN_EMAILS or ALLOWED_EMAILS.

    The API is public, and accounts without their own notification channels
    get digests through the owner's, so open sign-up let anyone who found
    the URL use them (and the owner's SMTP account via test sends).
    """
    if email in config.app.admin_emails or email in config.app.allowed_emails:
        return True
    return await User.find_one({}) is None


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


@router.post("/register", status_code=201)
async def register(req: RegisterRequest) -> UserResponse:
    """Register a new user account."""
    # Checked before the duplicate-email lookup, so strangers can't probe
    # which addresses already have accounts.
    if not await _signup_allowed(req.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign-ups are closed. Ask the administrator to add your email.",
        )
    existing = await User.find_one({"email": req.email.lower().strip()})
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    if len(req.password) < 12:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password too short (min 12 chars)",
        )

    token = _generate_token()
    user = User(
        email=req.email.lower().strip(),
        password_hash=_hash_password(req.password),
        name=req.name.strip() if req.name else "",
        api_token=_hash_token(token),
    )
    await user.insert()
    logger.info("User registered: %s", user.email)
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        api_token=token,
        created_at=str(user.created_at) if user.created_at else None,
    )


@router.post("/login")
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
        created_at=str(user.created_at) if user.created_at else None,
    )
