"""Provider configuration endpoints.

Reads are open to all org members; writes are administrator-only (spec §17 —
system administrators manage provider configuration).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, require_roles
from app.modules.providers import service
from app.modules.providers.schemas import (
    ProviderCreate,
    ProviderOut,
    ProviderUpdate,
    RuleVersionCreate,
    RuleVersionOut,
)
from app.modules.users.models import User, UserRole
from app.shared.pagination import Page, PageParamsDep

router = APIRouter(prefix="/providers", tags=["providers"])

DbDep = Annotated[Session, Depends(get_db)]
AdminDep = Annotated[User, Depends(require_roles(UserRole.ADMINISTRATOR))]


@router.get("", response_model=Page[ProviderOut])
def list_providers(
    db: DbDep, user: CurrentUser, params: PageParamsDep
) -> Page[ProviderOut]:
    items, total = service.list_providers(
        db, user.organization_id, offset=params.offset, limit=params.page_size
    )
    return Page(
        items=[ProviderOut.model_validate(p) for p in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post("", response_model=ProviderOut, status_code=status.HTTP_201_CREATED)
def create_provider(body: ProviderCreate, db: DbDep, user: AdminDep) -> ProviderOut:
    provider = service.create_provider(
        db,
        user.organization_id,
        actor=user,
        name=body.name,
        provider_code=body.provider_code,
        configuration=body.configuration,
    )
    return ProviderOut.model_validate(provider)


@router.get("/{provider_id}", response_model=ProviderOut)
def get_provider(provider_id: uuid.UUID, db: DbDep, user: CurrentUser) -> ProviderOut:
    return ProviderOut.model_validate(
        service.get_provider(db, user.organization_id, provider_id)
    )


@router.patch("/{provider_id}", response_model=ProviderOut)
def update_provider(
    provider_id: uuid.UUID, body: ProviderUpdate, db: DbDep, user: AdminDep
) -> ProviderOut:
    provider = service.update_provider(
        db,
        user.organization_id,
        provider_id,
        actor=user,
        name=body.name,
        configuration=body.configuration,
    )
    return ProviderOut.model_validate(provider)


@router.get("/{provider_id}/versions", response_model=list[RuleVersionOut])
def list_rule_versions(
    provider_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> list[RuleVersionOut]:
    versions = service.list_rule_versions(db, user.organization_id, provider_id)
    return [RuleVersionOut.model_validate(v) for v in versions]


@router.post(
    "/{provider_id}/versions",
    response_model=RuleVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_rule_version(
    provider_id: uuid.UUID, body: RuleVersionCreate, db: DbDep, user: AdminDep
) -> RuleVersionOut:
    version = service.create_rule_version(
        db,
        user.organization_id,
        provider_id,
        actor=user,
        mapping_configuration=body.mapping_configuration.model_dump(mode="json"),
        fee_configuration=(
            body.fee_configuration.model_dump(mode="json")
            if body.fee_configuration
            else None
        ),
        effective_from=body.effective_from,
        effective_until=body.effective_until,
    )
    return RuleVersionOut.model_validate(version)
