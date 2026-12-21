import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from itertools import accumulate
from typing import NamedTuple, TypeVar

from sqlalchemy.orm import selectinload
from sqlmodel import Session as DBSession
from sqlmodel import select

from . import models, players, schemas
from .standings import (
    Results,
    appearances,
    champion_team_id,
    count_assists,
    count_goals,
    flipped,
    goalkeeper_appearances,
    head_to_heads,
    opponent_of,
    partner_records,
    played_matches,
    ranked_tallies,
    record_points,
    result_points,
    scores,
    tally,
    win_rate,
)

RECENT_MATCHDAYS = 5
QUALIFYING_SHARE = Fraction(1, 3)

Number = TypeVar("Number", int, float)


@dataclass(slots=True)
class SideRecord(Results):
    matches: int = 0
    points: int = 0
    goals: int = 0
    own_goals: int = 0
    assists: int = 0
    team_goals: int = 0
    goals_conceded: int = 0
    scorer_matches: int = 0
    scorer_team_goals: int = 0
    assist_matches: int = 0
    assist_team_goals: int = 0

    def add_match(self, matchday: models.Matchday, ours: int, theirs: int) -> None:
        self.matches += 1
        self.add_result(ours, theirs)
        self.team_goals += ours
        self.goals_conceded += theirs
        if matchday.covers_scorers:
            self.scorer_matches += 1
            self.scorer_team_goals += ours
        if matchday.covers_assists:
            self.assist_matches += 1
            self.assist_team_goals += ours


@dataclass(slots=True)
class Bucket(SideRecord):
    matchdays: int = 0
    scorer_matchdays: int = 0
    assist_matchdays: int = 0
    mvp_count: int = 0
    titles: int = 0
    top_scorer_matchdays: int = 0
    top_assister_matchdays: int = 0
    top_contributor_matchdays: int = 0


@dataclass(slots=True)
class _DayEntry:
    index: int
    matchday_id: int
    date: date
    team_name: str
    points: int
    played: int
    wins: int
    draws: int
    losses: int
    win_rate: float
    champion: bool
    position: int
    teams: int
    goals: int | None
    assists: int | None
    mvp: bool
    single_match: bool
    conceded: list[int]
    in_goal: list[tuple[int, int]]


def player_names(db: DBSession, group_id: int) -> dict[int, str]:
    rows = db.exec(select(models.Player).where(models.Player.group_id == group_id)).all()
    return {p.id: p.name for p in rows}


def active_matchdays(db: DBSession, group_id: int, date_from=None,
                     date_to=None) -> list[models.Matchday]:
    filters = [models.Matchday.group_id == group_id]
    if date_from is not None:
        filters.append(models.Matchday.date >= date_from)
    if date_to is not None:
        filters.append(models.Matchday.date <= date_to)
    return list(
        db.exec(
            select(models.Matchday)
            .where(*filters)
            .order_by(models.Matchday.date, models.Matchday.id)
            .options(
                selectinload(models.Matchday.teams).selectinload(models.Team.members),
                selectinload(models.Matchday.matches).selectinload(models.Match.goals),
                selectinload(models.Matchday.matches).selectinload(models.Match.lineup_changes),
            )
        ).all()
    )


def is_single_match(matchday: models.Matchday) -> bool:
    return len(matchday.matches) == 1


class DaySelection(NamedTuple):
    matchdays: list[models.Matchday]
    summary: schemas.MatchdayTypesOut


def select_days(matchdays: list[models.Matchday], period: schemas.Period) -> DaySelection:
    matchdays = [
        matchday for matchday in matchdays
        if (period.date_from is None or matchday.date >= period.date_from)
        and (period.date_to is None or matchday.date <= period.date_to)
    ]
    single = sum(1 for matchday in matchdays if is_single_match(matchday))
    winner_stays_on = len(matchdays) - single
    resolved = period.matchday_type or ("winner_stays_on" if winner_stays_on else "all")
    chosen = matchdays if resolved == "all" else [
        matchday for matchday in matchdays
        if is_single_match(matchday) == (resolved == "single")
    ]
    return DaySelection(chosen, schemas.MatchdayTypesOut(
        matchday_type=resolved, winner_stays_on_matchdays=winner_stays_on, single_match_matchdays=single,
    ))


