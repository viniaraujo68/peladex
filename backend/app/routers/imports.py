from fastapi import APIRouter, Depends, Request, status
from sqlmodel import Session as DBSession

from .. import importer, models, schemas
from ..auth import require_owner
from ..config import settings
from ..db import get_session
from ..errors import api_error
from ..ratelimit import limiter
from .groups import load_group

router = APIRouter(prefix="/api/groups/{group_id}", tags=["import"])

REFUSAL_STATUS = {
    "import_invalid": status.HTTP_400_BAD_REQUEST,
    "unknown_players": status.HTTP_400_BAD_REQUEST,
    "matchday_exists": status.HTTP_409_CONFLICT,
}
REFUSAL_MESSAGE = {
    "import_invalid": "The text has errors to fix before importing.",
    "unknown_players": "The text names players this group does not have yet: {details}.",
    "matchday_exists": "The group already has a matchday on {details}.",
}


@router.post("/import/preview", response_model=schemas.ImportPreviewOut)
@limiter.limit(settings.rate_limit_import)
def preview_import(request: Request, group_id: schemas.PathId, body: schemas.ImportPreviewIn,
                   _: models.User = Depends(require_owner),
                   db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    return importer.preview(db, group, importer.parse(db, group, body.text))


@router.post("/import", response_model=schemas.ImportCommitOut)
@limiter.limit(settings.rate_limit_import)
def commit_import(request: Request, group_id: schemas.PathId, body: schemas.ImportCommitIn,
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    result = importer.parse(db, group, body.text)
    refused = importer.refusal(db, group, result, body.create_missing_players)
    if refused:
        code, details = refused
        raise api_error(REFUSAL_STATUS[code], code, REFUSAL_MESSAGE[code].format(
            details=", ".join(details)))

    out = importer.write(db, group, result)
    db.commit()
    return out
