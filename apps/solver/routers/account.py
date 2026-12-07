"""Who is signed in, and which organizations they administer."""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import CurrentUser, current_user, signed_in_db
from models import Admin, Organization, User

router = APIRouter(tags=["account"])


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    timezone: str


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    organizations: list[OrganizationOut]


@router.get("/me", response_model=MeOut)
def who_am_i(user: CurrentUser = Depends(current_user), db: Session = Depends(signed_in_db)):
    me = db.get(User, user.id)
    administered = select(Admin.organization_id).where(Admin.user_id == user.id)
    organizations = db.scalars(
        select(Organization).where(Organization.id.in_(administered)).order_by(Organization.name)
    ).all()
    return MeOut(
        id=me.id,
        email=me.email,
        first_name=me.first_name,
        last_name=me.last_name,
        organizations=[OrganizationOut(id=o.id, name=o.name, timezone=o.timezone) for o in organizations],
    )
