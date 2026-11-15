import math
import re
from collections import defaultdict
from collections.abc import Hashable, Iterable
from datetime import date
from itertools import groupby
from typing import NamedTuple

from sqlalchemy.orm import selectinload
from sqlmodel import Session as DBSession
from sqlmodel import func, select

from . import lineup, models, parser, players, schemas
from .security import new_token

MIN_PAIR_DAYS = 3
RECENT_MATCHDAYS = 5
QUALIFYING_SHARE = 0.4
QUALIFYING_MAX_MATCHDAYS = 3


def result_points(scored: int, conceded: int, group: models.Group) -> int:
    if scored > conceded:
        return group.win_points
    if scored < conceded:
        return group.loss_points
    return group.draw_points


def unique_slug(db: DBSession, name: str, group_id: int | None = None) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", parser.normalize(name)).strip("-") or "pelada"
    slug = base
    i = 2
    while True:
        taken = db.exec(select(models.Group).where(models.Group.slug == slug)).first()
        if not taken or taken.id == group_id:
            return slug
        slug = f"{base}-{i}"
        i += 1


def player_names(db: DBSession, group_id: int) -> dict[int, str]:
    rows = db.exec(select(models.Player).where(models.Player.group_id == group_id)).all()
    return {p.id: p.name for p in rows}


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
    points: dict[int, int] = defaultdict(int)
    played: dict[int, int] = defaultdict(int)
    rates: dict[int, dict[int, float]] = {}
    for matchday in sorted(matchdays, key=lambda m: (m.date, m.id)):
        members = [(team, member.player_id) for team in matchday.teams for member in team.members]
        rates[matchday.id] = {
            pid: rate for _, pid in members
            if (rate := _win_rate(points[pid], played[pid], group)) is not None
        }
        tallies = tally(matchday, group)
        for team, pid in members:
            points[pid] += tallies[team.id]["points"]
            played[pid] += tallies[team.id]["played"]
    return rates


def team_members(team: models.Team, group: models.Group,
                 roster: Roster) -> list[schemas.TeamMemberOut]:
    member_ids = [member.player_id for member in team.members]
    placements = lineup.place_team(team.matchday_id, member_ids, roster.preferences, roster.lines,
                                   group, roster.rates_before.get(team.matchday_id, {}))
    return [
        schemas.TeamMemberOut(
            player_id=player_id,
            name=roster.names.get(player_id, "?"),
            line=placements[player_id].line,
            position=placements[player_id].position,
            photo_version=roster.photos.get(player_id),
        )
        for player_id in sorted(member_ids, key=lambda pid: roster.names.get(pid, ""))
    ]


def venue_names(db: DBSession, group_id: int) -> dict[int, str]:
    rows = db.exec(select(models.Venue).where(models.Venue.group_id == group_id)).all()
    return {v.id: v.name for v in rows}


def group_counts(db: DBSession, group_ids: Iterable[int]) -> tuple[dict[int, int], dict[int, int]]:
    ids = list(group_ids)
    if not ids:
        return {}, {}
    matchdays = dict(
        db.exec(
            select(models.Matchday.group_id, func.count(models.Matchday.id))
            .where(models.Matchday.group_id.in_(ids))
            .group_by(models.Matchday.group_id)
        ).all()
    )
    players = dict(
        db.exec(
            select(models.Player.group_id, func.count(models.Player.id))
            .where(models.Player.group_id.in_(ids), models.Player.active == True)  # noqa: E712
            .group_by(models.Player.group_id)
        ).all()
    )
    return matchdays, players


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
            )
        ).all()
    )


def is_single_game(matchday: models.Matchday) -> bool:
    return len(matchday.matches) == 1


class DaySelection(NamedTuple):
    matchdays: list[models.Matchday]
    summary: schemas.DaysOut


def select_days(matchdays: list[models.Matchday],
                day_type: schemas.DayType | None) -> DaySelection:
    single = sum(1 for matchday in matchdays if is_single_game(matchday))
    rotation = len(matchdays) - single
    resolved = day_type or ("rotation" if rotation else "all")
    chosen = matchdays if resolved == "all" else [
        matchday for matchday in matchdays
        if is_single_game(matchday) == (resolved == "single")
    ]
    return DaySelection(chosen, schemas.DaysOut(
        day_type=resolved, rotation_matchdays=rotation, single_game_matchdays=single,
    ))


def selected_matchdays(db: DBSession, group_id: int, date_from=None, date_to=None,
                       day_type: schemas.DayType | None = None) -> DaySelection:
    return select_days(active_matchdays(db, group_id, date_from, date_to), day_type)


def _win_rate(points: int, played: int, group: models.Group) -> float | None:
    best = played * group.win_points
    return (points / best) if best else None


