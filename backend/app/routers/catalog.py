from datetime import date

from fastapi import APIRouter, Depends, status
from sqlmodel import Session as DBSession
from sqlmodel import select

from .. import models, players, schemas
from ..auth import require_owner
from ..db import get_session
from ..errors import api_error

router = APIRouter(prefix="/api/groups/{group_id}", tags=["catalog"])


@router.get("/players", response_model=list[schemas.PlayerOut])
def list_players(group_id: schemas.PathId, _: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    rows = db.exec(
        select(models.Player)
        .where(models.Player.group_id == group_id)
        .order_by(models.Player.name)
    ).all()
    ids = [p.id for p in rows]
    positions = players.positions_by_player(db, ids)
    photos = players.photo_versions(db, ids)
    today = date.today()
    return [players.player_out(p, positions.get(p.id, []), photos.get(p.id), today) for p in rows]


@router.get("/positions", response_model=list[schemas.PositionOut])
def list_positions(group_id: schemas.PathId, _: models.User = Depends(require_owner),
                   db: DBSession = Depends(get_session)):
    return players.positions(db)


@router.post("/players", response_model=schemas.PlayerOut, status_code=201)
def create_player(group_id: schemas.PathId, body: schemas.PlayerCreate,
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    exists = db.exec(
        select(models.Player).where(
            models.Player.group_id == group_id, models.Player.name == body.name
        )
    ).first()
    if exists:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "player_exists",
            "This group already has a player with that name.",
        )
    player = models.Player(group_id=group_id, name=body.name)
    db.add(player)
    db.commit()
    db.refresh(player)
    return players.player_out(player, [], None, date.today())


@router.patch("/players/{player_id}", response_model=schemas.PlayerOut)
def update_player(group_id: schemas.PathId, player_id: schemas.PathId, body: schemas.PlayerUpdate,
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    player = _group_player(db, group_id, player_id)
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in data:
        taken = db.exec(
            select(models.Player).where(
                models.Player.group_id == group_id,
                models.Player.name == data["name"],
                models.Player.id != player_id,
            )
        ).first()
        if taken:
            raise api_error(
                status.HTTP_409_CONFLICT,
                "player_exists",
                "This group already has a player with that name.",
            )
        player.name = data["name"]
    if "active" in data:
        player.active = data["active"]
    if "birth_date" in body.model_fields_set:
        player.birth_date = body.birth_date
    if body.positions is not None:
        players.set_positions(db, player_id, body.positions)
    db.add(player)
    db.commit()
    db.refresh(player)
    return _player_out(db, player)


def _player_out(db: DBSession, player: models.Player) -> schemas.PlayerOut:
    positions = players.positions_by_player(db, [player.id]).get(player.id, [])
    photo = players.photo_versions(db, [player.id]).get(player.id)
    return players.player_out(player, positions, photo, date.today())


def _group_player(db: DBSession, group_id: int, player_id: int) -> models.Player:
    player = db.get(models.Player, player_id)
    if not player or player.group_id != group_id:
        raise players.player_not_found()
    return player


@router.put("/players/{player_id}/photo", response_model=schemas.PlayerOut)
def upload_photo(group_id: schemas.PathId, player_id: schemas.PathId,
                 _: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session),
                 photo: tuple[bytes, str] = Depends(players.read_photo)):
    player = _group_player(db, group_id, player_id)
    content, content_type = photo
    players.save_photo(db, player_id, content, content_type)
    db.commit()
    return _player_out(db, player)


@router.delete("/players/{player_id}/photo", response_model=schemas.PlayerOut)
def delete_photo(group_id: schemas.PathId, player_id: schemas.PathId, _: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    player = _group_player(db, group_id, player_id)
    photo = db.get(models.PlayerPhoto, player_id)
    if photo:
        db.delete(photo)
        db.commit()
    return _player_out(db, player)


@router.get("/players/{player_id}/photo")
def get_photo(group_id: schemas.PathId, player_id: schemas.PathId, _: models.User = Depends(require_owner),
              db: DBSession = Depends(get_session)):
    _group_player(db, group_id, player_id)
    photo = db.get(models.PlayerPhoto, player_id)
    if not photo:
        raise players.photo_not_found()
    return players.photo_response(photo, shared=False)


@router.delete("/players/{player_id}", status_code=204)
def delete_player(group_id: schemas.PathId, player_id: schemas.PathId, _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    player = _group_player(db, group_id, player_id)
    has_history = db.exec(
        select(models.TeamMember).where(models.TeamMember.player_id == player_id)
    ).first() or db.exec(
        select(models.LineupChange).where(models.LineupChange.player_id == player_id)
    ).first()
    if has_history:
        player.active = False
        db.add(player)
    else:
        players.delete_profiles(db, [player_id])
        db.delete(player)
    db.commit()


def _venue_in_use(db: DBSession, venue_id: int) -> bool:
    return db.exec(
        select(models.Matchday).where(models.Matchday.venue_id == venue_id)
    ).first() is not None


@router.get("/venues", response_model=list[schemas.NamedOut])
def list_venues(group_id: schemas.PathId, _: models.User = Depends(require_owner),
                db: DBSession = Depends(get_session)):
    rows = db.exec(
        select(models.Venue)
        .where(models.Venue.group_id == group_id)
        .order_by(models.Venue.name)
    ).all()
    return [schemas.NamedOut(id=v.id, name=v.name) for v in rows]


@router.post("/venues", response_model=schemas.NamedOut, status_code=201)
def create_venue(group_id: schemas.PathId, body: schemas.NamedCreate,
                 _: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    venues = db.exec(select(models.Venue).where(models.Venue.group_id == group_id)).all()
    if any(venue.name.casefold() == body.name.casefold() for venue in venues):
        raise api_error(
            status.HTTP_409_CONFLICT,
            "venue_exists",
            "This group already has a venue with that name.",
        )
    venue = models.Venue(group_id=group_id, name=body.name)
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return schemas.NamedOut(id=venue.id, name=venue.name)


@router.delete("/venues/{venue_id}", status_code=204)
def delete_venue(group_id: schemas.PathId, venue_id: schemas.PathId, _: models.User = Depends(require_owner),
                 db: DBSession = Depends(get_session)):
    venue = db.get(models.Venue, venue_id)
    if not venue or venue.group_id != group_id:
        raise api_error(status.HTTP_404_NOT_FOUND, "venue_not_found", "Venue not found.")
    if _venue_in_use(db, venue_id):
        raise api_error(
            status.HTTP_409_CONFLICT,
            "venue_in_use",
            "Recorded matchdays use this venue, so it cannot be deleted.",
        )
    group = db.get(models.Group, group_id)
    if group and group.default_venue_id == venue_id:
        group.default_venue_id = None
        db.add(group)
    db.delete(venue)
    db.commit()
