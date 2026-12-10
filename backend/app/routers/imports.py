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


@router.post("/import/preview", response_model=schemas.ImportPreviewOut)
@limiter.limit(settings.rate_limit_import)
def preview_import(request: Request, group_id: int, body: schemas.ImportPreviewIn,
                   _: models.User = Depends(require_owner),
                   db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    return importer.preview(db, group, importer.parse(db, group, body.text))


@router.post("/import", response_model=schemas.ImportCommitOut)
@limiter.limit(settings.rate_limit_import)
def commit_import(request: Request, group_id: int, body: schemas.ImportCommitIn,
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    result = importer.parse(db, group, body.text)
    if not result.ok:
        raise api_error(status.HTTP_400_BAD_REQUEST, "import_invalid",
                        "O texto tem erros que precisam ser corrigidos antes de importar.")

    if result.new_players and not body.create_missing_players:
        raise api_error(status.HTTP_400_BAD_REQUEST, "unknown_players",
                        "O texto tem jogadores que ainda não existem nesta pelada.")

    taken = importer.taken_flags(db, group_id, result.matchdays)
    taken_dates = sorted({day.date for day, exists in zip(result.matchdays, taken) if exists})
    if taken_dates:
        listed = ", ".join(d.isoformat() for d in taken_dates)
        raise api_error(status.HTTP_409_CONFLICT, "matchday_exists",
                        f"Já existe dia registrado em: {listed}.")

    out = importer.write(db, group, result)
    db.commit()
    return out
