from datetime import date

from fastapi import APIRouter, Depends, Request, status
from sqlmodel import Session as DBSession
from sqlmodel import select

from .. import models, parser, schemas, services, writes
from ..auth import require_owner
from ..config import settings
from ..db import get_session
from ..errors import api_error
from ..ratelimit import limiter
from .groups import load_group

router = APIRouter(prefix="/api/groups/{group_id}", tags=["import"])


def _issues(result: parser.ParseResult) -> list[schemas.ImportIssueOut]:
    return [
        schemas.ImportIssueOut(line=i.line, severity=i.severity, code=i.code,
                               message=i.message, text=i.text, params=i.params)
        for i in result.issues
    ]


PREVIEW_STANDING_FIELDS = ("played", "wins", "draws", "losses", "goals_for", "goals_against",
                           "points", "goal_diff", "win_rate")


def _preview_standings(day: parser.ParsedMatchday, group: models.Group) -> list[dict]:
    tallies = services.tally_results(
        [team.name for team in day.teams],
        [(match.home_team, match.away_team, match.home_score, match.away_score)
         for match in day.matches],
        group,
    )
    return [
        {"name": row["key"], **{field: row[field] for field in PREVIEW_STANDING_FIELDS}}
        for row in services.ranked_tallies(tallies, group)
    ]


def _known_names(db: DBSession, group_id: int) -> list[str]:
    return list(db.exec(
        select(models.Player.name).where(models.Player.group_id == group_id)
    ).all())


def _existing_by_date(db: DBSession, group_id: int,
                      days: list[parser.ParsedMatchday]) -> dict[date, models.Matchday]:
    rows = db.exec(
        select(models.Matchday)
        .where(models.Matchday.group_id == group_id,
               models.Matchday.date.in_({day.date for day in days if day.date is not None}))
        .order_by(models.Matchday.id.desc())
    ).all()
    return {matchday.date: matchday for matchday in rows}


@router.post("/import/preview", response_model=schemas.ImportPreviewOut)
@limiter.limit(settings.rate_limit_import)
def preview_import(request: Request, group_id: int, body: schemas.ImportPreviewIn,
                   _: models.User = Depends(require_owner),
                   db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    result = parser.parse(body.text, _known_names(db, group_id),
                          track_scorers=group.track_scorers)
    existing = _existing_by_date(db, group_id, result.matchdays)
    matchdays = [
        schemas.ImportMatchdayPreview(
            date=day.date,
            venue=day.venue,
            mvp=day.mvp,
            notes=day.notes,
            teams=[schemas.ImportTeamPreview(name=t.name, players=t.players) for t in day.teams],
            matches=[
                schemas.ImportMatchPreview(
                    home_team=m.home_team, away_team=m.away_team,
                    home_score=m.home_score, away_score=m.away_score,
                    goals=[
                        schemas.ImportGoalPreview(player=g.player, team=g.team,
                                                  own_goal=g.own_goal, assist=g.assist)
                        for g in m.goals
                    ],
                )
                for m in day.matches
            ],
            already_exists=day.date in existing,
            standings=_preview_standings(day, group),
        )
        for day in result.matchdays
    ]
    return schemas.ImportPreviewOut(
        ok=result.ok, matchdays=matchdays, issues=_issues(result),
        new_players=result.new_players,
    )


@router.post("/import", response_model=schemas.ImportCommitOut)
@limiter.limit(settings.rate_limit_import)
def commit_import(request: Request, group_id: int, body: schemas.ImportCommitIn,
                  _: models.User = Depends(require_owner),
                  db: DBSession = Depends(get_session)):
    group = load_group(db, group_id)
    result = parser.parse(body.text, _known_names(db, group_id),
                          track_scorers=group.track_scorers)
    if not result.ok:
        raise api_error(status.HTTP_400_BAD_REQUEST, "import_invalid",
                        "O texto tem erros que precisam ser corrigidos antes de importar.")

    if result.new_players and not body.create_missing_players:
        raise api_error(status.HTTP_400_BAD_REQUEST, "unknown_players",
                        "O texto tem jogadores que ainda não existem nesta pelada.")

    existing = _existing_by_date(db, group_id, result.matchdays)
    existing_dates = [day.date for day in result.matchdays if day.date in existing]
    if existing_dates and not body.replace_existing:
        listed = ", ".join(d.isoformat() for d in existing_dates)
        raise api_error(status.HTTP_409_CONFLICT, "matchday_exists",
                        f"Já existe dia registrado em: {listed}.")

    players = {
        parser.normalize(p.name): p
        for p in db.exec(select(models.Player).where(models.Player.group_id == group_id)).all()
    }
    created_players: list[str] = []
    for name in result.new_players:
        key = parser.normalize(name)
        if key in players:
            continue
        player = models.Player(group_id=group_id, name=name)
        db.add(player)
        db.flush()
        players[key] = player
        created_players.append(name)

    venues = {
        parser.normalize(v.name): v
        for v in db.exec(select(models.Venue).where(models.Venue.group_id == group_id)).all()
    }

    created_ids: list[int] = []
    replaced = 0
    for day in result.matchdays:
        venue_id = group.default_venue_id
        if day.venue:
            key = parser.normalize(day.venue)
            venue = venues.get(key)
            if venue is None:
                venue = models.Venue(group_id=group_id, name=day.venue)
                db.add(venue)
                db.flush()
                venues[key] = venue
            venue_id = venue.id

        mvp_id = None
        if day.mvp:
            mvp = players.get(parser.normalize(day.mvp))
            mvp_id = mvp.id if mvp else None

        team_index = {team.name: index for index, team in enumerate(day.teams)}
        payload = schemas.MatchdayCreate(
            date=day.date,
            venue_id=venue_id,
            mvp_player_id=mvp_id,
            notes=day.notes,
            teams=[
                schemas.TeamIn(
                    name=team.name,
                    player_ids=[players[parser.normalize(n)].id for n in team.players],
                )
                for team in day.teams
            ],
            matches=[
                schemas.MatchIn(
                    home_team_index=team_index[match.home_team],
                    away_team_index=team_index[match.away_team],
                    home_score=match.home_score,
                    away_score=match.away_score,
                    goals=[
                        schemas.GoalIn(
                            player_id=players[parser.normalize(g.player)].id,
                            own_goal=g.own_goal,
                            assist_player_id=(
                                players[parser.normalize(g.assist)].id if g.assist else None
                            ),
                        )
                        for g in match.goals
                    ],
                )
                for match in day.matches
            ],
        )
        writes.validate_payload(db, group_id, payload)

        matchday = existing.get(day.date)
        if matchday is not None:
            writes.clear_children(db, matchday.id)
            db.expire(matchday)
            writes.apply_payload(db, matchday, payload)
            replaced += 1
        else:
            matchday = models.Matchday(group_id=group_id, date=day.date)
            writes.apply_payload(db, matchday, payload)
            existing[day.date] = matchday
        created_ids.append(matchday.id)

    db.commit()
    return schemas.ImportCommitOut(
        created_matchday_ids=created_ids, replaced=replaced,
        created_players=created_players, issues=_issues(result),
    )
