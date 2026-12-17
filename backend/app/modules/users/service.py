"""User management within the caller's organization.

Every function takes ``organization_id`` explicitly — org scoping is not
implicit and cannot be forgotten at a call site.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.audit import service as audit
from app.modules.users.models import User


def list_users(
    db: Session,
    organization_id: uuid.UUID,
    *,
    role: str | None = None,
    is_active: bool | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[User], int]:
    filters = [User.organization_id == organization_id]
    if role:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active == is_active)

    total = db.scalar(select(func.count()).select_from(User).where(*filters)) or 0
    items = list(
        db.scalars(
            select(User)
            .where(*filters)
            .order_by(User.created_at.desc(), User.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_user_in_org(db: Session, organization_id: uuid.UUID, user_id: uuid.UUID) -> User:
    user = db.scalar(
        select(User).where(User.id == user_id, User.organization_id == organization_id)
    )
    if user is None:
        # 404 rather than 403 — the existence of another org's users is not leaked.
        raise NotFoundError("User not found")
    return user


def create_user(
    db: Session,
    organization_id: uuid.UUID,
    *,
    actor: User,
    email: str,
    password_hash: str,
    role: str,
) -> User:
    user = User(
        organization_id=organization_id,
        email=email.lower(),
        password_hash=password_hash,
        role=role,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError(
            "A user with this email already exists", code="EMAIL_TAKEN"
        ) from exc
    audit.record(
        db,
        organization_id=organization_id,
        user_id=actor.id,
        action="user.created",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "role": user.role},
    )
    db.commit()
    return user


def update_user(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    actor: User,
    role: str | None = None,
    is_active: bool | None = None,
    password_hash: str | None = None,
) -> User:
    user = get_user_in_org(db, organization_id, user_id)
    changes: dict[str, object] = {}
    if role is not None and role != user.role:
        changes["role"] = {"from": user.role, "to": role}
        user.role = role
    if is_active is not None and is_active != user.is_active:
        changes["is_active"] = {"from": user.is_active, "to": is_active}
        user.is_active = is_active
    if password_hash is not None:
        changes["password"] = "reset"
        user.password_hash = password_hash
    if changes:
        audit.record(
            db,
            organization_id=organization_id,
            user_id=actor.id,
            action="user.updated",
            resource_type="user",
            resource_id=user.id,
            details={"changes": changes},
        )
    db.commit()
    return user