def _record_points(row: dict, group: models.Group) -> int:
    return (
        row["wins"] * group.win_points
        + row["draws"] * group.draw_points
        + row["losses"] * group.loss_points
    )


def _blank_tally() -> dict:
    return {
        "played": 0, "wins": 0, "draws": 0, "losses": 0,
        "goals_for": 0, "goals_against": 0, "points": 0, "win_rate": 0.0,
        "head_to_head": {},
    }


def _credit_head_to_head(row: dict, opponent_key: Hashable, scored: int, conceded: int,
                         group: models.Group) -> None:
    record = row["head_to_head"].setdefault(opponent_key, [0, 0])
    record[0] += result_points(scored, conceded, group)
    record[1] += scored - conceded


def tally_results(team_keys: Iterable[Hashable],
                  results: Iterable[tuple[Hashable, Hashable, int, int]],
                  group: models.Group) -> dict[Hashable, dict]:
    tallies = {key: _blank_tally() for key in team_keys}
    for home_key, away_key, home_score, away_score in results:
        home = tallies.get(home_key)
        away = tallies.get(away_key)
        if home is None or away is None:
            continue
        home["played"] += 1
        away["played"] += 1
        home["goals_for"] += home_score
        home["goals_against"] += away_score
        away["goals_for"] += away_score
        away["goals_against"] += home_score
        if home_score > away_score:
            home["wins"] += 1
            away["losses"] += 1
        elif home_score < away_score:
            home["losses"] += 1
            away["wins"] += 1
        else:
            home["draws"] += 1
            away["draws"] += 1
        _credit_head_to_head(home, away_key, home_score, away_score, group)
        _credit_head_to_head(away, home_key, away_score, home_score, group)
    for key, row in tallies.items():
        row["key"] = key
        row["points"] = _record_points(row, group)
        row["goal_diff"] = row["goals_for"] - row["goals_against"]
        row["win_rate"] = _win_rate(row["points"], row["played"], group) or 0.0
    return tallies


def tally(matchday: models.Matchday, group: models.Group) -> dict[int, dict]:
    tallies = tally_results(
        [team.id for team in matchday.teams],
        [(match.home_team_id, match.away_team_id, match.home_score, match.away_score)
         for match in matchday.matches],
        group,
    )
    for team in matchday.teams:
        tallies[team.id]["team"] = team
    return tallies


def _standing_key(row: dict, group: models.Group) -> tuple:
    primary = row["win_rate"] if group.standings_order == "win_rate" else row["points"]
    return (primary, row["goal_diff"], row["goals_for"])


def _head_to_head(row: dict, opponent: dict) -> tuple[int, int]:
    return tuple(row["head_to_head"].get(opponent["key"], (0, 0)))


def _ranked_blocks(tallies: dict[int, dict], group: models.Group) -> list[list[dict]]:
    order = sorted(tallies.values(), key=lambda row: _standing_key(row, group), reverse=True)
    blocks = [list(block) for _, block in groupby(order, key=lambda row: _standing_key(row, group))]
    for block in blocks:
        if len(block) != 2:
            continue
        first, second = block
        if _head_to_head(second, first) > _head_to_head(first, second):
            block.reverse()
    return blocks


def ranked_tallies(tallies: dict[int, dict], group: models.Group) -> list[dict]:
    return [row for block in _ranked_blocks(tallies, group) for row in block]


def champion_team_id(tallies: dict[int, dict], group: models.Group) -> int | None:
    blocks = _ranked_blocks(tallies, group)
    if not blocks or blocks[0][0]["played"] == 0:
        return None
    leaders = blocks[0]
    if len(leaders) > 2:
        return None
    if len(leaders) == 2:
        first, second = leaders
        if _head_to_head(first, second) == _head_to_head(second, first):
            return None
    return leaders[0]["team"].id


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


def _goal_mismatch(matchday: models.Matchday, group: models.Group) -> bool:
    if not group.track_scorers:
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
            team_id=row["team"].id,
            name=row["team"].name,
            color=row["team"].color,
            played=row["played"],
            wins=row["wins"],
            draws=row["draws"],
            losses=row["losses"],
            goals_for=row["goals_for"],
            goals_against=row["goals_against"],
            goal_diff=row["goal_diff"],
            points=row["points"],
            win_rate=row["win_rate"],
            members=team_members(row["team"], group, players_roster),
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
        total_goals=sum(m.home_score + m.away_score for m in matchday.matches),
        total_assists=sum(assists.values()),
        goal_mismatch=_goal_mismatch(matchday, group),
        single_game=is_single_game(matchday),
    )


def goals_in_order(match: models.Match) -> list[models.Goal]:
    return sorted(match.goals, key=lambda g: g.id or 0)


