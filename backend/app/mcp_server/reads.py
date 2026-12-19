import calendar
import re
from datetime import date
from difflib import get_close_matches
from typing import Any
from urllib.parse import parse_qs

from mcp.server.mcpserver.exceptions import ToolError
from sqlmodel import Session as DBSession
from sqlmodel import func, select

from .. import matchday_view, models, pairs, player_stats, players, schemas
from ..names import normalize

LINK_RE = re.compile(r"/g/(?P<slug>[a-z0-9-]+)[^?#]*(?:\?(?P<query>[^#]*))?")
BARE_RE = re.compile(r"^(?P<slug>[a-z0-9-]+)(?:\?(?P<query>[^#]*))?$", re.IGNORECASE)
MAX_SUGGESTIONS = 5
PLAYER_HISTORY_DAYS = 10
PAIR_ENDS = 5
COMBO_DATES = 20


def parse_group_ref(value: str) -> tuple[str, str | None] | None:
    text = value.strip()
    match = LINK_RE.search(text) or BARE_RE.match(text)
    if not match:
        return None
    token = parse_qs(match["query"] or "").get("t", [None])[0]
    return match["slug"].lower(), token


def visible_group(db: DBSession, ref: str) -> models.Group:
    parsed = parse_group_ref(ref)
    if parsed is None:
        raise ToolError("Pass the group as its share link (https://…/g/<slug>?t=…) or its slug.")
    slug, token = parsed
    group = db.exec(select(models.Group).where(models.Group.slug == slug)).first()
    if not group:
        raise ToolError("Group not found. Check the link or the slug.")
    if not group.readable_with(token):
        raise ToolError("This group is private. Pass its full share link, with the ?t=… part.")
    return group


def _months_ago(today: date, months: int) -> date:
    index = today.year * 12 + today.month - 1 - months
    year, month = divmod(index, 12)
    last_day = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(today.day, last_day))


def date_range(date_from: date | None, date_to: date | None,
               last_months: int | None) -> tuple[date | None, date | None]:
    if last_months is None:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise ToolError(f"date_from {date_from} comes after date_to {date_to}. Swap them.")
        return date_from, date_to
    if date_from is not None or date_to is not None:
        raise ToolError("Use either last_months or date_from/date_to, not both.")
    return _months_ago(date.today(), last_months), None


def ensure_period_has_matchdays(
    db: DBSession,
    group: models.Group,
    date_from: date | None,
    date_to: date | None,
) -> None:
    if date_from is None and date_to is None:
        return
    first, last = db.exec(
        select(func.min(models.Matchday.date), func.max(models.Matchday.date))
        .where(models.Matchday.group_id == group.id)
    ).one()
    if first is None:
        raise ToolError("This group has no matchdays yet.")
    if (date_from is not None and date_from > last) or (date_to is not None and date_to < first):
        raise ToolError(f"No matchday in that period. This group has matchdays from {first} "
                        f"to {last}.")


def resolve_period(db: DBSession, group: models.Group, matchday_type: schemas.MatchdayType | None,
                   date_from: date | None, date_to: date | None,
                   last_months: int | None) -> schemas.Period:
    date_from, date_to = date_range(date_from, date_to, last_months)
    ensure_period_has_matchdays(db, group, date_from, date_to)
    if matchday_type is None:
        has_winner_stays_on = _has_winner_stays_on_matchday(db, group.id, date_from, date_to)
        matchday_type = "winner_stays_on" if has_winner_stays_on else "all"
    return schemas.Period(date_from, date_to, matchday_type)


def _has_winner_stays_on_matchday(db: DBSession, group_id: int, date_from: date | None,
                                  date_to: date | None) -> bool:
    filters = [models.Matchday.group_id == group_id]
    if date_from is not None:
        filters.append(models.Matchday.date >= date_from)
    if date_to is not None:
        filters.append(models.Matchday.date <= date_to)
    found = db.exec(
        select(models.Matchday.id)
        .outerjoin(models.Match, models.Match.matchday_id == models.Matchday.id)
        .where(*filters)
        .group_by(models.Matchday.id)
        .having(func.count(models.Match.id) != 1)
        .limit(1)
    ).first()
    return found is not None


