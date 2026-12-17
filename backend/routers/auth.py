"""Sign-in for road authority officials."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field

from backend.errors import ApiServiceError
from backend.schemas.common import ErrorEnvelope
from backend.security import create_token, require_authority, verify_password
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class UserInfo(BaseModel):
    username: str
    role: str


class LoginResponse(BaseModel):
    token: str
    expires_in: int = Field(..., description="Token lifetime in seconds.")
    user: UserInfo


@router.post(
    "/login",
    response_model=LoginResponse,
    responses={401: {"model": ErrorEnvelope}, 429: {"model": ErrorEnvelope}},
    summary="Sign in as a road authority official",
)
def login(
    payload: LoginRequest,
    request: Request,
    container: ServiceContainer = Depends(get_container),
) -> LoginResponse:
    client = request.client.host if request.client else "unknown"
    key = f"{client}:{payload.username.lower()}"
    if container.login_throttle.is_blocked(key):
        raise ApiServiceError(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="TOO_MANY_ATTEMPTS",
            message="Too many failed sign-ins. Wait five minutes and try again.",
        )
    user = container.user_store.get(payload.username)
    if user is None or not verify_password(payload.password, user["password_hash"]):
        container.login_throttle.record_failure(key)
        raise ApiServiceError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="BAD_CREDENTIALS",
            message="Wrong username or password.",
        )
    container.login_throttle.reset(key)
    ttl = container.settings.auth_token_minutes * 60
    token = create_token(container.auth_secret, username=user["username"], role=user["role"], ttl_seconds=ttl)
    return LoginResponse(token=token, expires_in=ttl, user=UserInfo(username=user["username"], role=user["role"]))


@router.get(
    "/me",
    response_model=UserInfo,
    responses={401: {"model": ErrorEnvelope}},
    summary="Who is signed in",
)
def me(user: dict[str, str] = Depends(require_authority)) -> UserInfo:
    return UserInfo(**user)
