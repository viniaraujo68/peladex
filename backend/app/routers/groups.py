import re
from collections.abc import Iterable

from fastapi import APIRouter, Depends, status
from sqlalchemy import delete as sa_delete
from sqlmodel import Session as DBSession
from sqlmodel import func, select

from .. import matchday_view, models, parser, players, schemas
from ..auth import get_current_user, require_owner
from ..db import get_session
from ..errors import api_error
from ..security import new_token

router = APIRouter(prefix="/api/groups", tags=["groups"])


def unique_slug(db: DBSession, name: str, group_id: int | None = None) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", parser.normalize(name)).strip("-") or "pelada"
    slug = base
    i = 2
    while True:
        taken = db.exec(select(models.Group).where(models.Group.slug == slug)).first()
        if not taken or taken.id == group_id:
            return slug
        slug = f"{base}-{i}"
        i += 1


def group_counts(db: DBSession, group_ids: Iterable[int]) -> tuple[dict[int, int], dict[int, int]]:
    ids = list(group_ids)
    if not ids:
        return {}, {}
    matchdays = dict(
        db.exec(
            select(models.Matchday.group_id, func.count(models.Matchday.id))
            .where(models.Matchday.group_id.in_(ids))
            .group_by(models.Matchday.group_id)
        ).all()
    )
    players = dict(
        db.exec(
            select(models.Player.group_id, func.count(models.Player.id))
            .where(models.Player.group_id.in_(ids), models.Player.active == True)  # noqa: E712
            .group_by(models.Player.group_id)
        ).all()
    )
    return matchdays, players


def rotate_share_token(db: DBSession, group: models.Group) -> str:
    group.share_token = new_token(24)
    db.add(group)
    db.commit()
    db.refresh(group)
    return group.share_token


def _out(g: models.Group, matchday_counts: dict[int, int],
         player_counts: dict[int, int],
         venue_names: dict[int, str] | None = None) -> schemas.GroupOut:
    venue_names = venue_names or {}
    return schemas.GroupOut(
        id=g.id, name=g.name, slug=g.slug, description=g.description,
        visibility=g.visibility, share_token=g.share_token,
        win_points=g.win_points, draw_points=g.draw_points, loss_points=g.loss_points,
        track_scorers=g.track_scorers, track_assists=g.track_assists,
        standings_order=g.standings_order,
        outfield_players=g.outfield_players,
        default_venue_id=g.default_venue_id,
        default_venue_name=venue_names.get(g.default_venue_id) if g.default_venue_id else None,
        matchday_count=matchday_counts.get(g.id, 0),
        player_count=player_counts.get(g.id, 0),
    )


def _to_out(db: DBSession, g: models.Group) -> schemas.GroupOut:
    counts = group_counts(db, [g.id])
    return _out(g, counts[0], counts[1], matchday_view.venue_names(db, g.id))


def _check_name_free(db: DBSession, owner_id: int, name: str, group_id: int | None = None) -> None:
    owned = db.exec(select(models.Group).where(models.Group.owner_id == owner_id)).all()
    if any(g.name.casefold() == name.casefold() and g.id != group_id for g in owned):
        raise api_error(
            status.HTTP_409_CONFLICT,
            "name_taken",
            "You already have a group with that name.",
        )


def _check_points(win: int, draw: int, loss: int) -> None:
    if not (win > 0 and win > loss and win >= draw >= loss):
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "invalid_points",
            "Points need win > 0, win > loss and win >= draw >= loss.",
        )


def _default_venue_names(db: DBSession, groups: Iterable[models.Group]) -> dict[int, str]:
    ids = [g.default_venue_id for g in groups if g.default_venue_id is not None]
    if not ids:
        return {}
    return dict(db.exec(
        select(models.Venue.id, models.Venue.name).where(models.Venue.id.in_(ids))
    ).all())


def load_group(db: DBSession, group_id: int) -> models.Group:
    group = db.get(models.Group, group_id)
    if not group:
        raise api_error(status.HTTP_404_NOT_FOUND, "group_not_found", "Group not found.")
    return group