def selected_matchdays(db: DBSession, group_id: int, period: schemas.Period) -> DaySelection:
    return select_days(active_matchdays(db, group_id, period.date_from, period.date_to), period)


def tracking_coverage(matchdays: list[models.Matchday]) -> schemas.TrackingCoverage:
    scorer_matchdays = sum(1 for matchday in matchdays if matchday.covers_scorers)
    assist_matchdays = sum(1 for matchday in matchdays if matchday.covers_assists)
    return schemas.TrackingCoverage(
        scorer_matchdays=scorer_matchdays,
        assist_matchdays=assist_matchdays,
        min_qualifying_scorer_matchdays=min_qualifying_matchdays(scorer_matchdays),
        min_qualifying_assist_matchdays=min_qualifying_matchdays(assist_matchdays),
    )


def matchday_goals(matchday: models.Matchday) -> dict[int, int]:
    counts: dict[int, int] = defaultdict(int)
    for match in matchday.matches:
        for goal in match.goals:
            if not goal.own_goal:
                counts[goal.player_id] += 1
    return counts


def day_leaders(counts: dict[int, int]) -> list[int]:
    best = max(counts.values(), default=0)
    return [pid for pid, count in counts.items() if count == best] if best > 0 else []


def matchday_assists(matchday: models.Matchday) -> dict[int, int]:
    counts: dict[int, int] = defaultdict(int)
    for match in matchday.matches:
        for goal in match.goals:
            if goal.assist_player_id is not None:
                counts[goal.assist_player_id] += 1
    return counts


def _personal_record(
    played: list[tuple[models.Match, int]],
    matchday: models.Matchday,
    group: models.Group,
) -> tuple[SideRecord, list[int]]:
    record = SideRecord()
    conceded: list[int] = []
    for match, team_id in played:
        ours, theirs = scores(match, at_home=team_id == match.home_team_id)
        record.add_match(matchday, ours, theirs)
        conceded.append(theirs)
    record.points = record_points(record, group)
    return record, conceded


def _credit_teams(agg: dict[int, Bucket], history: dict[int, list[_DayEntry]], index: int,
                  matchday: models.Matchday, group: models.Group,
                  goals: dict[int, int], assists: dict[int, int]) -> None:
    tallies = tally(matchday, group)
    champion = champion_team_id(tallies, group)
    positions = {
        row.team.id: position
        for position, row in enumerate(ranked_tallies(tallies, group), start=1)
    }
    team_names = {team.id: team.name for team in matchday.teams}
    lineup_team = {
        member.player_id: team.id
        for team in matchday.teams
        for member in team.members
    }
    played = appearances(matchday)
    kept = goalkeeper_appearances(matchday, played)
    completers = [pid for pid in played if pid not in lineup_team]
    for player_id in [*lineup_team, *completers]:
        own_matches = played.get(player_id, [])
        team_id = lineup_team[player_id] if player_id in lineup_team else own_matches[0][1]
        record, conceded = _personal_record(own_matches, matchday, group)
        is_champion = (
            champion is not None
            and player_id in lineup_team
            and team_id == champion
        )
        bucket = agg[player_id]
        bucket.matchdays += 1
        bucket.matches += record.matches
        bucket.wins += record.wins
        bucket.draws += record.draws
        bucket.losses += record.losses
        bucket.points += record.points
        bucket.team_goals += record.team_goals
        bucket.goals_conceded += record.goals_conceded
        bucket.scorer_matches += record.scorer_matches
        bucket.scorer_team_goals += record.scorer_team_goals
        bucket.assist_matches += record.assist_matches
        bucket.assist_team_goals += record.assist_team_goals
        bucket.scorer_matchdays += matchday.covers_scorers
        bucket.assist_matchdays += matchday.covers_assists
        if is_champion:
            bucket.titles += 1
        history[player_id].append(_DayEntry(
            index=index,
            matchday_id=matchday.id,
            date=matchday.date,
            team_name=team_names[team_id],
            points=record.points,
            played=record.matches,
            wins=record.wins,
            draws=record.draws,
            losses=record.losses,
            win_rate=win_rate(record.points, record.matches, group) or 0.0,
            champion=is_champion,
            position=positions[team_id],
            teams=len(positions),
            goals=goals.get(player_id, 0) if matchday.covers_scorers else None,
            assists=assists.get(player_id, 0) if matchday.covers_assists else None,
            mvp=matchday.mvp_player_id == player_id,
            single_match=is_single_match(matchday),
            conceded=conceded,
            in_goal=[
                scores(match, at_home=team_id == match.home_team_id)
                for match, team_id in kept.get(player_id, [])
            ],
        ))


