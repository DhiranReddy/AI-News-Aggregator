"""Authentication endpoints: register, login, get current user."""

import base64
import hashlib
import hmac
import logging
import os
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from src.api.schemas import UserResponse
from src.db.models import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])


# --- Schemas ---


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=6, max_length=256)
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
        user = await User.find_one({"api_token": token})
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        return user


get_current_user = AuthDependency()


def _generate_token() -> str:
    return "antok_" + secrets.token_hex(32)


def _hash_password(password: str) -> str:
    """Hash a password using PBKDF2-SHA256 with a random salt."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
    return base64.b64encode(salt + key).decode("ascii")


def _verify_password(password: str, stored: str) -> bool:
    """Verify a password against a PBKDF2 hash."""
    try:
        raw = base64.b64decode(stored.encode("ascii"))
        salt = raw[:16]
        key = raw[16:]
        new_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
        return hmac.compare_digest(key, new_key)
    except Exception:
        return False


# --- Routes ---


@router.post("/register", status_code=201)
async def register(req: RegisterRequest) -> UserResponse:
    """Register a new user account."""
    existing = await User.find_one({"email": req.email.lower().strip()})
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    if len(req.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password too short (min 6 chars)",
        )

    user = User(
        email=req.email.lower().strip(),
        password_hash=_hash_password(req.password),
        name=req.name.strip() if req.name else "",
        api_token=_generate_token(),
    )
    await user.insert()
    logger.info("User registered: %s", user.email)
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        api_token=user.api_token,
        created_at=str(user.created_at) if user.created_at else None,
    )


@router.post("/login")
async def login(req: LoginRequest) -> LoginResponse:
    """Authenticate and return an API token."""
    user = await User.find_one({"email": req.email.lower().strip()})
    if not user or not _verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Rotate token on each login for security
    user.api_token = _generate_token()
    await user.save()

    logger.info("User logged in: %s", user.email)
    return LoginResponse(
        token=user.api_token,
        user=UserResponse(
            id=str(user.id),
            email=user.email,
            name=user.name,
            api_token=user.api_token,
            created_at=str(user.created_at) if user.created_at else None,
        ),
    )


@router.get("/me")
async def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    """Get the currently authenticated user."""
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        api_token=user.api_token,
        created_at=str(user.created_at) if user.created_at else None,
    )
