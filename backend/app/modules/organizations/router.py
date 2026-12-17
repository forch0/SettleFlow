"""Organization endpoints.

``POST /organizations`` is the provisioning endpoint — it creates the org
and its first admin, and is intentionally unauthenticated so the system can
be bootstrapped (documented in the README; add sign-up restrictions for a
real deployment).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.security import CurrentUser, hash_password, require_roles
from app.modules.organizations import service
from app.modules.organizations.schemas import (
    OrganizationOut,
    OrganizationUpdate,
    ProvisionRequest,
    ProvisionResponse,
)
from app.modules.users.models import User, UserRole
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/organizations", tags=["organizations"])

DbDep = Annotated[Session, Depends(get_db)]


@router.post("", response_model=ProvisionResponse, status_code=status.HTTP_201_CREATED)
def provision(body: ProvisionRequest, db: DbDep) -> ProvisionResponse:
    org, admin = service.provision_organization(
        db,
        name=body.name,
        admin_email=body.admin_email,
        admin_password_hash=hash_password(body.admin_password),
    )
    return ProvisionResponse(
        organization=OrganizationOut.model_validate(org),
        admin_user=UserOut.model_validate(admin),
    )


@router.get("/me", response_model=OrganizationOut)
def get_my_organization(user: CurrentUser, db: DbDep) -> OrganizationOut:
    org = service.get_organization(db, user.organization_id)
    return OrganizationOut.model_validate(org)


@router.patch("/me", response_model=OrganizationOut)
def update_my_organization(
    body: OrganizationUpdate,
    db: DbDep,
    user: Annotated[User, Depends(require_roles(UserRole.ADMINISTRATOR))],
) -> OrganizationOut:
    org = service.get_organization(db, user.organization_id)
    if org is None:
        raise NotFoundError("Organization not found")
    org = service.update_organization(db, org, name=body.name)
    return OrganizationOut.model_validate(org)
