"""Log in, log out, and ask who is logged in."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_session
from app.models import User
from app.schemas import LoginRequest, SessionOut
from app.security import (
    FAKE_HASH,
    SESSION_COOKIE,
    SESSION_SECONDS,
    check_password,
    create_session_token,
    login_limiter,
    optional_user,
)

router = APIRouter(prefix="/api/auth", tags=["login"])


@router.post("/login")
def login(
    data: LoginRequest,
    response: Response,
    session: Annotated[Session, Depends(get_session)],
) -> SessionOut:
    email = data.email.strip().lower()
    if login_limiter.is_blocked(email):
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")

    user = session.scalar(select(User).where(User.email == email))
    saved_hash = user.password_hash if user else FAKE_HASH
    if not check_password(data.password, saved_hash) or user is None:
        login_limiter.add_failure(email)
        raise HTTPException(401, "Wrong email or password.")

    login_limiter.clear(email)
    response.set_cookie(
        SESSION_COOKIE,
        create_session_token(user.id),
        max_age=SESSION_SECONDS,
        httponly=True,  # JavaScript cannot read it
        samesite="strict",  # other websites cannot send it
        secure=settings.cookie_secure,
    )
    return SessionOut(email=user.email)


@router.post("/logout")
def logout(response: Response) -> SessionOut:
    response.delete_cookie(SESSION_COOKIE)
    return SessionOut(email=None)


@router.get("/me")
def me(user: Annotated[User | None, Depends(optional_user)]) -> SessionOut:
    return SessionOut(email=user.email if user else None)