def _credit_individuals(agg: dict[int, Bucket], matchday: models.Matchday,
                        goals: dict[int, int], assists: dict[int, int]) -> None:
    contributions: dict[int, int] = defaultdict(int)
    for pid, count in goals.items():
        agg[pid].goals += count
        contributions[pid] += count
    for pid, count in assists.items():
        agg[pid].assists += count
        contributions[pid] += count
    if matchday.covers_scorers:
        for match in matchday.matches:
            for goal in match.goals:
                if goal.own_goal:
                    agg[goal.player_id].own_goals += 1
    if matchday.mvp_player_id:
        agg[matchday.mvp_player_id].mvp_count += 1
    for pid in day_leaders(goals):
        agg[pid].top_scorer_matchdays += 1
    for pid in day_leaders(assists):
        agg[pid].top_assister_matchdays += 1
    if matchday.covers_assists:
        for pid in day_leaders(contributions):
            agg[pid].top_contributor_matchdays += 1


def aggregate(matchdays: list[models.Matchday], group: models.Group
               ) -> tuple[dict[int, Bucket], dict[int, list[_DayEntry]]]:
    agg: dict[int, Bucket] = defaultdict(Bucket)
    history: dict[int, list[_DayEntry]] = defaultdict(list)
    for index, matchday in enumerate(matchdays):
        goals = matchday_goals(matchday) if matchday.covers_scorers else {}
        assists = matchday_assists(matchday) if matchday.covers_assists else {}
        _credit_teams(agg, history, index, matchday, group, goals, assists)
        _credit_individuals(agg, matchday, goals, assists)
    return dict(agg), dict(history)


class _Totals(NamedTuple):
    points: int = 0
    matches: int = 0
    matchdays: int = 0
    goals: int = 0
    assists: int = 0
    scorer_matches: int = 0
    scorer_matchdays: int = 0
    assist_matches: int = 0
    assist_matchdays: int = 0


def _add_day(totals: _Totals, entry: _DayEntry) -> _Totals:
    scorer_day = entry.goals is not None
    assist_day = entry.assists is not None
    return _Totals(
        points=totals.points + entry.points,
        matches=totals.matches + entry.played,
        matchdays=totals.matchdays + 1,
        goals=totals.goals + (entry.goals or 0),
        assists=totals.assists + (entry.assists or 0),
        scorer_matches=totals.scorer_matches + entry.played * scorer_day,
        scorer_matchdays=totals.scorer_matchdays + scorer_day,
        assist_matches=totals.assist_matches + entry.played * assist_day,
        assist_matchdays=totals.assist_matchdays + assist_day,
    )


def running_totals(entries: list[_DayEntry]) -> list[_Totals]:
    return list(accumulate(entries, _add_day, initial=_Totals()))


