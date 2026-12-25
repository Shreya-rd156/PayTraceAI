"""Password hashing, login sessions and the login rate limit."""

import hashlib
import hmac
import os
import time
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models import User

SESSION_COOKIE = "paytrace_session"
SESSION_SECONDS = 8 * 60 * 60

serializer = URLSafeTimedSerializer(settings.secret_key, salt="paytrace-login")


def scrypt(password: str, salt: bytes) -> str:
    # scrypt is slow on purpose, which makes stolen hashes hard to guess.
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return f"{salt.hex()}${scrypt(password, salt)}"


def check_password(password: str, saved: str) -> bool:
    salt, expected = saved.split("$")
    return hmac.compare_digest(scrypt(password, bytes.fromhex(salt)), expected)


# Checked when an email is unknown, so both failures take the same time.
FAKE_HASH = hash_password("nobody uses this password")


def create_session_token(user_id: int) -> str:
    return serializer.dumps(user_id)


def optional_user(
    session: Annotated[Session, Depends(get_session)],
    paytrace_session: Annotated[str | None, Cookie()] = None,
) -> User | None:
    """Return the logged-in reviewer, or None for a visitor."""
    if paytrace_session is None:
        return None
    try:
        user_id = serializer.loads(paytrace_session, max_age=SESSION_SECONDS)
    except BadSignature:  # also covers expired sessions
        return None
    return session.get(User, user_id)


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    """Protect an endpoint: visitors who are not logged in get error 401."""
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in first.")
    return user


class LoginLimiter:
    """Allow five wrong passwords per email every fifteen minutes."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 900) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.failures: dict[str, list[float]] = {}

    def is_blocked(self, email: str) -> bool:
        cutoff = time.monotonic() - self.window_seconds
        recent = [moment for moment in self.failures.get(email, []) if moment > cutoff]
        if recent:
            self.failures[email] = recent
        else:
            self.failures.pop(email, None)
        return len(recent) >= self.max_failures

    def add_failure(self, email: str) -> None:
        self.failures.setdefault(email, []).append(time.monotonic())

    def clear(self, email: str) -> None:
        self.failures.pop(email, None)


login_limiter = LoginLimiter()
