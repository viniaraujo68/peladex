from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
from typing import NamedTuple

from sqlmodel import Session as DBSession

from . import models, schemas
from .player_stats import (
    Bucket,
    SideRecord,
    aggregate,
    bucket_rate,
    day_team_map,
    is_single_game,
    player_names,
    player_row,
    selected_matchdays,
)
from .standings import Results, count_assists, count_goals, record_points, scores, tally, win_rate

MIN_PAIR_DAYS = 3


@dataclass(slots=True)
class _Meeting(Results):
    matches: int = 0
    days: set[int] = field(default_factory=set)


def _flipped(record: Results) -> Results:
    return Results(wins=record.losses, draws=record.draws, losses=record.wins)


def _assist_counts(matches: Iterable[models.Match]) -> dict[tuple[int, int], int]:
    counts: dict[tuple[int, int], int] = defaultdict(int)
    for match in matches:
        for goal in match.goals:
            if goal.assist_player_id is not None and not goal.own_goal:
                counts[(goal.assist_player_id, goal.player_id)] += 1
    return counts


def _assist_links(counts: dict[tuple[int, int], int],
                  names: dict[int, str]) -> list[schemas.AssistLink]:
    rows = [
        schemas.AssistLink(
            assist_player_id=assist_id, assist_name=names.get(assist_id, "?"),
            scorer_player_id=scorer_id, scorer_name=names.get(scorer_id, "?"),
            goals=count,
        )
        for (assist_id, scorer_id), count in counts.items()
    ]
    rows.sort(key=lambda r: (-r.goals, r.assist_name, r.scorer_name))
    return rows


def _partner_records(matchdays: list[models.Matchday],
                     group: models.Group) -> dict[tuple[int, int], dict]:
    records: dict[tuple[int, int], dict] = defaultdict(
        lambda: {"days": 0, "matches": 0, "points": 0}
    )
    for matchday in matchdays:
        tallies = tally(matchday, group)
        for team in matchday.teams:
            row = tallies[team.id]
            if row.played == 0:
                continue
            ids = sorted(member.player_id for member in team.members)
            for index, first in enumerate(ids):
                for second in ids[index + 1:]:
                    record = records[(first, second)]
                    record["days"] += 1
                    record["matches"] += row.played
                    record["points"] += row.points
    return records


def compute_pair_leaderboard(db: DBSession, group: models.Group, min_days: int, limit: int,
                             period: schemas.Period) -> schemas.PairLeaderboard:
    matchdays = selected_matchdays(db, group.id, period).matchdays
    names = player_names(db, group.id)
    agg, _ = aggregate(matchdays, group)
    overall = {pid: bucket_rate(bucket, group) for pid, bucket in agg.items()}
    assists = _assist_counts(match for matchday in matchdays for match in matchday.matches)

    rows: list[schemas.PairLeaderRow] = []
    for (a, b), record in _partner_records(matchdays, group).items():
        if record["days"] < min_days:
            continue
        rate = win_rate(record["points"], record["matches"], group) or 0.0
        expected = (overall.get(a, 0.0) + overall.get(b, 0.0)) / 2
        rows.append(schemas.PairLeaderRow(
            player_a_id=a, player_a=names.get(a, "?"),
            player_b_id=b, player_b=names.get(b, "?"),
            days=record["days"], win_rate=rate, expected=expected, delta=rate - expected,
            assists_a_to_b=assists.get((a, b), 0), assists_b_to_a=assists.get((b, a), 0),
        ))
    rows.sort(key=lambda r: (r.delta, r.days), reverse=True)
    return schemas.PairLeaderboard(
        together=rows[:limit],
        apart=list(reversed(rows[-limit:])) if rows else [],
        assists=_assist_links(assists, names)[:limit],
        min_days=min_days,
    )


