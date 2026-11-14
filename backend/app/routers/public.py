from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlmodel import Session as DBSession
from sqlmodel import select

from .. import models, players, schemas, services
from ..config import settings
from ..db import get_session
from ..errors import api_error
from ..ratelimit import limiter

router = APIRouter(prefix="/api/public", tags=["public"])


def visible_group(db: DBSession, slug: str, token: str | None) -> models.Group:
    group = db.exec(select(models.Group).where(models.Group.slug == slug)).first()
    if not group:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pelada não encontrada")
    allowed = group.visibility == "public" or (group.share_token and token == group.share_token)
    if not allowed:
        raise api_error(status.HTTP_403_FORBIDDEN, "group_private", "Esta pelada é privada")
    return group


@router.get("/{slug}", response_model=schemas.PublicGroupOut)
@limiter.limit(settings.rate_limit_public)
def get_public_group(request: Request, slug: str, t: str | None = None,
                     date_from: date | None = None, date_to: date | None = None,
                     day_type: schemas.DayType | None = None,
                     db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    matchdays = services.active_matchdays(db, group.id)
    players_roster = services.roster(db, group, matchdays)
    names = players_roster.names
    venues = services.venue_names(db, group.id)
    in_period = [
        m for m in matchdays
        if (date_from is None or m.date >= date_from) and (date_to is None or m.date <= date_to)
    ]
    newest_first = sorted(matchdays, key=lambda m: (m.date, m.id), reverse=True)
    return schemas.PublicGroupOut(
        name=group.name,
        slug=group.slug,
        description=group.description,
        track_scorers=group.track_scorers,
        track_assists=group.track_assists,
        stats=services.compute_stats(
            db, group, day_type=day_type, matchdays=in_period, names=names
        ),
        evolution=services.compute_evolution(
            db, group, day_type=day_type, matchdays=in_period, names=names
        ),
        matchdays=[
            services.serialize_matchday(db, m, group, players_roster, venues)
            for m in newest_first
        ],
    )


@router.get("/{slug}/players/{player_id}", response_model=schemas.PlayerDetailOut)
@limiter.limit(settings.rate_limit_public)
def get_public_player(request: Request, slug: str, player_id: int, t: str | None = None,
                      min_days: int = Query(services.MIN_PAIR_DAYS, ge=1, le=50),
                      date_from: date | None = None, date_to: date | None = None,
                      day_type: schemas.DayType | None = None,
                      db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    detail = services.compute_player_detail(
        db, group, player_id, min_days, date_from, date_to, day_type
    )
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jogador não encontrado")
    return detail


@router.get("/{slug}/players/{player_id}/photo")
@limiter.limit(settings.rate_limit_photo)
def get_public_photo(request: Request, slug: str, player_id: int, t: str | None = None,
                     db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    player = db.get(models.Player, player_id)
    photo = db.get(models.PlayerPhoto, player_id) if player and player.group_id == group.id else None
    if not photo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto não encontrada")
    return players.photo_response(photo, shared=group.visibility == "public")


@router.get("/{slug}/pairs", response_model=schemas.PairLeaderboard)
@limiter.limit(settings.rate_limit_public)
def get_public_pairs(request: Request, slug: str, t: str | None = None,
                     min_days: int = Query(services.MIN_PAIR_DAYS, ge=1, le=50),
                     limit: int = Query(10, ge=1, le=50),
                     date_from: date | None = None, date_to: date | None = None,
                     day_type: schemas.DayType | None = None,
                     db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return services.compute_pair_leaderboard(
        db, group, min_days, limit, date_from, date_to, day_type
    )


@router.get("/{slug}/rivalries", response_model=schemas.RivalryBoard)
@limiter.limit(settings.rate_limit_public)
def get_public_rivalries(request: Request, slug: str, t: str | None = None,
                         min_days: int = Query(services.MIN_PAIR_DAYS, ge=1, le=50),
                         limit: int = Query(10, ge=1, le=50),
                         date_from: date | None = None, date_to: date | None = None,
                         day_type: schemas.DayType | None = None,
                         db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return services.compute_rivalries(db, group, min_days, limit, date_from, date_to, day_type)


@router.get("/{slug}/timeline", response_model=schemas.TimelineOut)
@limiter.limit(settings.rate_limit_public)
def get_public_timeline(request: Request, slug: str, t: str | None = None,
                        date_from: date | None = None, date_to: date | None = None,
                        day_type: schemas.DayType | None = None,
                        db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return services.compute_timeline(db, group, date_from, date_to, day_type)


@router.post("/{slug}/combo", response_model=schemas.ComboOut)
@limiter.limit(settings.rate_limit_public)
def post_public_combo(request: Request, slug: str, body: schemas.ComboIn,
                      t: str | None = None, db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return services.compute_combo(db, group, body)