def _streaks(entries: list[_DayEntry]) -> tuple[int, int]:
    current = 0
    for entry in reversed(entries):
        if entry.champion:
            current += 1
        else:
            break
    best = 0
    run = 0
    for entry in entries:
        run = run + 1 if entry.champion else 0
        best = max(best, run)
    return current, best


def _longest_clean_run(conceded: Iterable[int]) -> int:
    best = run = 0
    for goals in conceded:
        run = run + 1 if goals == 0 else 0
        best = max(best, run)
    return best


def _best_clean_sheet_streak(entries: list[_DayEntry]) -> int:
    return _longest_clean_run(goals for entry in entries for goals in entry.conceded)


def goalkeeping_record(
    entries: list[_DayEntry],
    group: models.Group,
) -> schemas.GoalkeepingOut | None:
    kept = [score for entry in entries for score in entry.in_goal]
    if not kept:
        return None
    record = Results()
    for ours, theirs in kept:
        record.add_result(ours, theirs)
    conceded = [theirs for _, theirs in kept]
    matches = len(kept)
    clean_sheets = conceded.count(0)
    return schemas.GoalkeepingOut(
        matchdays=sum(1 for entry in entries if entry.in_goal),
        matches=matches,
        wins=record.wins,
        draws=record.draws,
        losses=record.losses,
        win_rate=win_rate(record_points(record, group), matches, group) or 0.0,
        goals_conceded=sum(conceded),
        goals_conceded_per_match=sum(conceded) / matches,
        clean_sheets=clean_sheets,
        clean_sheet_rate=clean_sheets / matches,
        best_clean_sheet_streak=_longest_clean_run(conceded),
    )


def outfield_appearances(entries: list[_DayEntry]) -> tuple[int, int]:
    per_day = [entry.played - len(entry.in_goal) for entry in entries]
    return sum(1 for count in per_day if count > 0), sum(per_day)


def _current_run(entries: list[_DayEntry], hit) -> int:
    run = 0
    for entry in reversed(entries):
        if not hit(entry):
            break
        run += 1
    return run


def _presence_streak(entries: list[_DayEntry], total_matchdays: int) -> int:
    expected = total_matchdays - 1
    run = 0
    for entry in reversed(entries):
        if entry.index != expected:
            break
        run += 1
        expected -= 1
    return run


def _recent_form(entries: list[_DayEntry]) -> list[schemas.FormEntry]:
    return [schemas.FormEntry.model_validate(entry, from_attributes=True)
            for entry in entries[-RECENT_MATCHDAYS:]]


def _recent_rate(entries: list[_DayEntry], group: models.Group) -> float | None:
    window = entries[-RECENT_MATCHDAYS:]
    return win_rate(sum(entry.points for entry in window),
                     sum(entry.played for entry in window), group)


def min_qualifying_matchdays(total_matchdays: int) -> int:
    return math.ceil(total_matchdays * QUALIFYING_SHARE)


def _ratio(value: int, total: int) -> float:
    return (value / total) if total else 0.0


def _share(value: int, total: int) -> float | None:
    return (value / total) if total else None


def _covered(value: Number, covered: int) -> Number | None:
    return value if covered else None


def _sum_covered(first: Number | None, second: Number | None) -> Number | None:
    return None if first is None else first + (second or 0)


def bucket_rate(bucket: SideRecord, group: models.Group) -> float:
    return win_rate(bucket.points, bucket.matches, group) or 0.0


