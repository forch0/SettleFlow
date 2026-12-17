"""Per-organization sequential reference counters.

Generates human-readable references like ``IMP-000123`` or ``EXC-001201``
inside the caller's transaction, using an atomic UPSERT so concurrent
requests can never receive the same reference.
"""

import uuid

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.modules.organizations.models import OrgCounter


def next_reference(db: Session, organization_id: uuid.UUID, kind: str, prefix: str) -> str:
    stmt = (
        pg_insert(OrgCounter)
        .values(organization_id=organization_id, kind=kind, value=1)
        .on_conflict_do_update(
            index_elements=["organization_id", "kind"],
            set_={"value": OrgCounter.value + 1},
        )
        .returning(OrgCounter.value)
    )
    value = db.execute(stmt).scalar_one()
    return f"{prefix}-{value:06d}"
