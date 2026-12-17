"""Organization request/response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.users.schemas import UserOut


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime


class ProvisionRequest(BaseModel):
    """Bootstrap an organization together with its first administrator."""

    name: str = Field(min_length=1, max_length=200)
    admin_email: EmailStr
    admin_password: str = Field(min_length=8, max_length=128)


class ProvisionResponse(BaseModel):
    organization: OrganizationOut
    admin_user: UserOut


class OrganizationUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
