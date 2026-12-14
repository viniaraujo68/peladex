from fastapi import APIRouter, Depends, Query
from sqlmodel import Session as DBSession

from .. import models, pairs, player_stats, players, schemas
from ..auth import require_owner
from ..db import get_session
from .groups import load_group

router = APIRouter(prefix="/api/groups/{group_id}", tags=["stats"])


@router.get("/stats", response_model=schemas.StatsOut)
def get_stats(group_id: schemas.PathId, period: schemas.Period = Depends(),
              _: models.User = Depends(require_owner),
              db: DBSession = Depends(get_session)):
    return player_stats.compute_stats(db, load_group(db, group_id), period)


@router.get("/evolution", response_model=schemas.EvolutionOut)
def get_evolution(group_id: schemas.PathId, period: schemas.Period = Depends(),
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    return player_stats.compute_evolution(db, load_group(db, group_id), period)


@router.get("/players/{player_id}/detail", response_model=schemas.PlayerDetailOut)
def get_player_detail(group_id: schemas.PathId, player_id: schemas.PathId,
                      min_matchdays: schemas.MinMatchdays = pairs.MIN_PAIR_MATCHDAYS,
                      period: schemas.Period = Depends(),
                      _: models.User = Depends(require_owner),
                      db: DBSession = Depends(get_session)):
    detail = player_stats.compute_player_detail(
        db, load_group(db, group_id), player_id, min_matchdays, period
    )
    if detail is None:
        raise players.player_not_found()
    return detail


@router.get("/pairs", response_model=schemas.PairLeaderboard)
def get_pairs(group_id: schemas.PathId, min_matchdays: schemas.MinMatchdays = pairs.MIN_PAIR_MATCHDAYS,
              limit: int = Query(10, ge=1, le=50), period: schemas.Period = Depends(),
              _: models.User = Depends(require_owner),
              db: DBSession = Depends(get_session)):
    return pairs.compute_pair_leaderboard(
        db, load_group(db, group_id), min_matchdays, limit, period
    )


@router.get("/rivalries", response_model=schemas.RivalryBoard)
def get_rivalries(group_id: schemas.PathId, min_matchdays: schemas.MinMatchdays = pairs.MIN_PAIR_MATCHDAYS,
                  limit: int = Query(10, ge=1, le=50), period: schemas.Period = Depends(),
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    return pairs.compute_rivalries(db, load_group(db, group_id), min_matchdays, limit, period)


@router.post("/combo", response_model=schemas.ComboOut)
def post_combo(group_id: schemas.PathId, body: schemas.ComboIn,
               _: models.User = Depends(require_owner),
               db: DBSession = Depends(get_session)):
    return pairs.compute_combo(db, load_group(db, group_id), body)


@router.get("/timeline", response_model=schemas.TimelineOut)
def get_timeline(group_id: schemas.PathId, period: schemas.Period = Depends(),
                 _: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    return pairs.compute_timeline(db, load_group(db, group_id), period)