def _blank_bucket() -> dict:
    return {
        "matchdays": 0, "matches": 0, "wins": 0, "draws": 0, "losses": 0,
        "points": 0, "goals": 0, "own_goals": 0, "assists": 0,
        "mvp_count": 0, "titles": 0, "team_goals": 0, "goals_conceded": 0,
        "top_scorer_days": 0, "top_assister_days": 0, "top_contributor_days": 0,
    }


def _credit_teams(agg: dict[int, dict], history: dict[int, list[dict]], index: int,
                  matchday: models.Matchday, group: models.Group,
                  goals: dict[int, int], assists: dict[int, int]) -> None:
    tallies = tally(matchday, group)
    champion = champion_team_id(tallies, group)
    conceded: dict[int, list[int]] = defaultdict(list)
    for match in sorted(matchday.matches, key=lambda m: (m.sort_index, m.id or 0)):
        conceded[match.home_team_id].append(match.away_score)
        conceded[match.away_team_id].append(match.home_score)
    positions = {
        row["team"].id: position
        for position, row in enumerate(ranked_tallies(tallies, group), start=1)
    }
    for team in matchday.teams:
        row = tallies[team.id]
        is_champion = champion is not None and team.id == champion
        for member in team.members:
            bucket = agg[member.player_id]
            bucket["matchdays"] += 1
            bucket["matches"] += row["played"]
            bucket["wins"] += row["wins"]
            bucket["draws"] += row["draws"]
            bucket["losses"] += row["losses"]
            bucket["points"] += row["points"]
            bucket["team_goals"] += row["goals_for"]
            bucket["goals_conceded"] += row["goals_against"]
            if is_champion:
                bucket["titles"] += 1
            history[member.player_id].append({
                "index": index,
                "matchday_id": matchday.id,
                "date": matchday.date,
                "team_name": team.name,
                "points": row["points"],
                "played": row["played"],
                "wins": row["wins"],
                "draws": row["draws"],
                "losses": row["losses"],
                "win_rate": row["win_rate"],
                "champion": is_champion,
                "position": positions[team.id],
                "teams": len(positions),
                "goals": goals.get(member.player_id, 0),
                "assists": assists.get(member.player_id, 0),
                "mvp": matchday.mvp_player_id == member.player_id,
                "single_game": is_single_game(matchday),
                "conceded": conceded[team.id],
            })


def _credit_individuals(agg: dict[int, dict], matchday: models.Matchday,
                        goals: dict[int, int], assists: dict[int, int]) -> None:
    for match in matchday.matches:
        for goal in match.goals:
            key = "own_goals" if goal.own_goal else "goals"
            agg[goal.player_id][key] += 1
            if goal.assist_player_id is not None:
                agg[goal.assist_player_id]["assists"] += 1
    if matchday.mvp_player_id:
        agg[matchday.mvp_player_id]["mvp_count"] += 1

    contributions: dict[int, int] = defaultdict(int)
    for source in (goals, assists):
        for pid, count in source.items():
            contributions[pid] += count
    for key, counts in (("top_scorer_days", goals), ("top_assister_days", assists),
                        ("top_contributor_days", contributions)):
        for pid in day_leaders(counts):
            agg[pid][key] += 1


def _aggregate(matchdays: list[models.Matchday],
               group: models.Group) -> tuple[dict[int, dict], dict[int, list[dict]]]:
    agg: dict[int, dict] = defaultdict(_blank_bucket)
    history: dict[int, list[dict]] = defaultdict(list)
    for index, matchday in enumerate(matchdays):
        goals = matchday_goals(matchday)
        assists = matchday_assists(matchday)
        _credit_teams(agg, history, index, matchday, group, goals, assists)
        _credit_individuals(agg, matchday, goals, assists)
    return dict(agg), dict(history)


def _streaks(entries: list[dict]) -> tuple[int, int]:
    current = 0
    for entry in reversed(entries):
        if entry["champion"]:
            current += 1
        else:
            break
    best = 0
    run = 0
    for entry in entries:
        run = run + 1 if entry["champion"] else 0
        best = max(best, run)
    return current, best


def _best_clean_sheet_streak(entries: list[dict]) -> int:
    best = run = 0
    for entry in entries:
        for conceded in entry["conceded"]:
            run = run + 1 if conceded == 0 else 0
            best = max(best, run)
    return best


def _current_run(entries: list[dict], hit) -> int:
    run = 0
    for entry in reversed(entries):
        if not hit(entry):
            break
        run += 1
    return run


def _presence_streak(entries: list[dict], total_matchdays: int) -> int:
    expected = total_matchdays - 1
    run = 0
    for entry in reversed(entries):
        if entry["index"] != expected:
            break
        run += 1
        expected -= 1
    return run


