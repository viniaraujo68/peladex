from fastapi import APIRouter, Depends, Query, Request, status
from sqlmodel import Session as DBSession
from sqlmodel import select

from .. import matchday_view, models, pairs, player_stats, players, schemas
from ..config import settings
from ..db import get_session
from ..errors import api_error
from ..ratelimit import limiter

router = APIRouter(prefix="/api/public", tags=["public"])


def visible_group(db: DBSession, slug: str, token: str | None) -> models.Group:
    group = db.exec(select(models.Group).where(models.Group.slug == slug)).first()
    if not group or not group.readable_with(token):
        raise api_error(
            status.HTTP_404_NOT_FOUND,
            "group_unavailable",
            "Group not found, or private and opened without a valid link.",
        )
    return group


@router.get("/{slug}", response_model=schemas.PublicGroupOut)
@limiter.limit(settings.rate_limit_public)
def get_public_group(
    request: Request,
    slug: str,
    t: str | None = None,
    period: schemas.Period = Depends(),
    query: schemas.MatchdayQuery = Depends(matchday_view.page_query),
    db: DBSession = Depends(get_session),
):
    group = visible_group(db, slug, t)
    matchdays = player_stats.active_matchdays(db, group.id)
    players_roster = matchday_view.roster(db, group, matchdays)
    names = players_roster.names
    venues = matchday_view.venue_names(db, group.id)
    present = set().union(*map(matchday_view.present_player_ids, matchdays))
    used_venues = {matchday.venue_id for matchday in matchdays}
    return schemas.PublicGroupOut(
        name=group.name,
        slug=group.slug,
        description=group.description,
        stats=player_stats.compute_stats(db, group, period, matchdays=matchdays, names=names),
        evolution=player_stats.compute_evolution(
            db,
            group,
            period,
            matchdays=matchdays,
            names=names,
        ),
        matchdays=matchday_view.matchday_page(
            db,
            group,
            matchdays,
            players_roster,
            venues,
            query,
        ),
        players=[
            schemas.PublicPlayerOut(
                id=player_id,
                name=names.get(player_id, "?"),
                photo_version=players_roster.photos.get(player_id),
            )
            for player_id in sorted(present, key=lambda player_id: names.get(player_id, ""))
        ],
        venues=[
            schemas.NamedOut(id=venue_id, name=name)
            for venue_id, name in sorted(venues.items(), key=lambda item: item[1])
            if venue_id in used_venues
        ],
    )


@router.get("/{slug}/matchdays", response_model=schemas.MatchdayPage)
@limiter.limit(settings.rate_limit_public)
def get_public_matchdays(
    request: Request,
    slug: str,
    t: str | None = None,
    query: schemas.MatchdayQuery = Depends(matchday_view.page_query),
    db: DBSession = Depends(get_session),
):
    group = visible_group(db, slug, t)
    matchdays = player_stats.active_matchdays(db, group.id)
    players_roster = matchday_view.roster(db, group, matchdays)
    venues = matchday_view.venue_names(db, group.id)
    return matchday_view.matchday_page(db, group, matchdays, players_roster, venues, query)


@router.get("/{slug}/stats", response_model=schemas.PublicStatsOut)
@limiter.limit(settings.rate_limit_public)
def get_public_stats(
    request: Request,
    slug: str,
    t: str | None = None,
    period: schemas.Period = Depends(),
    db: DBSession = Depends(get_session),
):
    group = visible_group(db, slug, t)
    matchdays = player_stats.active_matchdays(db, group.id, period.date_from, period.date_to)
    names = player_stats.player_names(db, group.id)
    return schemas.PublicStatsOut(
        stats=player_stats.compute_stats(db, group, period, matchdays=matchdays, names=names),
        evolution=player_stats.compute_evolution(
            db,
            group,
            period,
            matchdays=matchdays,
            names=names,
        ),
    )


@router.get("/{slug}/players/{player_id}", response_model=schemas.PlayerDetailOut)
@limiter.limit(settings.rate_limit_public)
def get_public_player(request: Request, slug: str, player_id: schemas.PathId, t: str | None = None,
                      min_matchdays: schemas.MinMatchdays = pairs.MIN_PAIR_MATCHDAYS,
                      period: schemas.Period = Depends(),
                      db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    detail = player_stats.compute_player_detail(db, group, player_id, min_matchdays, period)
    if detail is None:
        raise players.player_not_found()
    return detail


@router.get("/{slug}/players/{player_id}/photo")
@limiter.limit(settings.rate_limit_photo)
def get_public_photo(request: Request, slug: str, player_id: schemas.PathId, t: str | None = None,
                     db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    player = db.get(models.Player, player_id)
    photo = db.get(models.PlayerPhoto, player_id) if player and player.group_id == group.id else None
    if not photo:
        raise players.photo_not_found()
    return players.photo_response(photo, shared=group.visibility == "public")


@router.get("/{slug}/pairs", response_model=schemas.PairLeaderboard)
@limiter.limit(settings.rate_limit_public)
def get_public_pairs(request: Request, slug: str, t: str | None = None,
                     min_matchdays: schemas.MinMatchdays = pairs.MIN_PAIR_MATCHDAYS,
                     limit: int = Query(10, ge=1, le=50), period: schemas.Period = Depends(),
                     db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return pairs.compute_pair_leaderboard(db, group, min_matchdays, limit, period)


@router.get("/{slug}/rivalries", response_model=schemas.RivalryBoard)
@limiter.limit(settings.rate_limit_public)
def get_public_rivalries(request: Request, slug: str, t: str | None = None,
                         min_matchdays: schemas.MinMatchdays = pairs.MIN_PAIR_MATCHDAYS,
                         limit: int = Query(10, ge=1, le=50), period: schemas.Period = Depends(),
                         db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return pairs.compute_rivalries(db, group, min_matchdays, limit, period)


@router.get("/{slug}/timeline", response_model=schemas.TimelineOut)
@limiter.limit(settings.rate_limit_public)
def get_public_timeline(request: Request, slug: str, t: str | None = None,
                        period: schemas.Period = Depends(),
                        db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return pairs.compute_timeline(db, group, period)


@router.post("/{slug}/combo", response_model=schemas.ComboOut)
@limiter.limit(settings.rate_limit_public)
def post_public_combo(request: Request, slug: str, body: schemas.ComboIn,
                      t: str | None = None, db: DBSession = Depends(get_session)):
    group = visible_group(db, slug, t)
    return pairs.compute_combo(db, group, body)
