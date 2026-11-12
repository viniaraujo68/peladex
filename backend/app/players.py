from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from fastapi import status
from sqlalchemy import delete
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import models, schemas
from .errors import api_error


def age_on(birth_date: date | None, today: date) -> int | None:
    if birth_date is None:
        return None
    before_birthday = (today.month, today.day) < (birth_date.month, birth_date.day)
    return today.year - birth_date.year - before_birthday


def position_codes(db: DBSession) -> list[str]:
    return list(db.exec(select(models.Position.code).order_by(models.Position.sort_index)).all())


def positions_by_player(db: DBSession, player_ids: Iterable[int]) -> dict[int, list[str]]:
    rows = db.exec(
        select(models.PlayerPosition.player_id, models.Position.code)
        .join(models.Position, models.Position.id == models.PlayerPosition.position_id)
        .where(models.PlayerPosition.player_id.in_(list(player_ids)))
        .order_by(models.PlayerPosition.player_id, models.PlayerPosition.rank)
    ).all()
    result: dict[int, list[str]] = defaultdict(list)
    for player_id, code in rows:
        result[player_id].append(code)
    return result


def set_positions(db: DBSession, player_id: int, codes: list[str]) -> None:
    ids = dict(db.exec(select(models.Position.code, models.Position.id)).all())
    unknown = [code for code in codes if code not in ids]
    if unknown:
        raise api_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown_position",
                        f"Posição desconhecida: {', '.join(unknown)}")
    db.execute(delete(models.PlayerPosition).where(models.PlayerPosition.player_id == player_id))
    db.flush()
    for rank, code in enumerate(codes, start=1):
        db.add(models.PlayerPosition(player_id=player_id, position_id=ids[code], rank=rank))


def delete_profiles(db: DBSession, player_ids) -> None:
    db.execute(delete(models.PlayerPosition).where(models.PlayerPosition.player_id.in_(player_ids)),
               execution_options={"synchronize_session": False})


def player_out(player: models.Player, positions: list[str], today: date) -> schemas.PlayerOut:
    return schemas.PlayerOut(
        id=player.id,
        name=player.name,
        active=player.active,
        birth_date=player.birth_date,
        age=age_on(player.birth_date, today),
        positions=positions,
    )
