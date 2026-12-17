"""Provider and rule-version service logic."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.audit import service as audit
from app.modules.providers.models import Provider, ProviderRuleVersion
from app.modules.users.models import User


def list_providers(
    db: Session,
    organization_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[Provider], int]:
    filters = [Provider.organization_id == organization_id]
    total = db.scalar(select(func.count()).select_from(Provider).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Provider)
            .where(*filters)
            .order_by(Provider.name, Provider.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_provider(db: Session, organization_id: uuid.UUID, provider_id: uuid.UUID) -> Provider:
    provider = db.scalar(
        select(Provider).where(
            Provider.id == provider_id, Provider.organization_id == organization_id
        )
    )
    if provider is None:
        raise NotFoundError("Provider not found")
    return provider


def create_provider(
    db: Session,
    organization_id: uuid.UUID,
    *,
    actor: User,
    name: str,
    provider_code: str,
    configuration: dict[str, Any] | None,
) -> Provider:
    provider = Provider(
        organization_id=organization_id,
        name=name,
        provider_code=provider_code,
        configuration=configuration,
    )
    db.add(provider)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError(
            "A provider with this code already exists",
            code="PROVIDER_CODE_TAKEN",
        ) from exc
    audit.record(
        db,
        organization_id=organization_id,
        user_id=actor.id,
        action="provider.created",
        resource_type="provider",
        resource_id=provider.id,
        details={"provider_code": provider_code},
    )
    db.commit()
    return provider


def update_provider(
    db: Session,
    organization_id: uuid.UUID,
    provider_id: uuid.UUID,
    *,
    actor: User,
    name: str | None,
    configuration: dict[str, Any] | None,
) -> Provider:
    provider = get_provider(db, organization_id, provider_id)
    changes: dict[str, Any] = {}
    if name is not None and name != provider.name:
        changes["name"] = {"from": provider.name, "to": name}
        provider.name = name
    if configuration is not None:
        changes["configuration"] = "updated"
        provider.configuration = configuration
    if changes:
        audit.record(
            db,
            organization_id=organization_id,
            user_id=actor.id,
            action="provider.updated",
            resource_type="provider",
            resource_id=provider.id,
            details={"changes": changes},
        )
    db.commit()
    return provider


def list_rule_versions(
    db: Session, organization_id: uuid.UUID, provider_id: uuid.UUID
) -> list[ProviderRuleVersion]:
    provider = get_provider(db, organization_id, provider_id)
    return list(
        db.scalars(
            select(ProviderRuleVersion)
            .where(ProviderRuleVersion.provider_id == provider.id)
            .order_by(ProviderRuleVersion.version.desc())
        )
    )


def create_rule_version(
    db: Session,
    organization_id: uuid.UUID,
    provider_id: uuid.UUID,
    *,
    actor: User,
    mapping_configuration: dict[str, Any],
    fee_configuration: dict[str, Any] | None,
    effective_from: datetime,
    effective_until: datetime | None,
) -> ProviderRuleVersion:
    provider = get_provider(db, organization_id, provider_id)
    if effective_until is not None and effective_until <= effective_from:
        raise ValidationError(
            "effective_until must be after effective_from",
            code="INVALID_EFFECTIVE_RANGE",
        )
    next_version = (
        db.scalar(
            select(func.max(ProviderRuleVersion.version)).where(
                ProviderRuleVersion.provider_id == provider.id
            )
        )
        or 0
    ) + 1
    version = ProviderRuleVersion(
        provider_id=provider.id,
        version=next_version,
        mapping_configuration=mapping_configuration,
        fee_configuration=fee_configuration,
        effective_from=effective_from,
        effective_until=effective_until,
        created_by=actor.id,
    )
    db.add(version)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError("Concurrent version creation", code="VERSION_CONFLICT") from exc
    audit.record(
        db,
        organization_id=organization_id,
        user_id=actor.id,
        action="provider.rule_version_created",
        resource_type="provider_rule_version",
        resource_id=version.id,
        details={"provider_id": str(provider.id), "version": next_version},
    )
    db.commit()
    return version


def active_rule_version(
    db: Session, provider_id: uuid.UUID, *, at: datetime | None = None
) -> ProviderRuleVersion | None:
    """The rule version in effect at ``at`` (default: now), if any."""
    moment = at or datetime.now(UTC)
    return db.scalar(
        select(ProviderRuleVersion)
        .where(
            ProviderRuleVersion.provider_id == provider_id,
            ProviderRuleVersion.effective_from <= moment,
            (ProviderRuleVersion.effective_until.is_(None))
            | (ProviderRuleVersion.effective_until > moment),
        )
        .order_by(ProviderRuleVersion.version.desc())
        .limit(1)
    )