def _head_to_heads(matchdays: list[models.Matchday]) -> dict[tuple[int, int], _Meeting]:
    table: dict[tuple[int, int], _Meeting] = defaultdict(_Meeting)
    for matchday in matchdays:
        members = {team.id: [m.player_id for m in team.members] for team in matchday.teams}
        for match in matchday.matches:
            for home_player in members.get(match.home_team_id, []):
                for away_player in members.get(match.away_team_id, []):
                    flipped = home_player > away_player
                    key = (away_player, home_player) if flipped else (home_player, away_player)
                    ours, theirs = scores(match, at_home=not flipped)
                    row = table[key]
                    row.matches += 1
                    row.days.add(matchday.id)
                    row.add_result(ours, theirs)
    return table


def _rivalry_row(pair: tuple[int, int], row: _Meeting, names: dict[int, str],
                 group: models.Group) -> schemas.RivalryRow:
    first, second = pair
    record = Results(wins=row.wins, draws=row.draws, losses=row.losses)
    ours, theirs = record_points(record, group), record_points(_flipped(record), group)
    if theirs > ours or (theirs == ours and names.get(second, "") < names.get(first, "")):
        first, second, record = second, first, _flipped(record)
    return schemas.RivalryRow(
        leader_id=first, leader=names.get(first, "?"),
        trailer_id=second, trailer=names.get(second, "?"),
        days=len(row.days), matches=row.matches, **asdict(record),
        win_rate=win_rate(record_points(record, group), row.matches, group) or 0.0,
    )


def compute_rivalries(db: DBSession, group: models.Group, min_days: int, limit: int,
                      period: schemas.Period) -> schemas.RivalryBoard:
    matchdays = selected_matchdays(db, group.id, period).matchdays
    names = player_names(db, group.id)
    rows = [
        _rivalry_row(pair, row, names, group)
        for pair, row in _head_to_heads(matchdays).items()
        if len(row.days) >= min_days
    ]
    lopsided = sorted(rows, key=lambda r: (r.win_rate, r.matches), reverse=True)
    classics = sorted(rows, key=lambda r: (r.matches, -abs(r.wins - r.losses)), reverse=True)
    balanced = sorted(rows, key=lambda r: (abs(r.wins - r.losses) / r.matches, -r.matches))
    return schemas.RivalryBoard(
        lopsided=lopsided[:limit], classics=classics[:limit], balanced=balanced[:limit],
        min_days=min_days,
    )


def _single_team(team_of: dict[int, int], player_ids: list[int]) -> int | None:
    teams = {team_of.get(pid) for pid in player_ids}
    if len(teams) != 1 or None in teams:
        return None
    return teams.pop()


def _combo_sides(matchday: models.Matchday, together: list[int],
                 against: list[int]) -> tuple[int, int | None] | None:
    team_of = day_team_map(matchday)
    our_team = _single_team(team_of, together)
    if our_team is None:
        return None
    if not against:
        return our_team, None
    their_team = _single_team(team_of, against)
    if their_team is None or their_team == our_team:
        return None
    return our_team, their_team


def _credit_side(records: dict[int, SideRecord], player_ids: list[int],
                 scored: int, conceded: int) -> None:
    for pid in player_ids:
        record = records[pid]
        record.matches += 1
        record.add_result(scored, conceded)
        record.team_goals += scored
        record.goals_conceded += conceded


def _credit_combo_goals(records: dict[int, SideRecord], match: models.Match) -> None:
    for goal in match.goals:
        if goal.player_id in records:
            if goal.own_goal:
                records[goal.player_id].own_goals += 1
            else:
                records[goal.player_id].goals += 1
        if goal.assist_player_id in records:
            records[goal.assist_player_id].assists += 1


def _is_combo_match(match: models.Match, our_team: int, their_team: int | None) -> bool:
    teams = (match.home_team_id, match.away_team_id)
    return our_team in teams and (their_team is None or their_team in teams)


class _ComboTally(NamedTuple):
    days: list[models.Matchday]
    records: dict[int, SideRecord]
    links: dict[tuple[int, int], int]


