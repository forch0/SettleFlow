"""Organization provisioning and management."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.modules.audit import service as audit
from app.modules.organizations.models import Organization
from app.modules.users.models import User, UserRole


def provision_organization(
    db: Session, *, name: str, admin_email: str, admin_password_hash: str
) -> tuple[Organization, User]:
    """Create an organization and its first administrator atomically.

    Email uniqueness is enforced by the database; a taken email surfaces as
    ``EMAIL_TAKEN`` rather than a 500.
    """
    org = Organization(name=name)
    admin = User(
        organization=org,
        email=admin_email.lower(),
        password_hash=admin_password_hash,
        role=UserRole.ADMINISTRATOR.value,
    )
    db.add_all([org, admin])
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError(
            "A user with this email already exists", code="EMAIL_TAKEN"
        ) from exc
    audit.record(
        db,
        organization_id=org.id,
        user_id=admin.id,
        action="organization.provisioned",
        resource_type="organization",
        resource_id=org.id,
        details={"organization_name": org.name},
    )
    db.commit()
    return org, admin


def get_organization(db: Session, org_id: uuid.UUID) -> Organization | None:
    return db.get(Organization, org_id)


def update_organization(db: Session, org: Organization, *, name: str) -> Organization:
    org.name = name
    db.commit()
    return org


def email_in_use(db: Session, email: str) -> bool:
    return db.scalar(select(User.id).where(User.email == email.lower()).limit(1)) is not None