def player_row(
    pid: int,
    name: str,
    bucket: Bucket,
    group: models.Group,
    entries: list[_DayEntry],
    total_matchdays: int,
    coverage: schemas.TrackingCoverage,
    ranks: tuple[int | None, int | None] = (None, None),
    period_matchdays: int | None = None,
    goalkeeping: schemas.GoalkeepingOut | None = None,
    outfield: tuple[int, int] | None = None,
    lines: list[str] | None = None,
) -> schemas.PlayerRow:
    days = bucket.matchdays
    matches = bucket.matches
    outfield_days, outfield_matches = outfield or (days, matches)
    team_goals = bucket.team_goals
    goal_difference = team_goals - bucket.goals_conceded
    scorer_days, scorer_matches = bucket.scorer_matchdays, bucket.scorer_matches
    assist_days, assist_matches = bucket.assist_matchdays, bucket.assist_matches
    goals = _covered(bucket.goals, scorer_days)
    assists = _covered(bucket.assists, assist_days)
    goals_per_matchday = _covered(_ratio(bucket.goals, scorer_days), scorer_days)
    assists_per_matchday = _covered(_ratio(bucket.assists, assist_days), assist_days)
    goals_per_match = _covered(_ratio(bucket.goals, scorer_matches), scorer_days)
    assists_per_match = _covered(_ratio(bucket.assists, assist_matches), assist_days)
    goal_share = _share(bucket.goals, bucket.scorer_team_goals)
    assist_share = _share(bucket.assists, bucket.assist_team_goals)
    scorer_entries = [entry for entry in entries if entry.goals is not None]
    current_streak, best_streak = _streaks(entries)
    return schemas.PlayerRow(
        player_id=pid,
        name=name,
        matchdays=days,
        matches=matches,
        wins=bucket.wins,
        draws=bucket.draws,
        losses=bucket.losses,
        points=bucket.points,
        win_rate=bucket_rate(bucket, group),
        scorer_matchdays=scorer_days,
        scorer_matches=scorer_matches,
        scorer_team_goals=bucket.scorer_team_goals,
        assist_matchdays=assist_days,
        assist_matches=assist_matches,
        assist_team_goals=bucket.assist_team_goals,
        goals=goals,
        own_goals=_covered(bucket.own_goals, scorer_days),
        own_goals_per_match=_covered(_ratio(bucket.own_goals, scorer_matches), scorer_days),
        own_goals_per_matchday=_covered(_ratio(bucket.own_goals, scorer_days), scorer_days),
        assists=assists,
        contributions=_sum_covered(goals, assists),
        goals_per_matchday=goals_per_matchday,
        assists_per_matchday=assists_per_matchday,
        contributions_per_matchday=_sum_covered(goals_per_matchday, assists_per_matchday),
        goals_per_match=goals_per_match,
        assists_per_match=assists_per_match,
        contributions_per_match=_sum_covered(goals_per_match, assists_per_match),
        team_goals=team_goals,
        team_goals_per_match=_ratio(team_goals, matches),
        team_goals_per_matchday=_ratio(team_goals, days),
        goals_conceded=bucket.goals_conceded,
        goals_conceded_per_match=_ratio(bucket.goals_conceded, matches),
        goals_conceded_per_matchday=_ratio(bucket.goals_conceded, days),
        goal_difference=goal_difference,
        goal_difference_per_match=_ratio(goal_difference, matches),
        goal_difference_per_matchday=_ratio(goal_difference, days),
        goal_share=goal_share,
        assist_share=assist_share,
        contribution_share=_sum_covered(goal_share, assist_share),
        mvp_count=bucket.mvp_count,
        top_scorer_matchdays=_covered(bucket.top_scorer_matchdays, scorer_days),
        top_assister_matchdays=_covered(bucket.top_assister_matchdays, assist_days),
        top_contributor_matchdays=_covered(bucket.top_contributor_matchdays, assist_days),
        titles=bucket.titles,
        title_rate=_ratio(bucket.titles, days),
        presence=_ratio(days, total_matchdays if period_matchdays is None else period_matchdays),
        qualified=days >= min_qualifying_matchdays(total_matchdays),
        scorer_qualified=scorer_days >= max(1, coverage.min_qualifying_scorer_matchdays),
        assist_qualified=assist_days >= max(1, coverage.min_qualifying_assist_matchdays),
        recent_win_rate=_recent_rate(entries, group),
        title_streak=current_streak,
        best_title_streak=best_streak,
        matches_per_matchday=_ratio(matches, days),
        outfield_matchdays=outfield_days,
        outfield_matches=outfield_matches,
        outfield_matches_per_matchday=_ratio(outfield_matches, outfield_days),
        recent_form=_recent_form(entries),
        goal_streak=_covered(_current_run(scorer_entries, lambda e: e.goals > 0), scorer_days),
        goal_drought=_covered(_current_run(scorer_entries, lambda e: e.goals == 0), scorer_days),
        best_clean_sheet_streak=_best_clean_sheet_streak(entries),
        presence_streak=_presence_streak(entries, total_matchdays),
        absent_matchdays=(total_matchdays - 1 - entries[-1].index) if entries else total_matchdays,
        rank=ranks[0],
        previous_rank=ranks[1],
        goalkeeping=goalkeeping,
        lines=lines,
    )


