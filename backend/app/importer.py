from collections.abc import Iterable
from itertools import count
from typing import Any

from pydantic import ValidationError
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import models, parser, schemas, standings, writes
from .matchday_view import roster, serialize_matchday

PREVIEW_STANDING_FIELDS = ("played", "wins", "draws", "losses", "goals_for", "goals_against",
                           "points", "goal_diff", "win_rate")


def parse(db: DBSession, group: models.Group, text: str) -> parser.ParseResult:
    known = db.exec(select(models.Player.name).where(models.Player.group_id == group.id)).all()
    return parser.parse(
        text,
        list(known),
        track_scorers=group.track_scorers,
        outfield_players=group.outfield_players,
    )


def taken_flags(db: DBSession, group_id: int, days: list[parser.ParsedMatchday]) -> list[bool]:
    taken = set(db.exec(
        select(models.Matchday.date)
        .where(models.Matchday.group_id == group_id,
               models.Matchday.date.in_({day.date for day in days if day.date is not None}))
    ).all())
    return [day.date in taken for day in days]


def refusal(db: DBSession, group: models.Group, result: parser.ParseResult,
            create_missing_players: bool) -> tuple[str, list[str]] | None:
    if not result.ok:
        return "import_invalid", []
    if result.new_players and not create_missing_players:
        return "unknown_players", result.new_players
    taken = taken_flags(db, group.id, result.matchdays)
    dates = sorted({day.date for day, exists in zip(result.matchdays, taken) if exists})
    if dates:
        return "matchday_exists", [d.isoformat() for d in dates]
    return None


def _issues(issues: list[parser.ParseIssue]) -> list[schemas.ImportIssueOut]:
    return [
        schemas.ImportIssueOut(line=i.line, severity=i.severity, code=i.code,
                               message=i.message, text=i.text, params=i.params)
        for i in issues
    ]