@router.get("", response_model=list[schemas.GroupOut])
def list_my_groups(user: models.User = Depends(get_current_user),
                   db: DBSession = Depends(get_session)):
    groups = db.exec(select(models.Group).where(models.Group.owner_id == user.id)).all()
    matchday_counts, player_counts = group_counts(db, [g.id for g in groups])
    venue_names = _default_venue_names(db, groups)
    return [_out(g, matchday_counts, player_counts, venue_names) for g in groups]


@router.post("", response_model=schemas.GroupOut, status_code=201)
def create_group(body: schemas.GroupCreate, user: models.User = Depends(get_current_user),
                 db: DBSession = Depends(get_session)):
    _check_name_free(db, user.id, body.name)
    group = models.Group(
        owner_id=user.id,
        name=body.name, slug=unique_slug(db, body.name),
        description=body.description,
        visibility=body.visibility if body.visibility in ("private", "public") else "private",
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return _to_out(db, group)


@router.get("/{group_id}", response_model=schemas.GroupOut)
def get_group(group_id: schemas.PathId, user: models.User = Depends(require_owner),
              db: DBSession = Depends(get_session)):
    return _to_out(db, load_group(db, group_id))


@router.patch("/{group_id}", response_model=schemas.GroupOut)
def update_group(group_id: schemas.PathId, body: schemas.GroupUpdate,
                 user: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    data = body.model_dump(exclude_unset=True)
    if "visibility" in data and data["visibility"] not in ("private", "public"):
        data.pop("visibility")
    if "default_venue_id" in data and data["default_venue_id"] is not None:
        venue = db.get(models.Venue, data["default_venue_id"])
        if not venue or venue.group_id != group_id:
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "venue_in_other_group",
                "The venue belongs to another group.",
            )
    for key in [k for k, v in data.items() if v is None and k != "default_venue_id"]:
        data.pop(key)
    if "name" in data:
        _check_name_free(db, user.id, data["name"], group_id)
    _check_points(
        data.get("win_points", group.win_points),
        data.get("draw_points", group.draw_points),
        data.get("loss_points", group.loss_points),
    )
    for key, value in data.items():
        setattr(group, key, value)
    if "name" in data:
        group.slug = unique_slug(db, group.name, group.id)
    db.add(group)
    db.commit()
    db.refresh(group)
    return _to_out(db, group)


@router.delete("/{group_id}", status_code=204)
def delete_group(group_id: schemas.PathId, user: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    if group.default_venue_id is not None:
        group.default_venue_id = None
        db.add(group)
        db.flush()
    matchday_ids = select(models.Matchday.id).where(models.Matchday.group_id == group_id)
    team_ids = select(models.Team.id).where(models.Team.matchday_id.in_(matchday_ids))
    match_ids = select(models.Match.id).where(models.Match.matchday_id.in_(matchday_ids))
    opts = {"synchronize_session": False}
    db.execute(sa_delete(models.Goal).where(models.Goal.match_id.in_(match_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.LineupChange).where(models.LineupChange.match_id.in_(match_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.Match).where(models.Match.matchday_id.in_(matchday_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.TeamMember).where(models.TeamMember.team_id.in_(team_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.Team).where(models.Team.matchday_id.in_(matchday_ids)),
               execution_options=opts)
    db.execute(sa_delete(models.Matchday).where(models.Matchday.group_id == group_id),
               execution_options=opts)
    players.delete_profiles(
        db, select(models.Player.id).where(models.Player.group_id == group_id)
    )
    db.execute(sa_delete(models.Player).where(models.Player.group_id == group_id),
               execution_options=opts)
    db.execute(sa_delete(models.Venue).where(models.Venue.group_id == group_id),
               execution_options=opts)
    db.execute(sa_delete(models.Group).where(models.Group.id == group_id),
               execution_options=opts)
    db.commit()


@router.post("/{group_id}/rotate-share-token", response_model=schemas.GroupOut)
def rotate_token(group_id: schemas.PathId, user: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    rotate_share_token(db, group)
    return _to_out(db, group)
