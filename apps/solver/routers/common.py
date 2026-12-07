"""Lookups shared by the organization routers."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models import Season


def season_in_org(db: Session, org_id: uuid.UUID, season_id: uuid.UUID) -> Season:
    season = db.get(Season, season_id)
    if season is None or season.organization_id != org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Season not found")
    return season
