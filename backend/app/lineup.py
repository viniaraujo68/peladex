import itertools
import random
from collections import Counter
from collections.abc import Iterable
from functools import cache
from typing import NamedTuple

from . import models

GOALKEEPER = "goalkeeper"
FIELD_LINES = (GOALKEEPER, "defense", "midfield", "attack")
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
BENCH_TIE_SPREAD = 40
SIDES = ("left_", "right_")
SIDE_CLASH_COST = 1000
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
               lines: dict[str, str], group: models.Group,
               rates: dict[int, float]) -> dict[int, Placement]:
    order = sorted(player_ids)
    random.Random(f"{matchday_id}:{order}").shuffle(order)
    costs = [_line_costs(preferences.get(player_id, []), lines) for player_id in order]
    by_rate = sorted(range(len(order)), key=lambda index: (order[index] in rates,
                                                           rates.get(order[index], 0.0)))
    bench_bias = {index: rank * BENCH_TIE_SPREAD / len(order) ** 2
                  for rank, index in enumerate(by_rate)}
    keepers = min(GOALKEEPER_SLOTS, sum("goalkeeper" in cost for cost in costs))
    outfield = min(group.outfield_players, len(order) - keepers)
    formation = default_formation(outfield)
    usual = (GOALKEEPER_SLOTS, *(formation[line] for line in OUTFIELD_LINES))
    most = (GOALKEEPER_SLOTS, *(formation[line] + FORMATION_SLACK for line in OUTFIELD_LINES))
    least = (0, *(max(min(formation[line], 1), formation[line] - FORMATION_SLACK)
                  for line in OUTFIELD_LINES))

    @cache
    def cheapest(index: int, placed: tuple[int, ...]) -> tuple[float, tuple[str, ...]]:
        if index == len(order):
            short = any(count < minimum for count, minimum in zip(placed, least))
            return (IMPOSSIBLE if short else 0), ()
        best: tuple[float, tuple[str, ...]] | None = None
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
        benched = BENCHED_COST + bench_bias[index] + rest_cost
        if best is None or benched < best[0]:
            best = (benched, (BENCH, *rest))
        return best

    _, chosen = cheapest(0, (0,) * len(FIELD_LINES))
    placements: dict[int, Placement] = {}
    for line in set(chosen) - {BENCH}:
        player_ids = [player_id for player_id, placed in zip(order, chosen) if placed == line]
        positions = _spread_sides([
            [code for code in preferences.get(player_id, []) if lines[code] == line]
            for player_id in player_ids
        ])
        placements.update(
            (player_id, Placement(line, position))
            for player_id, position in zip(player_ids, positions)
        )
    placements.update((player_id, Placement(BENCH, None))
                      for player_id, placed in zip(order, chosen) if placed == BENCH)
    return placements


def _side(code: str | None) -> str | None:
    return next((side for side in SIDES if code and code.startswith(side)), None)


def _spread_sides(choices: list[list[str]]) -> list[str | None]:
    def cost(picked: tuple[str | None, ...]) -> int:
        ranks = sum(options.index(code) for options, code in zip(choices, picked) if code)
        crowd = Counter(side for side in map(_side, picked) if side)
        return ranks + SIDE_CLASH_COST * sum(count - 1 for count in crowd.values())

    return list(min(itertools.product(*(options or [None] for options in choices)), key=cost))
