from fastapi import APIRouter, Depends, status
from sqlmodel import Session as DBSession
from sqlmodel import select

from .. import matchday_view, models, player_stats, schemas, writes
from ..auth import require_owner
from ..db import get_session
from ..errors import api_error
from .groups import load_group

router = APIRouter(prefix="/api/groups/{group_id}", tags=["matchdays"])


def get_matchday(db: DBSession, group_id: int, matchday_id: int) -> models.Matchday:
    matchday = db.get(models.Matchday, matchday_id)
    if not matchday or matchday.group_id != group_id:
        raise api_error(status.HTTP_404_NOT_FOUND, "matchday_not_found", "Matchday not found.")
    return matchday


@router.get("/matchdays", response_model=schemas.MatchdayPage)
def list_matchdays(
    group_id: schemas.PathId,
    query: schemas.MatchdayQuery = Depends(matchday_view.page_query),
    _: models.User = Depends(require_owner),
    db: DBSession = Depends(get_session),
):
    group = load_group(db, group_id)
    matchdays = player_stats.active_matchdays(db, group_id)
    players_roster = matchday_view.roster(db, group, matchdays)
    venues = matchday_view.venue_names(db, group_id)
    return matchday_view.matchday_page(db, group, matchdays, players_roster, venues, query)


@router.get("/matchdays/dates", response_model=list[schemas.MatchdayDateOut])
def list_matchday_dates(
    group_id: schemas.PathId,
    _: models.User = Depends(require_owner),
    db: DBSession = Depends(get_session),
):
    rows = db.exec(
        select(models.Matchday.id, models.Matchday.date)
        .where(models.Matchday.group_id == group_id)
        .order_by(models.Matchday.date.desc(), models.Matchday.id.desc())
    ).all()
    return [schemas.MatchdayDateOut(id=matchday_id, date=day) for matchday_id, day in rows]


@router.post("/matchdays", response_model=schemas.MatchdayOut, status_code=201)
def create_matchday(group_id: schemas.PathId, body: schemas.MatchdayCreate,
                    _: models.User = Depends(require_owner),
                    db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    writes.validate_payload(db, group_id, body)
    writes.ensure_date_free(db, group_id, body.date)
    matchday = models.Matchday(
        group_id=group_id,
        date=body.date,
        tracking_level=group.default_tracking_level,
    )
    writes.apply_payload(db, matchday, body)
    db.commit()
    db.refresh(matchday)
    return matchday_view.serialize_matchday(db, matchday, group)


@router.get("/matchdays/{matchday_id}", response_model=schemas.MatchdayOut)
def read_matchday(group_id: schemas.PathId, matchday_id: schemas.PathId, _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    return matchday_view.serialize_matchday(db, get_matchday(db, group_id, matchday_id), group)


@router.put("/matchdays/{matchday_id}", response_model=schemas.MatchdayOut)
def update_matchday(group_id: schemas.PathId, matchday_id: schemas.PathId, body: schemas.MatchdayCreate,
                    _: models.User = Depends(require_owner),
                    db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    matchday = get_matchday(db, group_id, matchday_id)
    writes.validate_payload(db, group_id, body)
    writes.ensure_date_free(db, group_id, body.date, matchday.id)
    writes.clear_children(db, matchday.id)
    db.expire(matchday)
    writes.apply_payload(db, matchday, body)
    db.commit()
    db.refresh(matchday)
    return matchday_view.serialize_matchday(db, matchday, group)


@router.delete("/matchdays/{matchday_id}", status_code=204)
def delete_matchday(group_id: schemas.PathId, matchday_id: schemas.PathId, _: models.User = Depends(require_owner),
                    db: DBSession = Depends(get_session)):
    matchday = get_matchday(db, group_id, matchday_id)
    writes.clear_children(db, matchday.id)
    db.delete(matchday)
    db.commit()
