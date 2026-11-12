import base64
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime

from fastapi import Response, status
from sqlalchemy import delete
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import models, schemas
from .errors import api_error

MAX_PHOTO_BYTES = 200 * 1024
MAX_PHOTO_BASE64 = (MAX_PHOTO_BYTES + 2) // 3 * 4
PHOTO_MAX_AGE = 365 * 24 * 60 * 60


def age_on(birth_date: date | None, today: date) -> int | None:
    if birth_date is None:
        return None
    before_birthday = (today.month, today.day) < (birth_date.month, birth_date.day)
    return today.year - birth_date.year - before_birthday


def positions(db: DBSession) -> list[schemas.PositionOut]:
    rows = db.exec(select(models.Position).order_by(models.Position.sort_index)).all()
    return [schemas.PositionOut(code=row.code, line=row.line) for row in rows]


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
    opts = {"synchronize_session": False}
    db.execute(delete(models.PlayerPosition).where(models.PlayerPosition.player_id.in_(player_ids)),
               execution_options=opts)
    db.execute(delete(models.PlayerPhoto).where(models.PlayerPhoto.player_id.in_(player_ids)),
               execution_options=opts)


def sniff_image_type(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def decode_photo(encoded: str) -> tuple[bytes, str]:
    too_large = api_error(status.HTTP_413_CONTENT_TOO_LARGE, "photo_too_large",
                          "A foto passa de 200 KB")
    if len(encoded) > MAX_PHOTO_BASE64:
        raise too_large
    try:
        content = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise api_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_photo",
                        "A foto não veio em base64") from None
    if len(content) > MAX_PHOTO_BYTES:
        raise too_large
    content_type = sniff_image_type(content)
    if content_type is None:
        raise api_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "unsupported_photo_type",
                        "A foto precisa ser JPEG, PNG ou WebP")
    return content, content_type


def save_photo(db: DBSession, player_id: int, content: bytes, content_type: str) -> None:
    photo = db.get(models.PlayerPhoto, player_id)
    if photo is None:
        photo = models.PlayerPhoto(player_id=player_id, content=content, content_type=content_type)
    else:
        photo.content = content
        photo.content_type = content_type
        photo.updated_at = models.utcnow()
    db.add(photo)


def photo_version(updated_at: datetime) -> str:
    return updated_at.strftime("%Y%m%d%H%M%S%f")


def photo_versions(db: DBSession, player_ids: Iterable[int]) -> dict[int, str]:
    rows = db.exec(
        select(models.PlayerPhoto.player_id, models.PlayerPhoto.updated_at)
        .where(models.PlayerPhoto.player_id.in_(list(player_ids)))
    ).all()
    return {player_id: photo_version(updated_at) for player_id, updated_at in rows}


def photo_response(photo: models.PlayerPhoto, shared: bool) -> Response:
    scope = "public" if shared else "private"
    return Response(
        content=photo.content,
        media_type=photo.content_type,
        headers={
            "Cache-Control": f"{scope}, max-age={PHOTO_MAX_AGE}, immutable",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


def player_out(player: models.Player, positions: list[str], photo: str | None,
               today: date) -> schemas.PlayerOut:
    return schemas.PlayerOut(
        id=player.id,
        name=player.name,
        active=player.active,
        birth_date=player.birth_date,
        age=age_on(player.birth_date, today),
        positions=positions,
        photo_version=photo,
    )
