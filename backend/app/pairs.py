from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, replace
from typing import NamedTuple

from sqlmodel import Session as DBSession

from . import models, players, schemas
from .player_stats import (
    Bucket,
    SideRecord,
    aggregate,
    bucket_rate,
    count_by_matchdays,
    is_single_match,
    player_names,
    player_row,
    selected_matchdays,
    tracking_coverage,
)
from .standings import (
    Meeting,
    Results,
    count_assists,
    count_goals,
    flipped,
    head_to_heads,
    opponent_of,
    partner_records,
    played_matches,
    present_players,
    record_points,
    scores,
    win_rate,
)

MIN_PAIR_MATCHDAYS = 3


def _assist_matches(matchdays: Iterable[models.Matchday]) -> list[models.Match]:
    return [
        match
        for matchday in matchdays
        if matchday.covers_assists
        for match in matchday.matches
    ]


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


def compute_pair_leaderboard(db: DBSession, group: models.Group, min_matchdays: int, limit: int,
                             period: schemas.Period) -> schemas.PairLeaderboard:
    matchdays = selected_matchdays(db, group.id, period).matchdays
    names = player_names(db, group.id)
    agg, _ = aggregate(matchdays, group)
    overall = {pid: bucket_rate(bucket, group) for pid, bucket in agg.items()}
    assist_matchdays = [matchday for matchday in matchdays if matchday.covers_assists]
    assists = _assist_counts(_assist_matches(assist_matchdays))
    assist_pairs = set(partner_records(assist_matchdays, group))

    records = partner_records(matchdays, group)
    rows: list[schemas.PairLeaderRow] = []
    for (a, b), record in records.items():
        if record["days"] < min_matchdays:
            continue
        rate = win_rate(record["points"], record["matches"], group) or 0.0
        expected = (overall.get(a, 0.0) + overall.get(b, 0.0)) / 2
        rows.append(schemas.PairLeaderRow(
            player_a_id=a,
            player_a=names.get(a, "?"),
            player_b_id=b,
            player_b=names.get(b, "?"),
            matchdays=record["days"],
            win_rate=rate,
            expected=expected,
            delta=rate - expected,
            assists_a_to_b=assists.get((a, b), 0) if (a, b) in assist_pairs else None,
            assists_b_to_a=assists.get((b, a), 0) if (a, b) in assist_pairs else None,
        ))
    together = sorted(rows, key=lambda r: (-r.delta, -r.matchdays, r.player_a, r.player_b))
    apart = sorted(rows, key=lambda r: (r.delta, r.matchdays, r.player_a, r.player_b))
    return schemas.PairLeaderboard(
        together=together[:limit],
        apart=apart[:limit],
        assists=_assist_links(assists, names)[:limit],
        assist_matchdays=len(assist_matchdays),
        min_matchdays=min_matchdays,
        by_matchdays=count_by_matchdays(record["days"] for record in records.values()),
    )


def _rivalry_row(pair: tuple[int, int], row: Meeting, names: dict[int, str],
                 group: models.Group) -> schemas.RivalryRow:
    first, second = pair
    record = Results(wins=row.wins, draws=row.draws, losses=row.losses)
    ours, theirs = record_points(record, group), record_points(flipped(record), group)
    if theirs > ours or (theirs == ours and names.get(second, "") < names.get(first, "")):
        first, second, record = second, first, flipped(record)
    return schemas.RivalryRow(
        leader_id=first, leader=names.get(first, "?"),
        trailer_id=second, trailer=names.get(second, "?"),
        matchdays=len(row.days), matches=row.matches, **asdict(record),
        win_rate=win_rate(record_points(record, group), row.matches, group) or 0.0,
    )


def compute_rivalries(db: DBSession, group: models.Group, min_matchdays: int, limit: int,
                      period: schemas.Period) -> schemas.RivalryBoard:
    matchdays = selected_matchdays(db, group.id, period).matchdays
    names = player_names(db, group.id)
    meetings = head_to_heads(matchdays)
    rows = [
        _rivalry_row(pair, row, names, group)
        for pair, row in meetings.items()
        if len(row.days) >= min_matchdays
    ]
    lopsided = sorted(rows, key=lambda r: (-r.win_rate, -r.matches, r.leader, r.trailer))
    classics = sorted(rows, key=lambda r: (-r.matches, abs(r.wins - r.losses), r.leader, r.trailer))
    balanced = sorted(
        rows,
        key=lambda r: (abs(r.wins - r.losses) / r.matches, -r.matches, r.leader, r.trailer),
    )
    return schemas.RivalryBoard(
        lopsided=lopsided[:limit], classics=classics[:limit], balanced=balanced[:limit],
        min_matchdays=min_matchdays,
        by_matchdays=count_by_matchdays(len(row.days) for row in meetings.values()),
    )


