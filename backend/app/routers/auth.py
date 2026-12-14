import re

from fastapi import APIRouter, Depends, Request, Response, status
from sqlmodel import Session as DBSession
from sqlmodel import func, select

from .. import oauth, schemas
from ..auth import (
    create_session,
    current_token_hash,
    destroy_session,
    get_current_user,
    revoke_all_sessions,
    revoke_other_sessions,
)
from ..config import settings
from ..db import get_session
from ..errors import api_error
from ..models import User
from ..ratelimit import RATE_LIMITED_MESSAGE, allow, limiter
from ..security import dummy_verify, hash_password, needs_rehash, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"[A-Za-z0-9._-]{3,40}")


def _same_username(username: str):
    return func.lower(func.trim(User.username)) == username.lower()


def _login_user(db: DBSession, username: str) -> User | None:
    exact = db.exec(select(User).where(User.username == username)).first()
    if exact:
        return exact
    same = func.lower(func.trim(User.username)) == username.strip().lower()
    matches = db.exec(select(User).where(same)).all()
    return matches[0] if len(matches) == 1 else None


@router.post("/register", response_model=schemas.UserOut, status_code=201)
@limiter.limit(settings.rate_limit_register)
def register(request: Request, creds: schemas.Credentials, response: Response,
             db: DBSession = Depends(get_session)):
    if not settings.allow_registration:
        raise api_error(
            status.HTTP_403_FORBIDDEN,
            "registration_closed",
            "Registration is closed on this server.",
        )
    username = creds.username.strip()
    if not USERNAME_RE.fullmatch(username):
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "username_invalid",
            "A username takes 3 to 40 letters a-z, digits, dots, hyphens or underscores.",
        )
    exists = db.exec(select(User).where(_same_username(username))).first()
    if exists:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "username_taken",
            "That username is already taken.",
        )
    user = User(username=username, password_hash=hash_password(creds.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    create_session(db, user.id, response)
    return schemas.UserOut(id=user.id, username=user.username)


@router.post("/login", response_model=schemas.UserOut)
@limiter.limit(settings.rate_limit_login)
def login(request: Request, creds: schemas.LoginIn, response: Response,
          db: DBSession = Depends(get_session)):
    user = _login_user(db, creds.username)
    if not user:
        dummy_verify(creds.password)
        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_credentials",
            "Invalid username or password.",
        )
    if not verify_password(creds.password, user.password_hash):
        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_credentials",
            "Invalid username or password.",
        )
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(creds.password)
        db.add(user)
        db.commit()
    create_session(db, user.id, response)
    return schemas.UserOut(id=user.id, username=user.username)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DBSession = Depends(get_session)):
    destroy_session(db, request, response)


@router.post("/change-password", status_code=204)
@limiter.limit(settings.rate_limit_login)
def change_password(request: Request, body: schemas.PasswordChange,
                    db: DBSession = Depends(get_session),
                    user: User = Depends(get_current_user)):
    if not allow(settings.rate_limit_login, "change-password", str(user.id)):
        raise api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "rate_limited",
            RATE_LIMITED_MESSAGE,
        )
    if not verify_password(body.current_password, user.password_hash):
        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "wrong_current_password",
            "The current password is wrong.",
        )
    user.password_hash = hash_password(body.new_password)
    db.add(user)
    revoke_other_sessions(db, user.id, current_token_hash(request))
    oauth.revoke_user_grants(db, user.id)
    db.commit()


@router.post("/logout-all", status_code=204)
def logout_all(request: Request, response: Response, db: DBSession = Depends(get_session),
               user: User = Depends(get_current_user)):
    revoke_all_sessions(db, user.id)
    oauth.revoke_user_grants(db, user.id)
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")


@router.get("/me", response_model=schemas.UserOut)
def me(user: User = Depends(get_current_user)):
    return schemas.UserOut(id=user.id, username=user.username)
