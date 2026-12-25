"""Password hashing, signed session tokens, login throttling and the authority-only guard.

Standard library only. Drivers are anonymous; road authority officials sign in.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Optional

from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.errors import ApiServiceError

AUTHORITY_ROLE = "authority"
GUEST_USERNAME = "guest"

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1


def hash_password(password: str) -> str:
    """Return ``scrypt$n$r$p$salt$hash`` for storage. The plain password is never stored."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p))
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest())


def create_token(secret: str, *, username: str, role: str, ttl_seconds: int) -> str:
    claims = {"sub": username, "role": role, "exp": int(time.time()) + ttl_seconds}
    payload = _b64(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    return f"{payload}.{_sign(payload, secret)}"


def decode_token(token: str, secret: str) -> Optional[dict[str, Any]]:
    """Return the claims of a valid, unexpired token, otherwise ``None``."""
    try:
        payload, signature = token.split(".")
        if not hmac.compare_digest(signature, _sign(payload, secret)):
            return None
        claims = json.loads(_unb64(payload))
        if int(claims["exp"]) < time.time():
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return claims


class LoginThrottle:
    """Blocks a client/username pair after repeated failed sign-ins (in memory, per process)."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 300) -> None:
        self._max = max_failures
        self._window = window_seconds
        self._failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self._window
        recent = [t for t in self._failures.get(key, []) if t > cutoff]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def is_blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self._max

    def record_failure(self, key: str) -> None:
        self._failures[key] = [*self._recent(key), time.monotonic()]

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


_bearer = HTTPBearer(auto_error=False, description="Token returned by POST /api/auth/login.")


def require_authority(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> dict[str, str]:
    """FastAPI dependency: allow only a signed-in road authority official.

    With ``require_login`` off, every caller is treated as a guest official.
    """
    container = request.app.state.container
    if not container.settings.require_login:
        return {"username": GUEST_USERNAME, "role": AUTHORITY_ROLE}
    if credentials is None:
        raise ApiServiceError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="AUTH_REQUIRED",
            message="Sign in as a road authority official to use this.",
        )
    claims = decode_token(credentials.credentials, container.auth_secret)
    user = container.user_store.get(claims["sub"]) if claims else None
    if user is None:
        raise ApiServiceError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
            message="Your session has ended. Sign in again.",
        )
    if user["role"] != AUTHORITY_ROLE:
        raise ApiServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message="This account does not have road authority access.",
        )
    return {"username": user["username"], "role": user["role"]}
