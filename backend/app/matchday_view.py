from collections import defaultdict
from datetime import date
from typing import Annotated, NamedTuple

from fastapi import Depends, Query
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import lineup, models, players, schemas
from .player_stats import (
    active_matchdays,
    aggregate,
    is_single_match,
    matchday_assists,
    matchday_goals,
    player_names,
    running_totals,
)
from .standings import champion_team_id, count_goals, ranked_tallies, tally, win_rate

GOALKEEPER_POSITION = "goalkeeper"
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
MAX_PLAYER_FILTERS = 40


def venue_names(db: DBSession, group_id: int) -> dict[int, str]:
    rows = db.exec(select(models.Venue).where(models.Venue.group_id == group_id)).all()
    return {v.id: v.name for v in rows}


class Roster(NamedTuple):
    names: dict[int, str]
    preferences: dict[int, list[str]]
    photos: dict[int, str]
    lines: dict[str, str]
    rates_before: dict[int, dict[int, float]]


def roster(db: DBSession, group: models.Group,
           matchdays: list[models.Matchday] | None = None) -> Roster:
    names = player_names(db, group.id)
    if matchdays is None:
        matchdays = active_matchdays(db, group.id)
    return Roster(
        names=names,
        preferences=players.positions_by_player(db, names),
        photos=players.photo_versions(db, names),
        lines=players.position_lines(db),
        rates_before=rates_before_each_day(matchdays, group),
    )


def rates_before_each_day(matchdays: list[models.Matchday],
                          group: models.Group) -> dict[int, dict[int, float]]:
    _, history = aggregate(sorted(matchdays, key=lambda m: (m.date, m.id)), group)
    rates: dict[int, dict[int, float]] = defaultdict(dict)
    for pid, entries in history.items():
        for entry, before in zip(entries, running_totals(entries)):
            if (rate := win_rate(before.points, before.matches, group)) is not None:
                rates[entry.matchday_id][pid] = rate
    return rates


def _with_fixed_goalkeeper(
    team: models.Team,
    keeper: int | None,
    roster: Roster,
) -> dict[int, list[str]]:
    if keeper is None:
        return roster.preferences
    preferences = {
        member.player_id: [
            code for code in roster.preferences.get(member.player_id, [])
            if roster.lines[code] != lineup.GOALKEEPER
        ]
        for member in team.members
    }
    preferences[keeper] = [GOALKEEPER_POSITION]
    return preferences


def team_members(team: models.Team, group: models.Group,
                 roster: Roster) -> list[schemas.TeamMemberOut]:
    member_ids = [member.player_id for member in team.members]
    keeper = next((member.player_id for member in team.members if member.goalkeeper), None)
    placements = lineup.place_team(
        team.matchday_id,
        member_ids,
        _with_fixed_goalkeeper(team, keeper, roster),
        roster.lines,
        group,
        roster.rates_before.get(team.matchday_id, {}),
    )
    return [
        schemas.TeamMemberOut(
            player_id=player_id,
            name=roster.names.get(player_id, "?"),
            line=placements[player_id].line,
            position=placements[player_id].position,
            photo_version=roster.photos.get(player_id),
            goalkeeper=player_id == keeper,
        )
        for player_id in sorted(member_ids, key=lambda pid: roster.names.get(pid, ""))
    ]


def _goal_mismatch(matchday: models.Matchday) -> bool:
    if not matchday.covers_scorers:
        return False
    for match in matchday.matches:
        credited = defaultdict(int)
        for goal in match.goals:
            credited[goal.team_id] += 1
        if (credited[match.home_team_id] != match.home_score
                or credited[match.away_team_id] != match.away_score):
            return True
    return False