def _recent_form(entries: list[dict]) -> list[schemas.FormEntry]:
    return [
        schemas.FormEntry(date=e["date"], position=e["position"], teams=e["teams"],
                          champion=e["champion"])
        for e in entries[-RECENT_MATCHDAYS:]
    ]


def _recent_rate(entries: list[dict], group: models.Group) -> float | None:
    window = entries[-RECENT_MATCHDAYS:]
    return _win_rate(sum(entry["points"] for entry in window),
                     sum(entry["played"] for entry in window), group)


def min_qualifying_matchdays(total_matchdays: int) -> int:
    return min(QUALIFYING_MAX_MATCHDAYS, math.ceil(total_matchdays * QUALIFYING_SHARE))


def _ratio(value: int, total: int) -> float:
    return (value / total) if total else 0.0


def _share(value: int, total: int) -> float | None:
    return (value / total) if total else None


def _bucket_rate(bucket: dict, group: models.Group) -> float:
    return _win_rate(bucket["points"], bucket["matches"], group) or 0.0


def _player_row(pid: int, name: str, bucket: dict, group: models.Group,
                entries: list[dict], total_matchdays: int,
                ranks: tuple[int | None, int | None] = (None, None),
                period_matchdays: int | None = None) -> schemas.PlayerRow:
    days = bucket["matchdays"]
    matches = bucket["matches"]
    team_goals = bucket["team_goals"]
    contributions = bucket["goals"] + bucket["assists"]
    current_streak, best_streak = _streaks(entries)
    return schemas.PlayerRow(
        player_id=pid,
        name=name,
        matchdays=days,
        matches=matches,
        wins=bucket["wins"],
        draws=bucket["draws"],
        losses=bucket["losses"],
        points=bucket["points"],
        win_rate=_bucket_rate(bucket, group),
        goals=bucket["goals"],
        own_goals=bucket["own_goals"],
        assists=bucket["assists"],
        contributions=contributions,
        goals_per_matchday=_ratio(bucket["goals"], days),
        assists_per_matchday=_ratio(bucket["assists"], days),
        contributions_per_matchday=_ratio(contributions, days),
        goals_per_match=_ratio(bucket["goals"], matches),
        assists_per_match=_ratio(bucket["assists"], matches),
        contributions_per_match=_ratio(contributions, matches),
        team_goals=team_goals,
        goals_conceded=bucket["goals_conceded"],
        goals_conceded_per_match=_ratio(bucket["goals_conceded"], matches),
        goals_conceded_per_matchday=_ratio(bucket["goals_conceded"], days),
        goal_share=_share(bucket["goals"], team_goals),
        assist_share=_share(bucket["assists"], team_goals),
        contribution_share=_share(contributions, team_goals),
        mvp_count=bucket["mvp_count"],
        top_scorer_days=bucket["top_scorer_days"],
        top_assister_days=bucket["top_assister_days"],
        top_contributor_days=bucket["top_contributor_days"],
        titles=bucket["titles"],
        title_rate=_ratio(bucket["titles"], days),
        presence=_ratio(days, total_matchdays if period_matchdays is None else period_matchdays),
        qualified=days >= min_qualifying_matchdays(total_matchdays),
        recent_win_rate=_recent_rate(entries, group),
        title_streak=current_streak,
        best_title_streak=best_streak,
        matches_per_matchday=_ratio(matches, days),
        recent_form=_recent_form(entries),
        goal_streak=_current_run(entries, lambda e: e["goals"] > 0),
        goal_drought=_current_run(entries, lambda e: e["goals"] == 0),
        best_clean_sheet_streak=_best_clean_sheet_streak(entries),
        presence_streak=_presence_streak(entries, total_matchdays),
        absent_matchdays=(total_matchdays - 1 - entries[-1]["index"]) if entries else total_matchdays,
        rank=ranks[0],
        previous_rank=ranks[1],
    )


def _win_rate_ranks(agg: dict[int, dict], total_matchdays: int,
                    group: models.Group) -> dict[int, int]:
    minimum = min_qualifying_matchdays(total_matchdays)
    rates = []
    for pid, bucket in agg.items():
        rate = _win_rate(bucket["points"], bucket["matches"], group)
        if bucket["matchdays"] >= minimum and rate is not None:
            rates.append((rate, pid))
    rates.sort(reverse=True)
    ranks: dict[int, int] = {}
    for index, (rate, pid) in enumerate(rates):
        tied = index > 0 and rate == rates[index - 1][0]
        ranks[pid] = ranks[rates[index - 1][1]] if tied else index + 1
    return ranks


class _Snapshot(NamedTuple):
    matchdays: list[models.Matchday]
    agg: dict[int, dict]
    history: dict[int, list[dict]]
    ranks: dict[int, int]


