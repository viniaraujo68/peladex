import random
from collections.abc import Iterable
from functools import cache
from typing import NamedTuple

from . import models

FIELD_LINES = ("goalkeeper", "defense", "midfield", "attack")
OUTFIELD_LINES = FIELD_LINES[1:]
BENCH = "bench"
GOALKEEPER_SLOTS = 1
BASE_FORMATION = {"defense": 3, "midfield": 3, "attack": 1}
SHRINK_ORDER = ("midfield", "defense", "attack")
GROW_ORDER = ("attack", "defense", "midfield")
FORMATION_SLACK = 1
OFF_PREFERENCE = 100
NO_POSITION = OFF_PREFERENCE + 1
RANK_COST = 100
BENT_FORMATION_COST = 150
BENCHED_COST = 10**9
IMPOSSIBLE = 10**12


class Placement(NamedTuple):
    line: str
    position: str | None


def default_formation(outfield_players: int) -> dict[str, int]:
    slots = dict(BASE_FORMATION)
    extra = 0
    while sum(slots.values()) < outfield_players:
        slots[GROW_ORDER[extra % len(GROW_ORDER)]] += 1
        extra += 1
    while sum(slots.values()) > max(outfield_players, 0):
        slots[max(SHRINK_ORDER, key=lambda line: slots[line])] -= 1
    return slots


def _line_costs(preferences: list[str],
                lines: dict[str, str]) -> dict[str, tuple[int, str | None]]:
    costs: dict[str, tuple[int, str | None]] = {}
    for rank, code in enumerate(preferences):
        costs.setdefault(lines[code], (rank, code))
    fallback = (OFF_PREFERENCE if preferences else NO_POSITION, None)
    for line in OUTFIELD_LINES:
        costs.setdefault(line, fallback)
    return costs


def place_team(matchday_id: int, player_ids: Iterable[int], preferences: dict[int, list[str]],
               lines: dict[str, str], group: models.Group) -> dict[int, Placement]:
    order = sorted(player_ids)
    random.Random(f"{matchday_id}:{order}").shuffle(order)
    costs = [_line_costs(preferences.get(player_id, []), lines) for player_id in order]
    keepers = min(GOALKEEPER_SLOTS, sum("goalkeeper" in cost for cost in costs))
    outfield = min(group.outfield_players, len(order) - keepers)
    formation = default_formation(outfield)
    usual = (GOALKEEPER_SLOTS, *(formation[line] for line in OUTFIELD_LINES))
    most = (GOALKEEPER_SLOTS, *(formation[line] + FORMATION_SLACK for line in OUTFIELD_LINES))
    least = (0, *(max(min(formation[line], 1), formation[line] - FORMATION_SLACK)
                  for line in OUTFIELD_LINES))

    @cache
    def cheapest(index: int, placed: tuple[int, ...]) -> tuple[int, tuple[str, ...]]:
        if index == len(order):
            short = any(count < minimum for count, minimum in zip(placed, least))
            return (IMPOSSIBLE if short else 0), ()
        best: tuple[int, tuple[str, ...]] | None = None
        for slot, line in enumerate(FIELD_LINES):
            if line not in costs[index] or placed[slot] == most[slot]:
                continue
            if slot and sum(placed[1:]) == outfield:
                continue
            bent = BENT_FORMATION_COST if placed[slot] >= usual[slot] else 0
            rest_cost, rest = cheapest(index + 1, placed[:slot] + (placed[slot] + 1,)
                                       + placed[slot + 1:])
            cost = costs[index][line][0] * RANK_COST + bent + rest_cost
            if best is None or cost < best[0]:
                best = (cost, (line, *rest))
        rest_cost, rest = cheapest(index + 1, placed)
        if best is None or BENCHED_COST + rest_cost < best[0]:
            best = (BENCHED_COST + rest_cost, (BENCH, *rest))
        return best

    _, chosen = cheapest(0, (0,) * len(FIELD_LINES))
    return {
        player_id: Placement(line, None if line == BENCH else costs[index][line][1])
        for index, (player_id, line) in enumerate(zip(order, chosen))
    }