def resolve_player(names: dict[int, str], query: str, exact: bool = False) -> int:
    key = normalize(query)
    by_key = {normalize(name): pid for pid, name in names.items()}
    if key in by_key:
        return by_key[key]
    partial = [k for k in by_key if key and (k.startswith(key) or key in k.split())]
    if len(partial) == 1 and not exact:
        return by_key[partial[0]]
    close = partial or get_close_matches(key, list(by_key), n=MAX_SUGGESTIONS, cutoff=0.6)
    suggested = sorted(names[by_key[k]] for k in close)[:MAX_SUGGESTIONS]
    hint = (f" Did you mean: {', '.join(suggested)}?" if suggested
            else " Call group_summary to see the roster.")
    raise ToolError(f"No player named “{query}” in this group.{hint}")


def _rate(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


def _played_rate(value: float, matches: int) -> float | None:
    return _rate(value) if matches else None


def _when(condition: bool, **fields: Any) -> dict[str, Any]:
    return fields if condition else {}


def _period_out(period: schemas.Period) -> dict[str, Any]:
    return {"matchday_type": period.matchday_type, "date_from": period.date_from,
            "date_to": period.date_to}


def _player_line(row: schemas.PlayerRow) -> dict[str, Any]:
    line: dict[str, Any] = {
        "rank": row.rank,
        "name": row.name,
        "matchdays": row.matchdays,
        "matches": row.matches,
        "wins": row.wins,
        "draws": row.draws,
        "losses": row.losses,
        "points": row.points,
        "win_rate": _played_rate(row.win_rate, row.matches),
        **_when(row.recent_win_rate is not None, recent_win_rate=_rate(row.recent_win_rate)),
        "presence": _rate(row.presence),
        "qualified": row.qualified,
        **_when(row.titles > 0, titles=row.titles),
        **_when(row.mvp_count > 0, mvp_count=row.mvp_count),
        **_when(
            row.matches > 0,
            team_goals_per_match=_rate(row.team_goals_per_match),
            goals_conceded_per_match=_rate(row.goals_conceded_per_match),
            goal_difference_per_match=_rate(row.goal_difference_per_match),
        ),
    }
    if row.goals is not None:
        line["goals"] = row.goals
        line["goals_per_match"] = _played_rate(row.goals_per_match, row.scorer_matches)
        line["scorer_matchdays"] = row.scorer_matchdays
        line.update(_when(row.own_goals > 0, own_goals=row.own_goals))
    if row.assists is not None:
        line["assists"] = row.assists
        line["assist_matchdays"] = row.assist_matchdays
    return line


def _coverage_out(coverage: schemas.TrackingCoverage) -> dict[str, Any]:
    return {
        "coverage": {
            "scorer_matchdays": coverage.scorer_matchdays,
            "assist_matchdays": coverage.assist_matchdays,
        },
    }


def _goalkeeping_line(record: schemas.GoalkeepingOut) -> dict[str, Any]:
    return {
        "matchdays": record.matchdays,
        "matches": record.matches,
        "wins": record.wins,
        "draws": record.draws,
        "losses": record.losses,
        "win_rate": _rate(record.win_rate),
        "goals_conceded": record.goals_conceded,
        "goals_conceded_per_match": _rate(record.goals_conceded_per_match),
        "clean_sheets": record.clean_sheets,
        "clean_sheet_rate": _rate(record.clean_sheet_rate),
        "best_clean_sheet_streak": record.best_clean_sheet_streak,
    }


def group_summary(db: DBSession, group: models.Group) -> dict[str, Any]:
    matchdays = player_stats.active_matchdays(db, group.id)
    single = sum(1 for matchday in matchdays if player_stats.is_single_match(matchday))
    roster = db.exec(
        select(models.Player.name)
        .where(models.Player.group_id == group.id, models.Player.active == True)  # noqa: E712
        .order_by(models.Player.name)
    ).all()
    return {
        "name": group.name,
        "slug": group.slug,
        "description": group.description,
        "default_tracking_level": group.default_tracking_level,
        "matchdays_by_tracking_level": {
            level: sum(1 for matchday in matchdays if matchday.tracking_level == level)
            for level in (
                models.TRACKING_SCORE,
                models.TRACKING_SCORERS,
                models.TRACKING_ASSISTS,
            )
        },
        "points": {"win": group.win_points, "draw": group.draw_points,
                   "loss": group.loss_points},
        "outfield_players_per_team": group.outfield_players,
        "winner_stays_on_matchdays": len(matchdays) - single,
        "single_match_matchdays": single,
        "first_date": matchdays[0].date if matchdays else None,
        "last_date": matchdays[-1].date if matchdays else None,
        "players": list(roster),
    }


def ranking(
    db: DBSession,
    group: models.Group,
    period: schemas.Period,
    limit: int,
    qualified_only: bool = False,
) -> dict[str, Any]:
    stats = player_stats.compute_stats(db, group, period)
    rows = [row for row in stats.ranking if row.qualified or not qualified_only]
    positions = players.positions_by_player(db, [row.player_id for row in rows])
    return {
        **_period_out(period),
        "matchdays": stats.total_matchdays,
        **_coverage_out(stats.coverage),
        "matches": stats.total_matches,
        "first_date": stats.first_date,
        "last_date": stats.last_date,
        "min_matchdays_to_qualify": stats.min_qualifying_matchdays,
        "players_total": len(rows),
        "players": [
            {
                **_player_line(row),
                **_when(row.player_id in positions, positions=positions.get(row.player_id)),
            }
            for row in rows[:limit]
        ],
    }


def goalkeepers(
    db: DBSession,
    group: models.Group,
    period: schemas.Period,
    limit: int,
) -> dict[str, Any]:
    stats = player_stats.compute_stats(db, group, period)
    rows = sorted(
        (row for row in stats.ranking if row.goalkeeping is not None),
        key=lambda row: (
            row.goalkeeping.goals_conceded_per_match,
            -row.goalkeeping.matches,
            row.name,
        ),
    )
    return {
        **_period_out(period),
        "matchdays": stats.total_matchdays,
        "first_date": stats.first_date,
        "last_date": stats.last_date,
        "goalkeepers_total": len(rows),
        "goalkeepers": [
            {"name": row.name, **_goalkeeping_line(row.goalkeeping)}
            for row in rows[:limit]
        ],
    }


def _pair_line(row: schemas.PairRow) -> dict[str, Any]:
    return {
        "name": row.name,
        "matchdays": row.matchdays,
        "win_rate": _rate(row.win_rate),
        "matchdays_without": row.matchdays_without,
        "win_rate_without": _rate(row.win_rate_without),
        "delta": _rate(row.delta),
    }


def _ends(rows: list[schemas.PairRow]) -> dict[str, Any]:
    compared = [row for row in rows if row.delta is not None]
    better = [row for row in compared if row.delta > 0]
    worse = [row for row in reversed(compared) if row.delta < 0]
    return {
        "total": len(compared),
        "without_comparison": len(rows) - len(compared),
        "best": [_pair_line(row) for row in better[:PAIR_ENDS]],
        "worst": [_pair_line(row) for row in worse[:PAIR_ENDS]],
    }


def player(db: DBSession, group: models.Group, name: str, period: schemas.Period,
           min_matchdays: int) -> dict[str, Any]:
    player_id = resolve_player(player_stats.player_names(db, group.id), name)
    detail = player_stats.compute_player_detail(db, group, player_id, min_matchdays, period)
    summary = detail.summary
    return {
        **_period_out(period),
        "age": detail.age,
        "positions": detail.positions,
        **_coverage_out(detail.coverage),
        **_player_line(summary),
        "title_streak": summary.title_streak,
        "best_title_streak": summary.best_title_streak,
        "presence_streak": summary.presence_streak,
        "absent_matchdays": summary.absent_matchdays,
        **({"goalkeeping": _goalkeeping_line(summary.goalkeeping)} if summary.goalkeeping else {}),
        "recent_matchdays": [
            {
                "date": day.date,
                "team": day.team_name,
                "position": day.position,
                "teams": day.teams,
                "wins": day.wins,
                "draws": day.draws,
                "losses": day.losses,
                **_when(day.goals is not None, goals=day.goals),
                **_when(day.assists is not None, assists=day.assists),
                "champion": day.champion,
                "mvp": day.mvp,
            }
            for day in detail.history[:PLAYER_HISTORY_DAYS]
        ],
        "min_matchdays": detail.min_matchdays,
        "partners": _ends(detail.partners),
        "opponents": _ends(detail.opponents),
    }


def pair_board(db: DBSession, group: models.Group, period: schemas.Period, min_matchdays: int,
               limit: int) -> dict[str, Any]:
    board = pairs.compute_pair_leaderboard(db, group, min_matchdays, limit, period)

    def line(row: schemas.PairLeaderRow) -> dict[str, Any]:
        return {
            "players": [row.player_a, row.player_b],
            "matchdays": row.matchdays,
            "win_rate": _rate(row.win_rate),
            "expected": _rate(row.expected),
            "delta": _rate(row.delta),
        }

    out: dict[str, Any] = {
        **_period_out(period),
        "min_matchdays": board.min_matchdays,
        "best_together": [line(row) for row in board.together],
        "worst_together": [line(row) for row in board.apart if row not in board.together],
    }
    if board.assist_matchdays:
        out["assist_matchdays"] = board.assist_matchdays
        out["assist_links"] = [
            {"from": link.assist_name, "to": link.scorer_name, "goals": link.goals}
            for link in board.assists
        ]
    return out


def rivalries(db: DBSession, group: models.Group, period: schemas.Period, min_matchdays: int,
              limit: int) -> dict[str, Any]:
    board = pairs.compute_rivalries(db, group, min_matchdays, limit, period)

    def lines(rows: list[schemas.RivalryRow]) -> list[dict[str, Any]]:
        return [
            {
                "leader": row.leader,
                "trailer": row.trailer,
                "matchdays": row.matchdays,
                "matches": row.matches,
                "wins": row.wins,
                "draws": row.draws,
                "losses": row.losses,
                "win_rate": _rate(row.win_rate),
            }
            for row in rows
        ]

    return {
        **_period_out(period),
        "min_matchdays": board.min_matchdays,
        "lopsided": lines(board.lopsided),
        "most_played": lines(board.classics),
        "balanced": lines(board.balanced),
    }


def combo(db: DBSession, group: models.Group, together: list[str], against: list[str],
          period: schemas.Period) -> dict[str, Any]:
    names = player_stats.player_names(db, group.id)
    together_ids = [resolve_player(names, name) for name in together]
    against_ids = [resolve_player(names, name) for name in against]
    chosen = together_ids + against_ids
    repeated = sorted({names[pid] for pid in chosen if chosen.count(pid) > 1})
    if repeated:
        raise ToolError(f"Each player goes in the combo once: {', '.join(repeated)} is repeated.")
    result = pairs.compute_combo(db, group, schemas.ComboIn(
        together=together_ids, against=against_ids, date_from=period.date_from,
        date_to=period.date_to, matchday_type=period.matchday_type,
    ))
    sides = {pid: "together" for pid in together_ids} | {pid: "against" for pid in against_ids}
    return {
        **_period_out(period),
        "matchdays": result.matchdays,
        "matches": result.matches,
        "wins": result.wins,
        "draws": result.draws,
        "losses": result.losses,
        "goals_for": result.goals_for,
        "goals_against": result.goals_against,
        "win_rate": _played_rate(result.win_rate, result.matches),
        "latest_dates": result.dates[-COMBO_DATES:],
        "players": [
            {
                "name": row.name,
                "side": sides[row.player_id],
                "matches": row.matches,
                "win_rate": _played_rate(row.win_rate, row.matches),
                **_when(
                    row.goals is not None,
                    goals=row.goals,
                    scorer_matchdays=row.scorer_matchdays,
                ),
                **_when(
                    row.assists is not None,
                    assists=row.assists,
                    assist_matchdays=row.assist_matchdays,
                ),
            }
            for row in result.players
        ],
    }


def _goal_note(goal: schemas.GoalOut) -> str:
    if goal.own_goal:
        return f"{goal.player_name} (own goal)"
    if goal.assist_name:
        return f"{goal.player_name} (assist {goal.assist_name})"
    return goal.player_name


def _lineup_change_note(
    change: schemas.LineupChangeOut,
    match: schemas.MatchOut,
) -> dict[str, str]:
    team = match.home_team_name if change.team_id == match.home_team_id else match.away_team_name
    return {"player": change.player_name, "team": team, "kind": change.kind}


def _goalkeeper_note(row: schemas.TeamStandingOut) -> dict[str, str]:
    keeper = next((member.name for member in row.members if member.goalkeeper), None)
    return {"goalkeeper": keeper} if keeper else {}


def _day_out(day: schemas.MatchdayOut) -> dict[str, Any]:
    covers_scorers = day.tracking_level != models.TRACKING_SCORE
    champion = next((row.name for row in day.standings if row.team_id == day.champion_team_id),
                    None)
    out: dict[str, Any] = {
        "date": day.date,
        "venue": day.venue_name,
        "matchday_type": "single" if day.single_match else "winner_stays_on",
        "tracking_level": day.tracking_level,
        "champion": champion,
        "mvp": day.mvp_name,
        "teams": [
            {
                "name": row.name,
                "players": [member.name for member in row.members],
                **_goalkeeper_note(row),
                "points": row.points,
                "wins": row.wins,
                "draws": row.draws,
                "losses": row.losses,
            }
            for row in day.standings
        ],
        "matches": [
            {
                "score": f"{match.home_team_name} {match.home_score}x{match.away_score} "
                         f"{match.away_team_name}",
                **_when(
                    covers_scorers or bool(match.goals),
                    goals=[_goal_note(goal) for goal in match.goals],
                ),
                **_when(bool(match.lineup_changes), lineup_changes=[
                    _lineup_change_note(change, match) for change in match.lineup_changes
                ]),
            }
            for match in day.matches
        ],
    }
    if day.notes:
        out["notes"] = day.notes
    if covers_scorers:
        out["scorers_incomplete"] = day.goal_mismatch
    return out


def recent_matchdays(db: DBSession, group: models.Group, date_from: date | None,
                date_to: date | None, limit: int) -> dict[str, Any]:
    matchdays = player_stats.active_matchdays(db, group.id)
    roster = matchday_view.roster(db, group, matchdays)
    venues = matchday_view.venue_names(db, group.id)
    in_range = [
        matchday for matchday in matchdays
        if (date_from is None or matchday.date >= date_from)
        and (date_to is None or matchday.date <= date_to)
    ]
    newest = sorted(in_range, key=lambda m: (m.date, m.id), reverse=True)[:limit]
    return {
        "matchdays_in_range": len(in_range),
        "matchdays": [
            _day_out(matchday_view.serialize_matchday(db, matchday, group, roster, venues))
            for matchday in newest
        ],
    }
