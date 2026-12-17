from collections import defaultdict
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import dataclass, field
from itertools import groupby

from . import models


def result_points(scored: int, conceded: int, group: models.Group) -> int:
    if scored > conceded:
        return group.win_points
    if scored < conceded:
        return group.loss_points
    return group.draw_points


@dataclass(slots=True)
class Results:
    wins: int = 0
    draws: int = 0
    losses: int = 0

    def add_result(self, ours: int, theirs: int) -> None:
        if ours > theirs:
            self.wins += 1
        elif ours < theirs:
            self.losses += 1
        else:
            self.draws += 1


@dataclass(slots=True)
class TeamTally(Results):
    key: Hashable = None
    played: int = 0
    goals_for: int = 0
    goals_against: int = 0
    points: int = 0
    goal_diff: int = 0
    win_rate: float = 0.0
    head_to_head: dict[Hashable, list[int]] = field(default_factory=dict)
    team: models.Team | None = None


def scores(match: models.Match, at_home: bool) -> tuple[int, int]:
    return (match.home_score, match.away_score) if at_home else (match.away_score, match.home_score)


def count_goals(matches: Iterable[models.Match]) -> int:
    return sum(match.home_score + match.away_score for match in matches)


def count_assists(matches: Iterable[models.Match]) -> int:
    return sum(1 for match in matches for goal in match.goals if goal.assist_player_id is not None)


def win_rate(points: int, played: int, group: models.Group) -> float | None:
    best = played * group.win_points
    return (points / best) if best else None


def record_points(record: Results, group: models.Group) -> int:
    return (
        record.wins * group.win_points
        + record.draws * group.draw_points
        + record.losses * group.loss_points
    )


@dataclass(slots=True)
class Meeting(Results):
    matches: int = 0
    days: set[int] = field(default_factory=set)


def flipped(record: Results) -> Results:
    return Results(wins=record.losses, draws=record.draws, losses=record.wins)


def tally_results(team_keys: Iterable[Hashable],
                  results: Iterable[tuple[Hashable, Hashable, int, int]],
                  group: models.Group) -> dict[Hashable, TeamTally]:
    tallies = {key: TeamTally(key=key) for key in team_keys}
    for home_key, away_key, home_score, away_score in results:
        if home_key not in tallies or away_key not in tallies:
            continue
        for key, opponent_key, scored, conceded in ((home_key, away_key, home_score, away_score),
                                                    (away_key, home_key, away_score, home_score)):
            row = tallies[key]
            row.played += 1
            row.goals_for += scored
            row.goals_against += conceded
            row.add_result(scored, conceded)
            record = row.head_to_head.setdefault(opponent_key, [0, 0])
            record[0] += result_points(scored, conceded, group)
            record[1] += scored - conceded
    for row in tallies.values():
        row.points = record_points(row, group)
        row.goal_diff = row.goals_for - row.goals_against
        row.win_rate = win_rate(row.points, row.played, group) or 0.0
    return tallies


def tally(matchday: models.Matchday, group: models.Group) -> dict[int, TeamTally]:
    tallies = tally_results(
        [team.id for team in matchday.teams],
        [(match.home_team_id, match.away_team_id, match.home_score, match.away_score)
         for match in matchday.matches],
        group,
    )
    for team in matchday.teams:
        tallies[team.id].team = team
    return tallies


def _standing_key(row: TeamTally, group: models.Group) -> tuple:
    primary = row.win_rate if group.standings_order == "win_rate" else row.points
    return (primary, row.goal_diff, row.goals_for)


def _head_to_head(row: TeamTally, opponent: TeamTally) -> tuple[int, int]:
    return tuple(row.head_to_head.get(opponent.key, (0, 0)))


def _ranked_blocks(tallies: dict[int, TeamTally],
                   group: models.Group) -> list[list[TeamTally]]:
    order = sorted(tallies.values(), key=lambda row: _standing_key(row, group), reverse=True)
    blocks = [list(block) for _, block in groupby(order, key=lambda row: _standing_key(row, group))]
    for block in blocks:
        if len(block) != 2:
            continue
        first, second = block
        if _head_to_head(second, first) > _head_to_head(first, second):
            block.reverse()
    return blocks


def ranked_tallies(tallies: dict[int, TeamTally], group: models.Group) -> list[TeamTally]:
    return [row for block in _ranked_blocks(tallies, group) for row in block]