def _snapshot(matchdays: list[models.Matchday], group: models.Group,
              dropped: int = 0) -> _Snapshot:
    days = matchdays[:max(len(matchdays) - dropped, 0)]
    agg, history = _aggregate(days, group)
    return _Snapshot(days, agg, history, _win_rate_ranks(agg, len(days), group))


def _ranking(current: _Snapshot, previous: _Snapshot, group: models.Group,
             names: dict[int, str]) -> list[schemas.PlayerRow]:
    total = len(current.matchdays)
    ranking = [
        _player_row(pid, names.get(pid, "?"), bucket, group, current.history.get(pid, []), total,
                    (current.ranks.get(pid), previous.ranks.get(pid)))
        for pid, bucket in current.agg.items()
    ]
    ranking.sort(key=lambda r: (r.qualified, r.win_rate, r.points, r.goals), reverse=True)
    return ranking


def compute_stats(db: DBSession, group: models.Group, date_from=None, date_to=None,
                  day_type: schemas.DayType | None = None, *,
                  matchdays: list[models.Matchday] | None = None,
                  names: dict[int, str] | None = None) -> schemas.StatsOut:
    if matchdays is None:
        matchdays = active_matchdays(db, group.id, date_from, date_to)
    matchdays, days = select_days(matchdays, day_type)
    if names is None:
        names = player_names(db, group.id)
    total = len(matchdays)
    snapshots = [_snapshot(matchdays, group, dropped) for dropped in range(3)]
    ranking = _ranking(snapshots[0], snapshots[1], group, names)
    previous = _ranking(snapshots[1], snapshots[2], group, names) if total > 1 else []
    matches = [match for m in matchdays for match in m.matches]
    draws = sum(1 for match in matches if match.home_score == match.away_score)

    return schemas.StatsOut(
        days=days,
        ranking=ranking,
        previous_ranking=previous,
        total_matchdays=total,
        min_matchdays=min_qualifying_matchdays(total),
        total_matches=len(matches),
        total_goals=sum(match.home_score + match.away_score for match in matches),
        total_assists=sum(
            1 for match in matches for goal in match.goals if goal.assist_player_id is not None
        ),
        draw_rate=(draws / len(matches)) if matches else 0.0,
        first_date=matchdays[0].date if matchdays else None,
        last_date=matchdays[-1].date if matchdays else None,
    )


def compute_evolution(db: DBSession, group: models.Group, date_from=None, date_to=None,
                      day_type: schemas.DayType | None = None, *,
                      matchdays: list[models.Matchday] | None = None,
                      names: dict[int, str] | None = None) -> schemas.EvolutionOut:
    if matchdays is None:
        matchdays = active_matchdays(db, group.id, date_from, date_to)
    matchdays = select_days(matchdays, day_type).matchdays
    if names is None:
        names = player_names(db, group.id)
    dates = [m.date for m in matchdays]

    running: dict[int, dict] = defaultdict(
        lambda: {"points": 0, "matches": 0, "matchdays": 0, "goals": 0, "assists": 0}
    )
    seen: set[int] = set()
    series: dict[int, list[schemas.EvolutionPoint]] = defaultdict(list)

    for index, matchday in enumerate(matchdays):
        tallies = tally(matchday, group)
        goals = matchday_goals(matchday)
        assists = matchday_assists(matchday)
        present: dict[int, tuple[int, int]] = {}
        for team in matchday.teams:
            row = tallies[team.id]
            for member in team.members:
                present[member.player_id] = (row["points"], row["played"])
        for pid in present:
            if pid not in seen:
                seen.add(pid)
                series[pid] = [
                    schemas.EvolutionPoint(date=d, win_rate=None, points=None,
                                           goals=None, assists=None,
                                           matches=None, matchdays=None)
                    for d in dates[:index]
                ]
        for pid in seen:
            points, played = present.get(pid, (0, 0))
            running[pid]["points"] += points
            running[pid]["matches"] += played
            running[pid]["matchdays"] += 1 if pid in present else 0
            running[pid]["goals"] += goals.get(pid, 0)
            running[pid]["assists"] += assists.get(pid, 0)
            series[pid].append(
                schemas.EvolutionPoint(
                    date=matchday.date,
                    win_rate=_win_rate(running[pid]["points"], running[pid]["matches"], group),
                    points=running[pid]["points"],
                    goals=running[pid]["goals"],
                    assists=running[pid]["assists"],
                    matches=running[pid]["matches"],
                    matchdays=running[pid]["matchdays"],
                )
            )

    out = [
        schemas.EvolutionSeries(player_id=pid, name=names.get(pid, "?"), points=points)
        for pid, points in series.items()
    ]
    out.sort(key=lambda s: s.points[-1].win_rate if s.points and s.points[-1].win_rate else 0,
             reverse=True)
    return schemas.EvolutionOut(dates=dates, series=out)