def _win_rate_ranks(agg: dict[int, Bucket], total_matchdays: int,
                    group: models.Group) -> dict[int, int]:
    minimum = min_qualifying_matchdays(total_matchdays)
    rates = []
    for pid, bucket in agg.items():
        rate = win_rate(bucket.points, bucket.matches, group)
        if bucket.matchdays >= minimum and rate is not None:
            rates.append((rate, pid))
    rates.sort(reverse=True)
    ranks: dict[int, int] = {}
    for index, (rate, pid) in enumerate(rates):
        tied = index > 0 and rate == rates[index - 1][0]
        ranks[pid] = ranks[rates[index - 1][1]] if tied else index + 1
    return ranks


class _Snapshot(NamedTuple):
    matchdays: list[models.Matchday]
    agg: dict[int, Bucket]
    history: dict[int, list[_DayEntry]]
    ranks: dict[int, int]


def _snapshot(matchdays: list[models.Matchday], group: models.Group,
              dropped: int = 0) -> _Snapshot:
    days = matchdays[:max(len(matchdays) - dropped, 0)]
    agg, history = aggregate(days, group)
    return _Snapshot(days, agg, history, _win_rate_ranks(agg, len(days), group))


def _ranking(
    current: _Snapshot,
    previous_ranks: dict[int, int],
    group: models.Group,
    names: dict[int, str],
    lines: dict[int, list[str]],
    *,
    with_goalkeeping: bool,
) -> list[schemas.PlayerRow]:
    total = len(current.matchdays)
    coverage = tracking_coverage(current.matchdays)
    ranking = [
        player_row(
            pid,
            names.get(pid, "?"),
            bucket,
            group,
            current.history.get(pid, []),
            total,
            coverage,
            (current.ranks.get(pid), previous_ranks.get(pid)),
            goalkeeping=(
                goalkeeping_record(current.history.get(pid, []), group)
                if with_goalkeeping
                else None
            ),
            outfield=outfield_appearances(current.history.get(pid, [])),
            lines=lines.get(pid, []),
        )
        for pid, bucket in current.agg.items()
    ]
    ranking.sort(
        key=lambda r: (not r.qualified, -r.win_rate, -r.points, -(r.goals or 0), r.name),
    )
    return ranking


