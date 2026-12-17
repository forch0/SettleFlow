"""User management endpoints (admin-only, per spec §17 roles)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import hash_password, require_roles
from app.modules.users import service
from app.modules.users.models import User, UserRole
from app.modules.users.schemas import UserCreate, UserOut, UserUpdate
from app.shared.pagination import Page, PageParamsDep

router = APIRouter(prefix="/users", tags=["users"])

DbDep = Annotated[Session, Depends(get_db)]
AdminDep = Annotated[User, Depends(require_roles(UserRole.ADMINISTRATOR))]


@router.get("", response_model=Page[UserOut])
def list_users(
    db: DbDep,
    user: AdminDep,
    params: PageParamsDep,
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
) -> Page[UserOut]:
    items, total = service.list_users(
        db,
        user.organization_id,
        role=role.value if role else None,
        is_active=is_active,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[UserOut.model_validate(u) for u in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: DbDep, user: AdminDep) -> UserOut:
    created = service.create_user(
        db,
        user.organization_id,
        actor=user,
        email=body.email,
        password_hash=hash_password(body.password),
        role=body.role.value,
    )
    return UserOut.model_validate(created)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, db: DbDep, user: AdminDep) -> UserOut:
    found = service.get_user_in_org(db, user.organization_id, user_id)
    return UserOut.model_validate(found)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, db: DbDep, user: AdminDep) -> UserOut:
    updated = service.update_user(
        db,
        user.organization_id,
        user_id,
        actor=user,
        role=body.role.value if body.role else None,
        is_active=body.is_active,
        password_hash=hash_password(body.password) if body.password else None,
    )
    return UserOut.model_validate(updated)
