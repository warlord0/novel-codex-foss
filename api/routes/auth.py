"""Login, logout and credential management for the single owner."""

from collections.abc import Iterator
from typing import Annotated

from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from services import auth
from sqlalchemy.orm import Session

router = APIRouter(
    prefix="/auth",
    tags=["Auth"],
    responses={401: {"description": "Not authenticated"}},
)

limiter = auth.LoginLimiter()


def auth_db() -> Iterator[Session]:
    """The same database the login middleware reads, independent of any other dependency."""
    with SessionLocal() as db:
        yield db


class LoginRequest(BaseModel):
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=auth.MIN_PASSWORD_LENGTH, max_length=200)


class AuthStatus(BaseModel):
    authenticated: bool
    method: str | None = None


class ApiTokenStatus(BaseModel):
    exists: bool


class ApiTokenCreated(BaseModel):
    token: str


def _set_session_cookie(request: Request, response: Response, owner) -> None:
    secure = (
        request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"
    )
    response.set_cookie(
        auth.SESSION_COOKIE,
        auth.make_session(owner),
        max_age=auth.SESSION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def _require_session(request: Request) -> None:
    """Credentials are managed from the browser only, never with an API token."""
    if getattr(request.state, "auth_method", None) != "session":
        raise HTTPException(status_code=401, detail="Log in to do this")


@router.get("/status", response_model=AuthStatus)
def status(request: Request) -> AuthStatus:
    method = getattr(request.state, "auth_method", None)
    return AuthStatus(authenticated=method is not None, method=method)


@router.post("/login", response_model=AuthStatus)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(auth_db)],
) -> AuthStatus:
    client = request.client.host if request.client else "unknown"
    wait = limiter.retry_after(client)
    if wait:
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Try again shortly.",
            headers={"Retry-After": str(wait)},
        )
    owner = auth.get_owner(db)
    if owner is None or not auth.verify_password(body.password, owner.password_hash):
        limiter.record_failure(client)
        raise HTTPException(status_code=401, detail="Incorrect password")
    limiter.clear(client)
    _set_session_cookie(request, response, owner)
    return AuthStatus(authenticated=True, method="session")


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(auth.SESSION_COOKIE)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(auth_db)],
) -> None:
    """Change the password. Every other session ends; this one is renewed."""
    _require_session(request)
    owner = auth.get_owner(db)
    if owner is None or not auth.verify_password(body.current_password, owner.password_hash):
        raise HTTPException(status_code=403, detail="Current password is incorrect")
    auth.set_password(db, owner, body.new_password)
    _set_session_cookie(request, response, owner)


@router.get("/api-token", response_model=ApiTokenStatus)
def api_token_status(request: Request, db: Annotated[Session, Depends(auth_db)]) -> ApiTokenStatus:
    _require_session(request)
    owner = auth.get_owner(db)
    return ApiTokenStatus(exists=bool(owner and owner.api_token_hash))


@router.post("/api-token", response_model=ApiTokenCreated)
def create_api_token(request: Request, db: Annotated[Session, Depends(auth_db)]) -> ApiTokenCreated:
    """Create a token for the MCP server and scripts, replacing any existing one."""
    _require_session(request)
    owner = auth.get_owner(db)
    if owner is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return ApiTokenCreated(token=auth.create_api_token(db, owner))


@router.delete("/api-token", status_code=204)
def revoke_api_token(request: Request, db: Annotated[Session, Depends(auth_db)]) -> None:
    _require_session(request)
    owner = auth.get_owner(db)
    if owner is not None:
        auth.revoke_api_token(db, owner)