def _combo_tally(matchdays: list[models.Matchday], group: models.Group,
                 together: list[int], against: list[int]) -> _ComboTally:
    records = {pid: SideRecord() for pid in [*together, *against]}
    days: list[models.Matchday] = []
    matches: list[models.Match] = []
    for matchday in matchdays:
        sides = _combo_sides(matchday, together, against)
        if sides is None:
            continue
        our_team, their_team = sides
        played = [m for m in matchday.matches if _is_combo_match(m, our_team, their_team)]
        for match in played:
            ours, theirs = scores(match, at_home=match.home_team_id == our_team)
            _credit_side(records, together, ours, theirs)
            _credit_side(records, against, theirs, ours)
            _credit_combo_goals(records, match)
        if played:
            days.append(matchday)
            matches.extend(played)
    for record in records.values():
        record.points = record_points(record, group)
    links = {
        pair: count for pair, count in _assist_counts(matches).items()
        if pair[0] in records and pair[1] in records
    }
    return _ComboTally(days, records, links)


def _combo_players(combo: _ComboTally, group: models.Group, names: dict[int, str],
                   period_matchdays: int) -> list[schemas.PlayerRow]:
    day_agg, history = aggregate(combo.days, group)
    return [
        player_row(pid, names.get(pid, "?"),
                    replace(day_agg.get(pid, Bucket()), **asdict(record)),
                    group, history.get(pid, []), len(combo.days),
                    period_matchdays=period_matchdays)
        for pid, record in combo.records.items()
    ]


def compute_combo(db: DBSession, group: models.Group, body: schemas.ComboIn) -> schemas.ComboOut:
    period = schemas.Period(body.date_from, body.date_to, body.day_type)
    matchdays = selected_matchdays(db, group.id, period).matchdays
    names = player_names(db, group.id)
    together = [pid for pid in body.together if pid in names]
    against = [pid for pid in body.against if pid in names]
    combo = _combo_tally(matchdays, group, together, against)
    ours = combo.records[together[0]] if together else SideRecord()
    return schemas.ComboOut(
        days=len(combo.days),
        matches=ours.matches,
        wins=ours.wins,
        draws=ours.draws,
        losses=ours.losses,
        points=ours.points,
        goals_for=ours.team_goals,
        goals_against=ours.goals_conceded,
        win_rate=bucket_rate(ours, group),
        dates=[matchday.date for matchday in combo.days],
        players=_combo_players(combo, group, names, len(matchdays)),
        assist_links=_assist_links(combo.links, names),
    )


def compute_timeline(db: DBSession, group: models.Group,
                     period: schemas.Period) -> schemas.TimelineOut:
    matchdays = selected_matchdays(db, group.id, period).matchdays
    points: list[schemas.TimelinePoint] = []
    scorelines: dict[tuple[int, int], int] = defaultdict(int)
    total_matches = 0
    total_goals = 0
    total_assists = 0

    for matchday in matchdays:
        goals = count_goals(matchday.matches)
        assists = count_assists(matchday.matches)
        matches = len(matchday.matches)
        players = sum(len(team.members) for team in matchday.teams)
        for match in matchday.matches:
            high = max(match.home_score, match.away_score)
            low = min(match.home_score, match.away_score)
            scorelines[(high, low)] += 1
        total_matches += matches
        total_goals += goals
        total_assists += assists
        points.append(schemas.TimelinePoint(
            date=matchday.date,
            matches=matches,
            goals=goals,
            assists=assists,
            goals_per_match=(goals / matches) if matches else 0.0,
            players=players,
            single_game=is_single_game(matchday),
        ))

    rows = [
        schemas.ScorelineRow(
            label=f"{high}x{low}",
            count=count,
            share=(count / total_matches) if total_matches else 0.0,
        )
        for (high, low), count in scorelines.items()
    ]
    rows.sort(key=lambda r: r.count, reverse=True)

    days = len(matchdays)
    return schemas.TimelineOut(
        points=points,
        scorelines=rows,
        goals_per_match=(total_goals / total_matches) if total_matches else 0.0,
        goals_per_matchday=(total_goals / days) if days else 0.0,
        assists_per_matchday=(total_assists / days) if days else 0.0,
    )