def _existing_day_issues(
    days: list[parser.ParsedMatchday],
    taken: list[bool],
) -> list[parser.ParseIssue]:
    return [
        parser.ParseIssue(
            day.line,
            parser.SEVERITY_ERROR,
            "matchday_exists",
            day.raw_date,
            {"date": day.date.isoformat()},
        )
        for day, exists in zip(days, taken)
        if exists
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


PREVIEW_MATCHDAY_ID = -1


def _transient_matchday(group: models.Group,
                        payload: schemas.MatchdayCreate) -> models.Matchday:
    matchday = models.Matchday(id=PREVIEW_MATCHDAY_ID, group_id=group.id, date=payload.date,
                               venue_id=payload.venue_id, mvp_player_id=payload.mvp_player_id,
                               notes=payload.notes)
    teams: list[models.Team] = []
    for index, team_in in enumerate(payload.teams):
        team = models.Team(id=-(index + 1), matchday_id=PREVIEW_MATCHDAY_ID,
                           name=team_in.name.strip(), color=team_in.color, sort_index=index)
        team.members = [models.TeamMember(team_id=team.id, player_id=player_id)
                        for player_id in team_in.player_ids]
        teams.append(team)
    seen = {
        member.player_id: index
        for index, team in enumerate(teams)
        for member in team.members
    }
    goal_ids = count(1)
    matches: list[models.Match] = []
    for index, match_in in enumerate(payload.matches):
        home_id = teams[match_in.home_team_index].id
        away_id = teams[match_in.away_team_index].id
        match = models.Match(id=-(index + 1), matchday_id=PREVIEW_MATCHDAY_ID, sort_index=index,
                             home_team_id=home_id, away_team_id=away_id,
                             home_score=match_in.home_score, away_score=match_in.away_score)
        playing = writes.match_team_indexes(match_in, seen)
        match.goals = [
            models.Goal(id=next(goal_ids), match_id=match.id, player_id=goal_in.player_id,
                        team_id=writes.credited_team(teams[playing[goal_in.player_id]].id,
                                                     goal_in.own_goal, home_id, away_id),
                        own_goal=goal_in.own_goal, assist_player_id=goal_in.assist_player_id)
            for goal_in in match_in.goals
        ]
        match.lineup_changes = [
            models.LineupChange(
                match_id=match.id,
                team_id=teams[change_in.team_index].id,
                player_id=change_in.player_id,
                kind=change_in.kind,
            )
            for change_in in match_in.lineup_changes
        ]
        matches.append(match)
    matchday.teams = teams
    matchday.matches = matches
    return matchday


def _with_placeholders(model: type[models.Player] | type[models.Venue], group_id: int,
                       existing: dict[str, Any], names: Iterable[str]) -> dict[str, Any]:
    rows = dict(existing)
    for name in names:
        key = parser.normalize(name)
        if key not in rows:
            rows[key] = model(id=schemas.MAX_ID - len(rows), group_id=group_id, name=name)
    return rows


def _preview_cards(db: DBSession, group: models.Group,
                   result: parser.ParseResult) -> list[schemas.MatchdayOut | None]:
    def known(model: type[models.Player] | type[models.Venue]) -> dict[str, Any]:
        rows = db.exec(select(model).where(model.group_id == group.id)).all()
        return {parser.normalize(row.name): row for row in rows}

    players = _with_placeholders(models.Player, group.id, known(models.Player),
                                 result.new_players)
    venues = _with_placeholders(models.Venue, group.id, known(models.Venue),
                                [day.venue for day in result.matchdays if day.venue])
    players_roster = roster(db, group)
    players_roster.names.update({row.id: row.name for row in players.values()})
    venue_names = {row.id: row.name for row in venues.values()}

    cards: list[schemas.MatchdayOut | None] = []
    for day in result.matchdays:
        try:
            payload = build_payload(day, group, players, venues)
        except (KeyError, IndexError, ValidationError):
            cards.append(None)
            continue
        cards.append(serialize_matchday(db, _transient_matchday(group, payload), group,
                                        players_roster, venue_names))
    return cards


def preview(db: DBSession, group: models.Group,
            result: parser.ParseResult) -> schemas.ImportPreviewOut:
    taken = taken_flags(db, group.id, result.matchdays)
    cards = _preview_cards(db, group, result)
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
                    lineup_changes=[
                        schemas.ImportLineupChangePreview(
                            team=change.team,
                            player=change.player,
                            kind=change.kind,
                        )
                        for change in m.lineup_changes
                    ],
                )
                for m in day.matches
            ],
            already_exists=exists,
            standings=_preview_standings(day, group),
            card=card,
        )
        for day, card, exists in zip(result.matchdays, cards, taken)
    ]
    existing = _existing_day_issues(result.matchdays, taken)
    issues = sorted(result.issues + existing, key=lambda i: (i.line, i.severity))
    return schemas.ImportPreviewOut(
        ok=result.ok and not existing,
        matchdays=matchdays,
        issues=_issues(issues),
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
                lineup_changes=[
                    schemas.LineupChangeIn(
                        team_index=team_index[change.team],
                        player_id=player_id(change.player),
                        kind=change.kind,
                    )
                    for change in match.lineup_changes
                ],
            )
            for match in day.matches
        ],
    )


def write(db: DBSession, group: models.Group,
          result: parser.ParseResult) -> schemas.ImportCommitOut:
    players, created_players = _create_missing(db, models.Player, group.id, result.new_players)
    venues, _ = _create_missing(db, models.Venue, group.id,
                                [day.venue for day in result.matchdays if day.venue])
    created_ids: list[int] = []
    for day in result.matchdays:
        payload = build_payload(day, group, players, venues)
        writes.validate_payload(db, group.id, payload)
        matchday = models.Matchday(group_id=group.id, date=day.date)
        writes.apply_payload(db, matchday, payload)
        created_ids.append(matchday.id)
    return schemas.ImportCommitOut(
        created_matchday_ids=created_ids,
        created_players=created_players,
        issues=_issues(result.issues),
    )