def compute_stats(db: DBSession, group: models.Group, period: schemas.Period, *,
                  matchdays: list[models.Matchday] | None = None,
                  names: dict[int, str] | None = None) -> schemas.StatsOut:
    if matchdays is None:
        matchdays = active_matchdays(db, group.id, period.date_from, period.date_to)
    matchdays, days = select_days(matchdays, period)
    if names is None:
        names = player_names(db, group.id)
    total = len(matchdays)
    current = _snapshot(matchdays, group)
    previous = _snapshot(matchdays, group, dropped=1)
    matches = [match for m in matchdays for match in m.matches]
    draws = sum(1 for match in matches if match.home_score == match.away_score)
    lines = players.lines_by_player(db, current.agg)
    ranking = _ranking(current, previous.ranks, group, names, lines, with_goalkeeping=True)
    previous_ranking = (
        _ranking(previous, {}, group, names, lines, with_goalkeeping=False) if total > 1 else []
    )

    return schemas.StatsOut(
        matchday_types=days,
        coverage=tracking_coverage(current.matchdays),
        previous_coverage=tracking_coverage(previous.matchdays),
        ranking=ranking,
        previous_ranking=previous_ranking,
        total_matchdays=total,
        min_qualifying_matchdays=min_qualifying_matchdays(total),
        total_matches=len(matches),
        total_goals=count_goals(matches),
        total_assists=count_assists(
            match for m in matchdays if m.covers_assists for match in m.matches
        ),
        draw_rate=(draws / len(matches)) if matches else 0.0,
        first_date=matchdays[0].date if matchdays else None,
        last_date=matchdays[-1].date if matchdays else None,
    )


RATE_DECIMALS = 4


def _rounded_rate(totals: _Totals, group: models.Group) -> float | None:
    rate = win_rate(totals.points, totals.matches, group)
    return None if rate is None else round(rate, RATE_DECIMALS)


def compute_evolution(db: DBSession, group: models.Group, period: schemas.Period, *,
                      matchdays: list[models.Matchday] | None = None,
                      names: dict[int, str] | None = None) -> schemas.EvolutionOut:
    if matchdays is None:
        matchdays = active_matchdays(db, group.id, period.date_from, period.date_to)
    matchdays = select_days(matchdays, period).matchdays
    if names is None:
        names = player_names(db, group.id)
    dates = [m.date for m in matchdays]
    _, history = aggregate(matchdays, group)
    out: list[schemas.EvolutionSeries] = []
    for pid, entries in history.items():
        after = {entry.index: totals
                 for entry, totals in zip(entries, running_totals(entries)[1:])}
        running: list[_Totals] = []
        totals = _Totals()
        for index in range(len(dates)):
            totals = after.get(index, totals)
            running.append(totals)
        out.append(schemas.EvolutionSeries(
            player_id=pid,
            name=names.get(pid, "?"),
            matchdays=totals.matchdays,
            win_rate=[_rounded_rate(day, group) for day in running],
            goals=[_covered(day.goals, day.scorer_matchdays) for day in running],
            assists=[_covered(day.assists, day.assist_matchdays) for day in running],
            scorer_matches=[day.scorer_matches for day in running],
            scorer_matchdays=[day.scorer_matchdays for day in running],
            assist_matches=[day.assist_matches for day in running],
            assist_matchdays=[day.assist_matchdays for day in running],
        ))
    out.sort(key=lambda s: (-(s.win_rate[-1] or 0) if s.win_rate else 0, s.name))
    return schemas.EvolutionOut(dates=dates, series=out)


@dataclass(slots=True)
class _PairRecord:
    days: int = 0
    matches: int = 0
    points: int = 0


def _player_totals(matchdays: list[models.Matchday], group: models.Group,
                   player_id: int) -> _PairRecord:
    total = _PairRecord()
    for matchday in matchdays:
        played = appearances(matchday).get(player_id)
        if not played:
            continue
        total.days += 1
        for match, team_id in played:
            ours, theirs = scores(match, at_home=team_id == match.home_team_id)
            total.matches += 1
            total.points += result_points(ours, theirs, group)
    return total


def _days_facing_only(matchdays: list[models.Matchday], player_id: int) -> Counter[int]:
    days: Counter[int] = Counter()
    for matchday in matchdays:
        foes = [
            set(sides[opponent_of(match, team_id)])
            for match, sides in played_matches(matchday)
            for team_id, player_ids in sides.items()
            if player_id in player_ids
        ]
        if foes:
            days.update(set.intersection(*foes))
    return days


def _partners(matchdays: list[models.Matchday], group: models.Group,
              player_id: int) -> dict[int, _PairRecord]:
    return {
        (second if first == player_id else first): _PairRecord(**record)
        for (first, second), record in partner_records(matchdays, group).items()
        if player_id in (first, second)
    }


