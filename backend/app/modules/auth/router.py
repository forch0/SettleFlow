"""Auth endpoints: login, refresh, logout, me."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import CurrentUser, create_access_token
from app.modules.audit import service as audit
from app.modules.auth import service
from app.modules.auth.schemas import AccessTokenResponse, LoginRequest, TokenResponse
from app.modules.users.models import User
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

DbDep = Annotated[Session, Depends(get_db)]


def _refresh_cookie_path() -> str:
    return "/api/v1/auth"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.refresh_cookie_secure,
        path=_refresh_cookie_path(),
    )


def _read_refresh_cookie(request: Request) -> str | None:
    return request.cookies.get(get_settings().refresh_cookie_name)


def _token_response(user: User) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user),
        expires_in=settings.access_token_ttl_seconds,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, response: Response, db: DbDep) -> TokenResponse:
    user = service.authenticate(db, body.email, body.password)
    if user is None:
        # Uniform failure — do not reveal whether the email exists.
        raise UnauthorizedError("Invalid email or password")
    raw_refresh = service.issue_refresh_token(db, user)
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
    )
    db.commit()
    _set_refresh_cookie(response, raw_refresh)
    return _token_response(user)


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh(request: Request, response: Response, db: DbDep) -> AccessTokenResponse:
    raw = _read_refresh_cookie(request)
    if not raw:
        raise UnauthorizedError("No refresh token")
    user, new_raw = service.rotate_refresh_token(db, raw)
    _set_refresh_cookie(response, new_raw)
    settings = get_settings()
    return AccessTokenResponse(
        access_token=create_access_token(user),
        expires_in=settings.access_token_ttl_seconds,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DbDep) -> None:
    service.revoke_refresh_token(db, _read_refresh_cookie(request))
    response.delete_cookie(
        key=get_settings().refresh_cookie_name, path=_refresh_cookie_path()
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
