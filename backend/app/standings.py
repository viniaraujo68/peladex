from collections.abc import Hashable, Iterable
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
