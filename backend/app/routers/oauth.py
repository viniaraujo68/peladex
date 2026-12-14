from fastapi import APIRouter, Depends
from sqlmodel import Session as DBSession

from .. import models, oauth, schemas
from ..auth import get_current_user
from ..db import get_session

router = APIRouter(prefix="/api/oauth", tags=["oauth"])


@router.get("/requests/{request_id}", response_model=schemas.OAuthConsentOut)
def read_request(request_id: str, _: models.User = Depends(get_current_user),
                 db: DBSession = Depends(get_session)):
    return oauth.describe_request(db, request_id)


@router.post("/requests/{request_id}/approve", response_model=schemas.OAuthRedirectOut)
def approve_request(request_id: str, user: models.User = Depends(get_current_user),
                    db: DBSession = Depends(get_session)):
    redirect_to = oauth.approve_request(db, request_id, user.id)
    db.commit()
    return schemas.OAuthRedirectOut(redirect_to=redirect_to)


@router.post("/requests/{request_id}/deny", response_model=schemas.OAuthRedirectOut)
def deny_request(request_id: str, _: models.User = Depends(get_current_user),
                 db: DBSession = Depends(get_session)):
    redirect_to = oauth.deny_request(db, request_id)
    db.commit()
    return schemas.OAuthRedirectOut(redirect_to=redirect_to)


@router.get("/grants", response_model=list[schemas.OAuthGrantOut])
def list_grants(user: models.User = Depends(get_current_user),
                db: DBSession = Depends(get_session)):
    return oauth.list_grants(db, user.id)


@router.delete("/grants/{grant_id}", status_code=204)
def revoke_grant(grant_id: schemas.PathId, user: models.User = Depends(get_current_user),
                 db: DBSession = Depends(get_session)):
    oauth.revoke_grant(db, user.id, grant_id)
    db.commit()