def _opponents(matchdays: list[models.Matchday], group: models.Group,
               player_id: int) -> dict[int, _PairRecord]:
    opponents: dict[int, _PairRecord] = {}
    for (first, second), meeting in head_to_heads(matchdays).items():
        if player_id not in (first, second):
            continue
        record = meeting if first == player_id else flipped(meeting)
        opponents[second if first == player_id else first] = _PairRecord(
            days=len(meeting.days), matches=meeting.matches,
            points=record_points(record, group),
        )
    return opponents


def count_by_matchdays(days: Iterable[int]) -> list[int]:
    counts = Counter(days)
    return [counts[n] for n in range(1, max(counts, default=0) + 1)]


def _pair_rows(together: dict[int, _PairRecord], total: _PairRecord,
               matchdays_without: dict[int, int], names: dict[int, str],
               group: models.Group, min_matchdays: int) -> list[schemas.PairRow]:
    rows: list[schemas.PairRow] = []
    for other, record in together.items():
        if record.days < min_matchdays:
            continue
        rate = win_rate(record.points, record.matches, group) or 0.0
        rate_without = win_rate(total.points - record.points, total.matches - record.matches,
                                group)
        rows.append(schemas.PairRow(
            player_id=other,
            name=names.get(other, "?"),
            matchdays=record.days,
            win_rate=rate,
            matchdays_without=matchdays_without[other],
            win_rate_without=rate_without,
            delta=(rate - rate_without) if rate_without is not None else None,
        ))
    rows.sort(key=lambda r: (-(r.delta if r.delta is not None else -9), -r.matchdays, r.name))
    return rows


def compute_player_detail(db: DBSession, group: models.Group, player_id: int,
                          min_matchdays: int, period: schemas.Period
                          ) -> schemas.PlayerDetailOut | None:
    player = db.get(models.Player, player_id)
    if not player or player.group_id != group.id:
        return None

    matchdays, days = selected_matchdays(db, group.id, period)
    names = player_names(db, group.id)
    current = _snapshot(matchdays, group)
    previous = _snapshot(matchdays, group, dropped=1)
    entries = current.history.get(player_id, [])
    summary = player_row(
        player_id,
        player.name,
        current.agg.get(player_id, Bucket()),
        group,
        entries,
        len(matchdays),
        tracking_coverage(matchdays),
        (current.ranks.get(player_id), previous.ranks.get(player_id)),
        goalkeeping=goalkeeping_record(entries, group),
        outfield=outfield_appearances(entries),
    )
    rows = [schemas.PlayerMatchdayRow.model_validate(entry, from_attributes=True)
            for entry in reversed(entries)]

    total = _player_totals(matchdays, group, player_id)
    partners = _partners(matchdays, group, player_id)
    opponents = _opponents(matchdays, group, player_id)
    facing_only = _days_facing_only(matchdays, player_id)
    return schemas.PlayerDetailOut(
        player_id=player_id,
        name=player.name,
        age=players.age_on(player.birth_date, date.today()),
        positions=players.positions_by_player(db, [player_id]).get(player_id, []),
        photo_version=players.photo_versions(db, [player_id]).get(player_id),
        matchday_types=days,
        coverage=tracking_coverage(matchdays),
        summary=summary,
        history=rows,
        partners=_pair_rows(
            partners, total, {other: total.days - r.days for other, r in partners.items()},
            names, group, min_matchdays,
        ),
        opponents=_pair_rows(
            opponents, total, {other: total.days - facing_only[other] for other in opponents},
            names, group, min_matchdays,
        ),
        min_matchdays=min_matchdays,
        partners_by_matchdays=count_by_matchdays(r.days for r in partners.values()),
        opponents_by_matchdays=count_by_matchdays(r.days for r in opponents.values()),
    )
