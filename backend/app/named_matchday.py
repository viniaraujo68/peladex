from dataclasses import dataclass, field
from datetime import date
from difflib import get_close_matches
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import models, schemas, writes
from .limits import (
    MAX_MATCHDAY_GOALS,
    MAX_MATCHDAY_MATCHES,
    MAX_MATCHDAY_TEAMS,
    MAX_TEAM_PLAYERS,
    matchday_date_allowed,
)
from .matchday_view import serialize_matchday
from .names import display_name, normalize

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SIMILAR_NAME_CUTOFF = 0.75
MAX_MATCHDAY_NAMES = MAX_MATCHDAY_TEAMS * MAX_TEAM_PLAYERS


class NamedGoal(BaseModel):
    player: schemas.PlayerName = Field(
        description="Who scored. For an own goal, the player who put the ball in their own net.",
    )
    own_goal: bool = Field(
        default=False,
        description="An own goal: it is credited to the other team of the match.",
    )
    assist: schemas.PlayerName | None = Field(
        default=None,
        description="Who assisted: a teammate of the scorer in this match. Never on an own goal.",
    )


class NamedLineupChange(BaseModel):
    team: schemas.TeamName = Field(description="One of the two teams of this match.")
    player: schemas.PlayerName
    kind: Literal["in", "out", "goalkeeper"] = Field(
        description=(
            '"in": the player played this match for that team without being in its lineup '
            "(a completer, from the resting team or from nobody's lineup). "
            '"out": the player is in that team\'s lineup but did not play this match. '
            'A player who played "in place of" another is one "in" and one "out" on the same team. '
            '"goalkeeper": the player kept goal for that team in this match without being in the '
            "lineup of either team of the match (a rotating goalkeeper). On days when the "
            "goalkeepers are on no team, list the goalkeeper of each team in every match: the "
            "team that stays keeps its goalkeeper and the team that comes on takes the goalkeeper "
            "of the team that left. A goalkeeper fixed to one team all day goes in "
            "NamedTeam.goalkeeper instead."
        ),
    )


class NamedMatch(BaseModel):
    home: schemas.TeamName = Field(description="The name of one of the day's teams.")
    away: schemas.TeamName = Field(description="The name of another of the day's teams.")
    home_score: int = Field(ge=0, le=schemas.MAX_SCORE)
    away_score: int = Field(ge=0, le=schemas.MAX_SCORE)
    goals: list[NamedGoal] = Field(
        default=[],
        max_length=2 * schemas.MAX_SCORE,
        description=(
            "One entry per goal. Scorers may be incomplete or missing: the score is the source "
            "of truth and is never changed to fit them."
        ),
    )
    lineup_changes: list[NamedLineupChange] = Field(
        default=[],
        max_length=2 * MAX_TEAM_PLAYERS,
        description=(
            "Who played this match other than the two lineups as written. Leave empty when both "
            "teams played with their lineups."
        ),
    )


class NamedTeam(BaseModel):
    name: schemas.TeamName = Field(
        description="The team's name, e.g. its color. Matches and lineup changes use this name.",
    )
    players: list[schemas.PlayerName] = Field(
        max_length=MAX_TEAM_PLAYERS,
        description=(
            "The players lined up on this team. Names match the group's players ignoring case "
            "and accents; a name the group does not have is a new player."
        ),
    )
    goalkeeper: schemas.PlayerName | None = Field(
        default=None,
        description=(
            "The team's fixed goalkeeper: one of its players who kept goal for it all day. Leave "
            'empty on days when the goalkeepers rotate between the teams: those go in each '
            'match\'s lineup_changes with kind "goalkeeper".'
        ),
    )