def _day_team_map(matchday: models.Matchday) -> dict[int, int]:
    team_of: dict[int, int] = {}
    for team in matchday.teams:
        for member in team.members:
            team_of[member.player_id] = team.id
    return team_of


def _player_pair_stats(matchdays: list[models.Matchday], group: models.Group, player_id: int):
    universe: set[int] = set()
    for matchday in matchdays:
        universe.update(_day_team_map(matchday))
    universe.discard(player_id)

    partner_with: dict[int, list[float]] = defaultdict(list)
    partner_without: dict[int, list[float]] = defaultdict(list)
    opponent_with: dict[int, list[float]] = defaultdict(list)
    opponent_without: dict[int, list[float]] = defaultdict(list)

    for matchday in matchdays:
        team_of = _day_team_map(matchday)
        my_team = team_of.get(player_id)
        if my_team is None:
            continue
        tallies = tally(matchday, group)
        row = tallies[my_team]
        if row["played"] == 0:
            continue
        day_rate = row["win_rate"]

        teammates = {pid for pid, tid in team_of.items() if tid == my_team and pid != player_id}
        for other in universe:
            target = partner_with if other in teammates else partner_without
            target[other].append(day_rate)

        per_team: dict[int, dict] = defaultdict(lambda: {"played": 0, "points": 0})
        for match in matchday.matches:
            if my_team not in (match.home_team_id, match.away_team_id):
                continue
            at_home = match.home_team_id == my_team
            foe = match.away_team_id if at_home else match.home_team_id
            mine = match.home_score if at_home else match.away_score
            theirs = match.away_score if at_home else match.home_score
            bucket = per_team[foe]
            bucket["played"] += 1
            bucket["points"] += result_points(mine, theirs, group)

        for other in universe:
            foe_team = team_of.get(other)
            faced = foe_team is not None and foe_team != my_team and foe_team in per_team
            if faced:
                faced_bucket = per_team[foe_team]
                value = _win_rate(faced_bucket["points"], faced_bucket["played"], group)
                if value is not None:
                    opponent_with[other].append(value)
            rest = {"played": 0, "points": 0}
            for team_id, bucket in per_team.items():
                if faced and team_id == foe_team:
                    continue
                rest["played"] += bucket["played"]
                rest["points"] += bucket["points"]
            value = _win_rate(rest["points"], rest["played"], group)
            if value is not None:
                opponent_without[other].append(value)

    return partner_with, partner_without, opponent_with, opponent_without


def _pair_rows_with_without(with_map: dict[int, list[float]],
                            without_map: dict[int, list[float]],
                            names: dict[int, str], min_days: int) -> list[schemas.PairRow]:
    rows: list[schemas.PairRow] = []
    for other, values in with_map.items():
        if len(values) < min_days:
            continue
        rate = sum(values) / len(values)
        apart = without_map.get(other, [])
        rate_without = (sum(apart) / len(apart)) if apart else None
        rows.append(schemas.PairRow(
            player_id=other,
            name=names.get(other, "?"),
            days=len(values),
            win_rate=rate,
            days_without=len(apart),
            win_rate_without=rate_without,
            delta=(rate - rate_without) if rate_without is not None else None,
        ))
    rows.sort(key=lambda r: (r.delta if r.delta is not None else -9, r.days), reverse=True)
    return rows


def _matchday_row(entry: dict) -> schemas.PlayerMatchdayRow:
    return schemas.PlayerMatchdayRow(
        matchday_id=entry["matchday_id"],
        date=entry["date"],
        team_name=entry["team_name"],
        position=entry["position"],
        teams=entry["teams"],
        played=entry["played"],
        wins=entry["wins"],
        draws=entry["draws"],
        losses=entry["losses"],
        win_rate=entry["win_rate"],
        goals=entry["goals"],
        assists=entry["assists"],
        champion=entry["champion"],
        mvp=entry["mvp"],
        single_game=entry["single_game"],
    )


