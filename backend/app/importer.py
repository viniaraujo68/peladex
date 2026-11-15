from collections.abc import Iterable
from datetime import date
from typing import Any

from sqlmodel import Session as DBSession
from sqlmodel import select

from . import models, parser, schemas, standings, writes

PREVIEW_STANDING_FIELDS = ("played", "wins", "draws", "losses", "goals_for", "goals_against",
                           "points", "goal_diff", "win_rate")


def parse(db: DBSession, group: models.Group, text: str) -> parser.ParseResult:
    known = db.exec(select(models.Player.name).where(models.Player.group_id == group.id)).all()
    return parser.parse(text, list(known), track_scorers=group.track_scorers)


def existing_by_date(db: DBSession, group_id: int,
                     days: list[parser.ParsedMatchday]) -> dict[date, models.Matchday]:
    rows = db.exec(
        select(models.Matchday)
        .where(models.Matchday.group_id == group_id,
               models.Matchday.date.in_({day.date for day in days if day.date is not None}))
        .order_by(models.Matchday.id.desc())
    ).all()
    return {matchday.date: matchday for matchday in rows}


def _issues(result: parser.ParseResult) -> list[schemas.ImportIssueOut]:
    return [
        schemas.ImportIssueOut(line=i.line, severity=i.severity, code=i.code,
                               message=i.message, text=i.text, params=i.params)
        for i in result.issues
    ]


def _preview_standings(day: parser.ParsedMatchday, group: models.Group) -> list[dict]:
    tallies = standings.tally_results(
        [team.name for team in day.teams],
        [(match.home_team, match.away_team, match.home_score, match.away_score)
         for match in day.matches],
        group,
    )
    return [
        {"name": row.key, **{field: getattr(row, field) for field in PREVIEW_STANDING_FIELDS}}
        for row in standings.ranked_tallies(tallies, group)
    ]


def preview(db: DBSession, group: models.Group,
            result: parser.ParseResult) -> schemas.ImportPreviewOut:
    existing = existing_by_date(db, group.id, result.matchdays)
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


def _create_missing(db: DBSession, model: type[models.Player] | type[models.Venue],
                    group_id: int, names: Iterable[str]) -> tuple[dict[str, Any], list[str]]:
    rows = {
        parser.normalize(row.name): row
        for row in db.exec(select(model).where(model.group_id == group_id)).all()
    }
    created: list[str] = []
    for name in names:
        key = parser.normalize(name)
        if key in rows:
            continue
        row = model(group_id=group_id, name=name)
        db.add(row)
        db.flush()
        rows[key] = row
        created.append(name)
    return rows, created


def build_payload(day: parser.ParsedMatchday, group: models.Group,
                  players: dict[str, models.Player],
                  venues: dict[str, models.Venue]) -> schemas.MatchdayCreate:
    def player_id(name: str) -> int:
        return players[parser.normalize(name)].id

    mvp = players.get(parser.normalize(day.mvp)) if day.mvp else None
    team_index = {team.name: index for index, team in enumerate(day.teams)}
    return schemas.MatchdayCreate(
        date=day.date,
        venue_id=venues[parser.normalize(day.venue)].id if day.venue else group.default_venue_id,
        mvp_player_id=mvp.id if mvp else None,
        notes=day.notes,
        teams=[
            schemas.TeamIn(name=team.name, player_ids=[player_id(n) for n in team.players])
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
                        player_id=player_id(g.player),
                        own_goal=g.own_goal,
                        assist_player_id=player_id(g.assist) if g.assist else None,
                    )
                    for g in match.goals
                ],
            )
            for match in day.matches
        ],
    )


def write(db: DBSession, group: models.Group, result: parser.ParseResult,
          existing: dict[date, models.Matchday]) -> schemas.ImportCommitOut:
    players, created_players = _create_missing(db, models.Player, group.id, result.new_players)
    venues, _ = _create_missing(db, models.Venue, group.id,
                                [day.venue for day in result.matchdays if day.venue])
    created_ids: list[int] = []
    replaced = 0
    for day in result.matchdays:
        payload = build_payload(day, group, players, venues)
        writes.validate_payload(db, group.id, payload)
        matchday = existing.get(day.date)
        if matchday is not None:
            writes.clear_children(db, matchday.id)
            db.expire(matchday)
            writes.apply_payload(db, matchday, payload)
            replaced += 1
        else:
            matchday = models.Matchday(group_id=group.id, date=day.date)
            writes.apply_payload(db, matchday, payload)
            existing[day.date] = matchday
        created_ids.append(matchday.id)
    return schemas.ImportCommitOut(
        created_matchday_ids=created_ids, replaced=replaced,
        created_players=created_players, issues=_issues(result),
    )
