"""Authentication service: login, refresh rotation, revocation.

Refresh tokens are rotating and reuse-detecting: presenting an
already-revoked refresh token revokes that user's entire token family —
standard mitigation against refresh-token theft.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.models import RefreshToken
from app.modules.users.models import User


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None or not verify_password(user.password_hash, password):
        return None
    if not user.is_active:
        return None
    return user


def issue_refresh_token(db: Session, user: User) -> str:
    """Persist a hashed refresh token; return the raw token for the cookie."""
    settings = get_settings()
    raw, token_hash = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC)
            + timedelta(seconds=settings.refresh_token_ttl_seconds),
        )
    )
    return raw


def rotate_refresh_token(db: Session, raw_token: str) -> tuple[User, str]:
    """Validate + rotate a refresh token. Returns the user and new raw token."""
    token = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )
    if token is None:
        raise UnauthorizedError("Invalid refresh token")

    now = datetime.now(UTC)
    if token.revoked_at is not None:
        # Reuse of a rotated token: treat as possible theft and kill the family.
        revoke_all_for_user(db, token.user_id)
        raise UnauthorizedError("Refresh token reuse detected; session revoked")
    if token.expires_at <= now:
        raise UnauthorizedError("Refresh token expired")

    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Account is inactive or no longer exists")

    token.revoked_at = now
    new_raw = issue_refresh_token(db, user)
    db.commit()
    return user, new_raw


def revoke_refresh_token(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_refresh_token(raw_token),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()


def revoke_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()