class NamedMatchday(BaseModel):
    date: Annotated[date, Field(description="The day, YYYY-MM-DD.")]
    venue: schemas.Name | None = Field(
        default=None,
        description=(
            "Where it was played. A venue the group does not have yet is created. Leave empty "
            "for the group's default venue."
        ),
    )
    mvp: schemas.PlayerName | None = Field(
        default=None,
        description="The day's MVP: a player on one of the teams or a completer.",
    )
    notes: schemas.Notes | None = Field(
        default=None,
        description="Anything else about the day, kept as the day's notes.",
    )
    tracking_level: schemas.TrackingLevel | None = Field(
        default=None,
        description=(
            "What the day counts for in the statistics: \"score\" for results only, "
            "\"scorers\" for results and goals, \"assists\" for results, goals and assists. "
            "Leave empty for the group's default. Set it lower only when nobody wrote down the "
            "day's scorers or assists at all: a few goals without scorer or assist are normal "
            "and do not call for it."
        ),
    )
    teams: list[NamedTeam] = Field(
        max_length=MAX_MATCHDAY_TEAMS,
        description="Every team of the day with its lineup. A player is on one team only.",
    )
    matches: list[NamedMatch] = Field(
        max_length=MAX_MATCHDAY_MATCHES,
        description="The matches, in the order they were played.",
    )

    @model_validator(mode="after")
    def _bounded(self) -> "NamedMatchday":
        if sum(len(match.goals) for match in self.matches) > MAX_MATCHDAY_GOALS:
            raise ValueError(f"A matchday takes at most {MAX_MATCHDAY_GOALS} goals.")
        if len({normalize(name) for name in _referenced_players(self)}) > MAX_MATCHDAY_NAMES:
            raise ValueError(f"A matchday names at most {MAX_MATCHDAY_NAMES} players.")
        return self


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    message: str