def compute_player_detail(db: DBSession, group: models.Group, player_id: int,
                          min_days: int = MIN_PAIR_DAYS, date_from=None, date_to=None,
                          day_type: schemas.DayType | None = None
                          ) -> schemas.PlayerDetailOut | None:
    player = db.get(models.Player, player_id)
    if not player or player.group_id != group.id:
        return None

    matchdays, days = selected_matchdays(db, group.id, date_from, date_to, day_type)
    names = player_names(db, group.id)
    current = _snapshot(matchdays, group)
    previous = _snapshot(matchdays, group, dropped=1)
    entries = current.history.get(player_id, [])
    summary = _player_row(player_id, player.name, current.agg.get(player_id, _blank_bucket()),
                          group, entries, len(matchdays),
                          (current.ranks.get(player_id), previous.ranks.get(player_id)))
    rows = [_matchday_row(entry) for entry in reversed(entries)]

    partner_with, partner_without, opponent_with, opponent_without = _player_pair_stats(
        matchdays, group, player_id
    )
    return schemas.PlayerDetailOut(
        player_id=player_id,
        name=player.name,
        age=players.age_on(player.birth_date, date.today()),
        positions=players.positions_by_player(db, [player_id]).get(player_id, []),
        photo_version=players.photo_versions(db, [player_id]).get(player_id),
        days=days,
        summary=summary,
        history=rows,
        partners=_pair_rows_with_without(partner_with, partner_without, names, min_days),
        opponents=_pair_rows_with_without(opponent_with, opponent_without, names, min_days),
        min_days=min_days,
    )


def _outcome(ours: int, theirs: int) -> str:
    return "wins" if ours > theirs else "losses" if ours < theirs else "draws"


def _flipped(record: dict) -> dict:
    return {"wins": record["losses"], "draws": record["draws"], "losses": record["wins"]}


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
            if row["played"] == 0:
                continue
            ids = sorted(member.player_id for member in team.members)
            for index, first in enumerate(ids):
                for second in ids[index + 1:]:
                    record = records[(first, second)]
                    record["days"] += 1
                    record["matches"] += row["played"]
                    record["points"] += row["points"]
    return records


def compute_pair_leaderboard(db: DBSession, group: models.Group, min_days: int = MIN_PAIR_DAYS,
                             limit: int = 10, date_from=None, date_to=None,
                             day_type: schemas.DayType | None = None
                             ) -> schemas.PairLeaderboard:
    matchdays = selected_matchdays(db, group.id, date_from, date_to, day_type).matchdays
    names = player_names(db, group.id)
    agg, _ = _aggregate(matchdays, group)
    overall = {pid: _bucket_rate(bucket, group) for pid, bucket in agg.items()}
    assists = _assist_counts(match for matchday in matchdays for match in matchday.matches)

    rows: list[schemas.PairLeaderRow] = []
    for (a, b), record in _partner_records(matchdays, group).items():
        if record["days"] < min_days:
            continue
        rate = _win_rate(record["points"], record["matches"], group) or 0.0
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


def _head_to_heads(matchdays: list[models.Matchday]) -> dict[tuple[int, int], dict]:
    table: dict[tuple[int, int], dict] = defaultdict(
        lambda: {"matches": 0, "wins": 0, "draws": 0, "losses": 0, "days": set()}
    )
    for matchday in matchdays:
        members = {team.id: [m.player_id for m in team.members] for team in matchday.teams}
        for match in matchday.matches:
            for home_player in members.get(match.home_team_id, []):
                for away_player in members.get(match.away_team_id, []):
                    flipped = home_player > away_player
                    key = (away_player, home_player) if flipped else (home_player, away_player)
                    ours, theirs = (match.away_score, match.home_score) if flipped else (
                        match.home_score, match.away_score)
                    row = table[key]
                    row["matches"] += 1
                    row["days"].add(matchday.id)
                    row[_outcome(ours, theirs)] += 1
    return table


def _rivalry_row(pair: tuple[int, int], row: dict, names: dict[int, str],
                 group: models.Group) -> schemas.RivalryRow:
    first, second = pair
    record = {"wins": row["wins"], "draws": row["draws"], "losses": row["losses"]}
    ours, theirs = _record_points(record, group), _record_points(_flipped(record), group)
    if theirs > ours or (theirs == ours and names.get(second, "") < names.get(first, "")):
        first, second, record = second, first, _flipped(record)
    return schemas.RivalryRow(
        leader_id=first, leader=names.get(first, "?"),
        trailer_id=second, trailer=names.get(second, "?"),
        days=len(row["days"]), matches=row["matches"], **record,
        win_rate=_win_rate(_record_points(record, group), row["matches"], group) or 0.0,
    )