def champion_team_id(tallies: dict[int, TeamTally], group: models.Group) -> int | None:
    blocks = _ranked_blocks(tallies, group)
    if not blocks or blocks[0][0].played == 0:
        return None
    leaders = blocks[0]
    if len(leaders) > 2:
        return None
    if len(leaders) == 2:
        first, second = leaders
        if _head_to_head(first, second) == _head_to_head(second, first):
            return None
    return leaders[0].team.id


def opponent_of(match: models.Match, team_id: int) -> int:
    return match.away_team_id if team_id == match.home_team_id else match.home_team_id


def lineups(matchday: models.Matchday) -> dict[int, list[int]]:
    return {team.id: [member.player_id for member in team.members] for team in matchday.teams}


def match_sides(match: models.Match, teams: dict[int, list[int]]) -> dict[int, list[int]]:
    sides = {
        team_id: list(teams.get(team_id, []))
        for team_id in (match.home_team_id, match.away_team_id)
    }
    for change in match.lineup_changes:
        side = sides.get(change.team_id)
        if side is None:
            continue
        if change.kind == models.LINEUP_OUT:
            if change.player_id in side:
                side.remove(change.player_id)
        elif change.player_id not in side:
            side.append(change.player_id)
    return sides


def played_matches(
    matchday: models.Matchday,
) -> Iterator[tuple[models.Match, dict[int, list[int]]]]:
    teams = lineups(matchday)
    for match in sorted(matchday.matches, key=lambda m: (m.sort_index, m.id or 0)):
        yield match, match_sides(match, teams)


def appearances(matchday: models.Matchday) -> dict[int, list[tuple[models.Match, int]]]:
    played: dict[int, list[tuple[models.Match, int]]] = defaultdict(list)
    for match, sides in played_matches(matchday):
        for team_id, player_ids in sides.items():
            for player_id in player_ids:
                played[player_id].append((match, team_id))
    return played


def goalkeeper_appearances(
    matchday: models.Matchday,
    played: dict[int, list[tuple[models.Match, int]]],
) -> dict[int, list[tuple[models.Match, int]]]:
    fixed = {
        (member.player_id, team.id)
        for team in matchday.teams
        for member in team.members
        if member.goalkeeper
    }
    kept: dict[int, list[tuple[models.Match, int]]] = {}
    for player_id, matches in played.items():
        in_goal = [
            (match, team_id)
            for match, team_id in matches
            if (player_id, team_id) in fixed or _rotating_goalkeeper(match, player_id, team_id)
        ]
        if in_goal:
            kept[player_id] = in_goal
    return kept


def _rotating_goalkeeper(match: models.Match, player_id: int, team_id: int) -> bool:
    return any(
        change.kind == models.LINEUP_GOALKEEPER
        and change.player_id == player_id
        and change.team_id == team_id
        for change in match.lineup_changes
    )


def present_players(matchday: models.Matchday) -> set[int]:
    present = {member.player_id for team in matchday.teams for member in team.members}
    for match in matchday.matches:
        present.update(
            change.player_id
            for change in match.lineup_changes
            if change.kind != models.LINEUP_OUT
        )
    return present


def partner_records(matchdays: list[models.Matchday],
                    group: models.Group) -> dict[tuple[int, int], dict]:
    records: dict[tuple[int, int], dict] = defaultdict(
        lambda: {"days": 0, "matches": 0, "points": 0}
    )
    for matchday in matchdays:
        shared: set[tuple[int, int]] = set()
        for match, sides in played_matches(matchday):
            for team_id, player_ids in sides.items():
                scored, conceded = scores(match, at_home=team_id == match.home_team_id)
                points = result_points(scored, conceded, group)
                ids = sorted(player_ids)
                for index, first in enumerate(ids):
                    for second in ids[index + 1:]:
                        record = records[(first, second)]
                        record["matches"] += 1
                        record["points"] += points
                        shared.add((first, second))
        for pair in shared:
            records[pair]["days"] += 1
    return records


def head_to_heads(matchdays: list[models.Matchday]) -> dict[tuple[int, int], Meeting]:
    table: dict[tuple[int, int], Meeting] = defaultdict(Meeting)
    for matchday in matchdays:
        for match, sides in played_matches(matchday):
            for home_player in sides[match.home_team_id]:
                for away_player in sides[match.away_team_id]:
                    is_flipped = home_player > away_player
                    key = (away_player, home_player) if is_flipped else (home_player, away_player)
                    ours, theirs = scores(match, at_home=not is_flipped)
                    row = table[key]
                    row.matches += 1
                    row.days.add(matchday.id)
                    row.add_result(ours, theirs)
    return table