class NamedMatchdayError(Exception):
    def __init__(self, code: str, message: str, details: list[str] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or []

    @property
    def issue(self) -> Issue:
        return Issue(SEVERITY_ERROR, self.code, self.message)


@dataclass
class Recorded:
    matchday: models.Matchday
    created_players: list[str]
    warnings: list[Issue]


@dataclass
class Preview:
    day: NamedMatchday
    new_players: list[str]
    issues: list[Issue]
    card: schemas.MatchdayOut | None = None

    @property
    def ok(self) -> bool:
        return not any(issue.severity == SEVERITY_ERROR for issue in self.issues)

    @property
    def already_exists(self) -> bool:
        return any(issue.code == "matchday_exists" for issue in self.issues)


@dataclass
class _Resolution:
    day: NamedMatchday
    canonical: NamedMatchday
    players: dict[str, models.Player]
    new_players: dict[str, str]
    venue: models.Venue | None
    team_index: dict[str, int]
    error: NamedMatchdayError | None
    warnings: list[Issue] = field(default_factory=list)


def _referenced_players(day: NamedMatchday) -> list[str]:
    referenced = [player for team in day.teams for player in team.players]
    referenced += [team.goalkeeper for team in day.teams if team.goalkeeper]
    for match in day.matches:
        referenced += [change.player for change in match.lineup_changes]
        for goal in match.goals:
            referenced += [goal.player, *([goal.assist] if goal.assist else [])]
    return referenced + ([day.mvp] if day.mvp else [])


def _team_index(day: NamedMatchday) -> dict[str, int]:
    index: dict[str, int] = {}
    for position, team in enumerate(day.teams):
        key = normalize(team.name)
        if key in index:
            raise NamedMatchdayError(
                "duplicate_team",
                f"Two teams of the matchday are named “{team.name}”.",
            )
        index[key] = position
    for match in day.matches:
        for team in (match.home, match.away, *(change.team for change in match.lineup_changes)):
            if normalize(team) not in index:
                raise NamedMatchdayError(
                    "unknown_team",
                    f"Team “{team}” is not one of the teams of the day.",
                )
    return index


def _similar_players(
    new_players: dict[str, str],
    existing: dict[str, models.Player],
) -> list[Issue]:
    issues: list[Issue] = []
    for key, name in new_players.items():
        close = get_close_matches(key, list(existing), n=1, cutoff=SIMILAR_NAME_CUTOFF)
        if close:
            issues.append(Issue(
                SEVERITY_WARNING,
                "similar_player",
                f"“{name}” is not in the group yet. "
                f"Did you mean “{existing[close[0]].name}”?",
            ))
    return issues


def _date_warnings(day: NamedMatchday) -> list[Issue]:
    today = date.today()
    if day.date <= today or not matchday_date_allowed(day.date, today):
        return []
    return [Issue(
        SEVERITY_WARNING,
        "future_date",
        f"{day.date.isoformat()} is still to come. Check the date.",
    )]


def _canonical(
    day: NamedMatchday,
    player_name: dict[str, str],
    venue: models.Venue | None,
) -> NamedMatchday:
    team_name: dict[str, str] = {}
    for team in day.teams:
        team_name.setdefault(normalize(team.name), team.name)

    def player(name: str) -> str:
        return player_name[normalize(name)]

    def team(name: str) -> str:
        return team_name.get(normalize(name), name)

    return day.model_copy(update={
        "venue": venue.name if venue else day.venue,
        "mvp": player(day.mvp) if day.mvp else None,
        "teams": [
            team_in.model_copy(update={
                "players": [player(name) for name in team_in.players],
                "goalkeeper": player(team_in.goalkeeper) if team_in.goalkeeper else None,
            })
            for team_in in day.teams
        ],
        "matches": [
            match.model_copy(update={
                "home": team(match.home),
                "away": team(match.away),
                "goals": [
                    goal.model_copy(update={
                        "player": player(goal.player),
                        "assist": player(goal.assist) if goal.assist else None,
                    })
                    for goal in match.goals
                ],
                "lineup_changes": [
                    change.model_copy(update={
                        "team": team(change.team),
                        "player": player(change.player),
                    })
                    for change in match.lineup_changes
                ],
            })
            for match in day.matches
        ],
    })


def _resolve(db: DBSession, group: models.Group, day: NamedMatchday) -> _Resolution:
    players: dict[str, models.Player] = {}
    rows = db.exec(
        select(models.Player)
        .where(models.Player.group_id == group.id)
        .order_by(models.Player.id)
    ).all()
    for player in rows:
        players.setdefault(normalize(player.name), player)
    new_players: dict[str, str] = {}
    for name in _referenced_players(day):
        key = normalize(name)
        if key not in players:
            new_players.setdefault(key, display_name(name))

    venue = None
    if day.venue:
        venues = db.exec(select(models.Venue).where(models.Venue.group_id == group.id)).all()
        venue = next((row for row in venues if normalize(row.name) == normalize(day.venue)), None)

    try:
        team_index, error = _team_index(day), None
    except NamedMatchdayError as refused:
        team_index, error = {}, refused

    names = {key: player.name for key, player in players.items()} | new_players
    return _Resolution(
        day=day,
        canonical=_canonical(day, names, venue),
        players=players,
        new_players=new_players,
        venue=venue,
        team_index=team_index,
        error=error,
        warnings=_similar_players(new_players, players) + _date_warnings(day),
    )


def _payload(
    db: DBSession,
    group: models.Group,
    resolution: _Resolution,
    create_missing_players: bool,
) -> schemas.MatchdayCreate:
    if resolution.error:
        raise resolution.error
    created = list(resolution.new_players.values())
    if created and not create_missing_players:
        raise NamedMatchdayError(
            "unknown_players",
            f"These players are not in the group yet: {', '.join(created)}.",
            created,
        )

    players = dict(resolution.players)
    for key, name in resolution.new_players.items():
        players[key] = models.Player(group_id=group.id, name=name)
        db.add(players[key])
    venue = resolution.venue
    day = resolution.day
    if venue is None and day.venue:
        venue = models.Venue(group_id=group.id, name=day.venue)
        db.add(venue)
    db.flush()

    def player_id(name: str) -> int:
        return players[normalize(name)].id

    def team_index(name: str) -> int:
        return resolution.team_index[normalize(name)]

    return schemas.MatchdayCreate(
        date=day.date,
        venue_id=venue.id if venue else group.default_venue_id,
        mvp_player_id=player_id(day.mvp) if day.mvp else None,
        notes=(day.notes or "").strip(),
        tracking_level=day.tracking_level or group.default_tracking_level,
        teams=[
            schemas.TeamIn(
                name=team.name,
                player_ids=[player_id(name) for name in team.players],
                goalkeeper_id=player_id(team.goalkeeper) if team.goalkeeper else None,
            )
            for team in day.teams
        ],
        matches=[
            schemas.MatchIn(
                home_team_index=team_index(match.home),
                away_team_index=team_index(match.away),
                home_score=match.home_score,
                away_score=match.away_score,
                goals=[
                    schemas.GoalIn(
                        player_id=player_id(goal.player),
                        own_goal=goal.own_goal,
                        assist_player_id=player_id(goal.assist) if goal.assist else None,
                    )
                    for goal in match.goals
                ],
                lineup_changes=[
                    schemas.LineupChangeIn(
                        team_index=team_index(change.team),
                        player_id=player_id(change.player),
                        kind=change.kind,
                    )
                    for change in match.lineup_changes
                ],
            )
            for match in day.matches
        ],
    )


def _goal_warnings(payload: schemas.MatchdayCreate) -> list[Issue]:
    if payload.tracking_level == models.TRACKING_SCORE:
        return []
    lineup = {
        player_id: index
        for index, team in enumerate(payload.teams)
        for player_id in team.player_ids
    }
    issues: list[Issue] = []
    for match in payload.matches:
        home, away = match.home_team_index, match.away_team_index
        label = (
            f"{payload.teams[home].name} {match.home_score}x{match.away_score} "
            f"{payload.teams[away].name}"
        )
        expected = match.home_score + match.away_score
        if len(match.goals) != expected:
            issues.append(Issue(
                SEVERITY_WARNING,
                "goal_count_mismatch",
                f"{label}: {expected} goal(s) in the score, {len(match.goals)} scorer(s) listed.",
            ))
            continue
        playing = writes.match_team_indexes(match, lineup)
        if any(goal.player_id not in playing for goal in match.goals):
            continue
        scored = {home: 0, away: 0}
        for goal in match.goals:
            scored[writes.credited_team(playing[goal.player_id], goal.own_goal, home, away)] += 1
        if (scored[home], scored[away]) != (match.home_score, match.away_score):
            issues.append(Issue(
                SEVERITY_WARNING,
                "goal_side_mismatch",
                f"{label}: the scorers add up to {scored[home]}x{scored[away]}.",
            ))
    return issues


def _write(db: DBSession, group: models.Group, payload: schemas.MatchdayCreate) -> models.Matchday:
    writes.validate_payload(db, group.id, payload)
    writes.ensure_date_free(db, group.id, payload.date)
    matchday = models.Matchday(group_id=group.id, date=payload.date)
    writes.apply_payload(db, matchday, payload)
    return matchday


def record(
    db: DBSession,
    group: models.Group,
    day: NamedMatchday,
    create_missing_players: bool,
) -> Recorded:
    resolution = _resolve(db, group, day)
    payload = _payload(db, group, resolution, create_missing_players)
    matchday = _write(db, group, payload)
    warnings = resolution.warnings + _goal_warnings(payload)
    return Recorded(matchday, list(resolution.new_players.values()), warnings)


def _writes_issue(error: HTTPException) -> Issue:
    return Issue(SEVERITY_ERROR, error.detail["code"], error.detail["message"])


def preview(db: DBSession, group: models.Group, day: NamedMatchday) -> Preview:
    resolution = _resolve(db, group, day)
    errors: list[Issue] = []
    warnings = list(resolution.warnings)
    card = None
    try:
        payload = _payload(db, group, resolution, create_missing_players=True)
        matchday = _write(db, group, payload)
        warnings += _goal_warnings(payload)
        db.flush()
        db.refresh(matchday)
        card = serialize_matchday(db, matchday, group)
    except NamedMatchdayError as error:
        errors.append(error.issue)
    except HTTPException as error:
        errors.append(_writes_issue(error))
    finally:
        db.rollback()
    return Preview(
        day=resolution.canonical,
        new_players=list(resolution.new_players.values()),
        issues=errors + warnings,
        card=card,
    )