def compute_rivalries(db: DBSession, group: models.Group, min_days: int = MIN_PAIR_DAYS,
                      limit: int = 10, date_from=None, date_to=None,
                      day_type: schemas.DayType | None = None) -> schemas.RivalryBoard:
    matchdays = selected_matchdays(db, group.id, date_from, date_to, day_type).matchdays
    names = player_names(db, group.id)
    rows = [
        _rivalry_row(pair, row, names, group)
        for pair, row in _head_to_heads(matchdays).items()
        if len(row["days"]) >= min_days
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
    team_of = _day_team_map(matchday)
    our_team = _single_team(team_of, together)
    if our_team is None:
        return None
    if not against:
        return our_team, None
    their_team = _single_team(team_of, against)
    if their_team is None or their_team == our_team:
        return None
    return our_team, their_team


def _blank_side_record() -> dict:
    return {"matches": 0, "wins": 0, "draws": 0, "losses": 0, "points": 0, "goals": 0,
            "own_goals": 0, "assists": 0, "team_goals": 0, "goals_conceded": 0}


def _credit_side(records: dict[int, dict], player_ids: list[int],
                 scored: int, conceded: int) -> None:
    outcome = _outcome(scored, conceded)
    for pid in player_ids:
        record = records[pid]
        record["matches"] += 1
        record[outcome] += 1
        record["team_goals"] += scored
        record["goals_conceded"] += conceded


def _credit_combo_goals(records: dict[int, dict], match: models.Match) -> None:
    for goal in match.goals:
        if goal.player_id in records:
            records[goal.player_id]["own_goals" if goal.own_goal else "goals"] += 1
        if goal.assist_player_id in records:
            records[goal.assist_player_id]["assists"] += 1


def _is_combo_match(match: models.Match, our_team: int, their_team: int | None) -> bool:
    teams = (match.home_team_id, match.away_team_id)
    return our_team in teams and (their_team is None or their_team in teams)


class _ComboTally(NamedTuple):
    days: list[models.Matchday]
    records: dict[int, dict]
    links: dict[tuple[int, int], int]


def _combo_tally(matchdays: list[models.Matchday], group: models.Group,
                 together: list[int], against: list[int]) -> _ComboTally:
    records = {pid: _blank_side_record() for pid in [*together, *against]}
    days: list[models.Matchday] = []
    matches: list[models.Match] = []
    for matchday in matchdays:
        sides = _combo_sides(matchday, together, against)
        if sides is None:
            continue
        our_team, their_team = sides
        played = [m for m in matchday.matches if _is_combo_match(m, our_team, their_team)]
        for match in played:
            at_home = match.home_team_id == our_team
            ours = match.home_score if at_home else match.away_score
            theirs = match.away_score if at_home else match.home_score
            _credit_side(records, together, ours, theirs)
            _credit_side(records, against, theirs, ours)
            _credit_combo_goals(records, match)
        if played:
            days.append(matchday)
            matches.extend(played)
    for record in records.values():
        record["points"] = _record_points(record, group)
    links = {
        pair: count for pair, count in _assist_counts(matches).items()
        if pair[0] in records and pair[1] in records
    }
    return _ComboTally(days, records, links)


def _combo_players(combo: _ComboTally, group: models.Group, names: dict[int, str],
                   period_matchdays: int) -> list[schemas.PlayerRow]:
    day_agg, history = _aggregate(combo.days, group)
    return [
        _player_row(pid, names.get(pid, "?"), {**day_agg.get(pid, _blank_bucket()), **record},
                    group, history.get(pid, []), len(combo.days),
                    period_matchdays=period_matchdays)
        for pid, record in combo.records.items()
    ]


def compute_combo(db: DBSession, group: models.Group, body: schemas.ComboIn) -> schemas.ComboOut:
    matchdays = selected_matchdays(
        db, group.id, body.date_from, body.date_to, body.day_type
    ).matchdays
    names = player_names(db, group.id)
    together = [pid for pid in body.together if pid in names]
    against = [pid for pid in body.against if pid in names]
    combo = _combo_tally(matchdays, group, together, against)
    ours = combo.records[together[0]] if together else _blank_side_record()
    return schemas.ComboOut(
        days=len(combo.days),
        matches=ours["matches"],
        wins=ours["wins"],
        draws=ours["draws"],
        losses=ours["losses"],
        points=ours["points"],
        goals_for=ours["team_goals"],
        goals_against=ours["goals_conceded"],
        win_rate=_bucket_rate(ours, group),
        dates=[matchday.date for matchday in combo.days],
        players=_combo_players(combo, group, names, len(matchdays)),
        assist_links=_assist_links(combo.links, names),
    )


def compute_timeline(db: DBSession, group: models.Group, date_from=None, date_to=None,
                     day_type: schemas.DayType | None = None) -> schemas.TimelineOut:
    matchdays = selected_matchdays(db, group.id, date_from, date_to, day_type).matchdays
    points: list[schemas.TimelinePoint] = []
    scorelines: dict[tuple[int, int], int] = defaultdict(int)
    total_matches = 0
    total_goals = 0
    total_assists = 0

    for matchday in matchdays:
        goals = sum(m.home_score + m.away_score for m in matchday.matches)
        assists = sum(
            1 for m in matchday.matches for g in m.goals if g.assist_player_id is not None
        )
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


def rotate_share_token(db: DBSession, group: models.Group) -> str:
    group.share_token = new_token(24)
    db.add(group)
    db.commit()
    db.refresh(group)
    return group.share_token