def _combo_side(
    match: models.Match,
    sides: dict[int, list[int]],
    together: list[int],
    against: list[int],
) -> int | None:
    if not together:
        return None
    for team_id, player_ids in sides.items():
        opponents = sides[opponent_of(match, team_id)]
        if all(pid in player_ids for pid in together) and all(pid in opponents for pid in against):
            return team_id
    return None


def _credit_side(
    records: dict[int, SideRecord],
    player_ids: list[int],
    matchday: models.Matchday,
    scored: int,
    conceded: int,
) -> None:
    for pid in player_ids:
        records[pid].add_match(matchday, scored, conceded)


def _credit_combo_goals(
    records: dict[int, SideRecord],
    matchday: models.Matchday,
    match: models.Match,
) -> None:
    if not matchday.covers_scorers:
        return
    for goal in match.goals:
        if goal.player_id in records:
            if goal.own_goal:
                records[goal.player_id].own_goals += 1
            else:
                records[goal.player_id].goals += 1
        if matchday.covers_assists and goal.assist_player_id in records:
            records[goal.assist_player_id].assists += 1


class _ComboTally(NamedTuple):
    days: list[models.Matchday]
    records: dict[int, SideRecord]
    links: dict[tuple[int, int], int]


def _combo_tally(matchdays: list[models.Matchday], group: models.Group,
                 together: list[int], against: list[int]) -> _ComboTally:
    records = {pid: SideRecord() for pid in [*together, *against]}
    days: list[models.Matchday] = []
    assist_matches: list[models.Match] = []
    for matchday in matchdays:
        played: list[models.Match] = []
        for match, sides in played_matches(matchday):
            our_team = _combo_side(match, sides, together, against)
            if our_team is None:
                continue
            ours, theirs = scores(match, at_home=match.home_team_id == our_team)
            _credit_side(records, together, matchday, ours, theirs)
            _credit_side(records, against, matchday, theirs, ours)
            _credit_combo_goals(records, matchday, match)
            played.append(match)
        if played:
            days.append(matchday)
            if matchday.covers_assists:
                assist_matches.extend(played)
    for record in records.values():
        record.points = record_points(record, group)
    links = {
        pair: count for pair, count in _assist_counts(assist_matches).items()
        if pair[0] in records and pair[1] in records
    }
    return _ComboTally(days, records, links)


def _combo_players(combo: _ComboTally, group: models.Group, names: dict[int, str],
                   period_matchdays: int) -> list[schemas.PlayerRow]:
    day_agg, history = aggregate(combo.days, group)
    coverage = tracking_coverage(combo.days)
    return [
        player_row(
            pid,
            names.get(pid, "?"),
            replace(day_agg.get(pid, Bucket()), **asdict(record)),
            group,
            history.get(pid, []),
            len(combo.days),
            coverage,
            period_matchdays=period_matchdays,
        )
        for pid, record in combo.records.items()
    ]


def compute_combo(db: DBSession, group: models.Group, body: schemas.ComboIn) -> schemas.ComboOut:
    period = schemas.Period(body.date_from, body.date_to, body.matchday_type)
    matchdays = selected_matchdays(db, group.id, period).matchdays
    names = player_names(db, group.id)
    together, against = body.together, body.against
    if any(pid not in names for pid in [*together, *against]):
        raise players.player_not_found()
    combo = _combo_tally(matchdays, group, together, against)
    ours = combo.records[together[0]] if together else SideRecord()
    return schemas.ComboOut(
        matchdays=len(combo.days),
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
    assist_days = 0

    for matchday in matchdays:
        goals = count_goals(matchday.matches)
        assists = count_assists(matchday.matches) if matchday.covers_assists else None
        assist_days += matchday.covers_assists
        matches = len(matchday.matches)
        players = len(present_players(matchday))
        for match in matchday.matches:
            high = max(match.home_score, match.away_score)
            low = min(match.home_score, match.away_score)
            scorelines[(high, low)] += 1
        total_matches += matches
        total_goals += goals
        total_assists += assists or 0
        points.append(schemas.TimelinePoint(
            date=matchday.date,
            matches=matches,
            goals=goals,
            assists=assists,
            goals_per_match=(goals / matches) if matches else 0.0,
            players=players,
            single_match=is_single_match(matchday),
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
        assists_per_matchday=(total_assists / assist_days) if assist_days else None,
    )