def serialize_matchday(
    db: DBSession,
    matchday: models.Matchday,
    group: models.Group,
    players_roster: Roster | None = None,
    venues: dict[int, str] | None = None,
) -> schemas.MatchdayOut:
    if players_roster is None:
        players_roster = roster(db, group, active_matchdays(db, group.id, date_to=matchday.date))
    names = players_roster.names
    if venues is None:
        venues = venue_names(db, matchday.group_id)

    tallies = tally(matchday, group)
    order = ranked_tallies(tallies, group)
    team_names = {team.id: team.name for team in matchday.teams}

    standings = [
        schemas.TeamStandingOut(
            team_id=row.team.id,
            name=row.team.name,
            color=row.team.color,
            played=row.played,
            wins=row.wins,
            draws=row.draws,
            losses=row.losses,
            goals_for=row.goals_for,
            goals_against=row.goals_against,
            goal_diff=row.goal_diff,
            points=row.points,
            win_rate=row.win_rate,
            members=team_members(row.team, group, players_roster),
        )
        for row in order
    ]

    matches = [
        schemas.MatchOut(
            id=match.id,
            sort_index=match.sort_index,
            home_team_id=match.home_team_id,
            home_team_name=team_names.get(match.home_team_id, "?"),
            away_team_id=match.away_team_id,
            away_team_name=team_names.get(match.away_team_id, "?"),
            home_score=match.home_score,
            away_score=match.away_score,
            goals=[
                schemas.GoalOut(
                    id=goal.id,
                    player_id=goal.player_id,
                    player_name=names.get(goal.player_id, "?"),
                    team_id=goal.team_id,
                    own_goal=goal.own_goal,
                    assist_player_id=goal.assist_player_id,
                    assist_name=(
                        names.get(goal.assist_player_id)
                        if goal.assist_player_id is not None
                        else None
                    ),
                )
                for goal in goals_in_order(match)
            ],
            lineup_changes=[
                schemas.LineupChangeOut(
                    team_id=change.team_id,
                    player_id=change.player_id,
                    player_name=names.get(change.player_id, "?"),
                    kind=change.kind,
                )
                for change in sorted(match.lineup_changes, key=lambda c: c.id or 0)
            ],
        )
        for match in sorted(matchday.matches, key=lambda m: (m.sort_index, m.id))
    ]

    goals = matchday_goals(matchday)
    top = sorted(goals.items(), key=lambda kv: (-kv[1], names.get(kv[0], "")))
    assists = matchday_assists(matchday)
    top_assists = sorted(assists.items(), key=lambda kv: (-kv[1], names.get(kv[0], "")))
    return schemas.MatchdayOut(
        id=matchday.id,
        date=matchday.date,
        venue_id=matchday.venue_id,
        venue_name=venues.get(matchday.venue_id) if matchday.venue_id else None,
        mvp_player_id=matchday.mvp_player_id,
        mvp_name=names.get(matchday.mvp_player_id) if matchday.mvp_player_id else None,
        notes=matchday.notes,
        tracking_level=matchday.tracking_level,
        standings=standings,
        matches=matches,
        champion_team_id=champion_team_id(tallies, group),
        top_scorers=[
            schemas.ScorerOut(player_id=pid, name=names.get(pid, "?"), goals=count)
            for pid, count in top
        ],
        top_assisters=[
            schemas.AssisterOut(player_id=pid, name=names.get(pid, "?"), assists=count)
            for pid, count in top_assists
        ],
        total_goals=count_goals(matchday.matches),
        total_assists=sum(assists.values()),
        goal_mismatch=_goal_mismatch(matchday),
        single_match=is_single_match(matchday),
    )


def goals_in_order(match: models.Match) -> list[models.Goal]:
    return sorted(match.goals, key=lambda g: g.id or 0)


def page_query(
    period: schemas.Period = Depends(),
    venue_id: Annotated[int | None, Query(ge=1, le=schemas.MAX_ID)] = None,
    player_id: Annotated[list[schemas.Id], Query(max_length=MAX_PLAYER_FILTERS)] = [],
    before: date | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> schemas.MatchdayQuery:
    return schemas.MatchdayQuery(
        period=period,
        venue_id=venue_id,
        player_ids=frozenset(player_id),
        before=before,
        limit=limit,
    )


def present_player_ids(matchday: models.Matchday) -> set[int]:
    return {member.player_id for team in matchday.teams for member in team.members}


def _matches_query(matchday: models.Matchday, query: schemas.MatchdayQuery) -> bool:
    period = query.period
    if period.date_from is not None and matchday.date < period.date_from:
        return False
    if period.date_to is not None and matchday.date > period.date_to:
        return False
    if (period.matchday_type in ("single", "winner_stays_on")
            and is_single_match(matchday) != (period.matchday_type == "single")):
        return False
    if query.venue_id is not None and matchday.venue_id != query.venue_id:
        return False
    return query.player_ids <= present_player_ids(matchday)


def _page_of(
    matching: list[models.Matchday],
    before: date | None,
    limit: int,
) -> tuple[list[models.Matchday], date | None]:
    older = [m for m in matching if before is None or m.date < before]
    size = min(limit, len(older))
    while 0 < size < len(older) and older[size].date == older[size - 1].date:
        size += 1
    next_before = older[size - 1].date if size < len(older) else None
    return older[:size], next_before


def mixes_types(matchdays: list[models.Matchday]) -> bool:
    return len({is_single_match(matchday) for matchday in matchdays}) == 2


def matchday_page(
    db: DBSession,
    group: models.Group,
    matchdays: list[models.Matchday],
    players_roster: Roster,
    venues: dict[int, str],
    query: schemas.MatchdayQuery,
) -> schemas.MatchdayPage:
    newest_first = sorted(matchdays, key=lambda m: (m.date, m.id), reverse=True)
    matching = [matchday for matchday in newest_first if _matches_query(matchday, query)]
    shown, next_before = _page_of(matching, query.before, query.limit)
    return schemas.MatchdayPage(
        items=[serialize_matchday(db, m, group, players_roster, venues) for m in shown],
        total=len(matchdays),
        matching=len(matching),
        next_before=next_before,
        mismatch_count=sum(1 for matchday in matchdays if _goal_mismatch(matchday)),
        mixed_types=mixes_types(matchdays),
    )
