import random
from collections.abc import Iterable
from functools import cache
from typing import NamedTuple

from . import models

FIELD_LINES = ("goalkeeper", "defense", "midfield", "attack")
BENCH = "bench"
GOALKEEPER_SLOTS = 1
OFF_PREFERENCE = 100
NO_POSITION = OFF_PREFERENCE + 1
BENCHED = 1000
PREFERENCE_WEIGHT = 100
SLOT_FIELDS = ("defense_slots", "midfield_slots", "attack_slots")


class Placement(NamedTuple):
    line: str
    position: str | None


def _line_costs(preferences: list[str],
                lines: dict[str, str]) -> dict[str, tuple[int, str | None]]:
    costs: dict[str, tuple[int, str | None]] = {}
    for rank, code in enumerate(preferences):
        costs.setdefault(lines[code], (rank, code))
    fallback = (OFF_PREFERENCE if preferences else NO_POSITION, None)
    for line in FIELD_LINES[1:]:
        costs.setdefault(line, fallback)
    return costs


def place_team(team_id: int, player_ids: Iterable[int], preferences: dict[int, list[str]],
               lines: dict[str, str], group: models.Group) -> dict[int, Placement]:
    order = sorted(player_ids)
    random.Random(team_id).shuffle(order)
    costs = [_line_costs(preferences.get(player_id, []), lines) for player_id in order]
    capacity = (GOALKEEPER_SLOTS, group.defense_slots, group.midfield_slots, group.attack_slots)

    @cache
    def cheapest(index: int, free: tuple[int, ...]) -> tuple[int, tuple[str, ...]]:
        if index == len(order):
            return 0, ()
        best: tuple[int, tuple[str, ...]] | None = None
        for slot, line in enumerate(FIELD_LINES):
            if not free[slot] or line not in costs[index]:
                continue
            left = free[:slot] + (free[slot] - 1,) + free[slot + 1:]
            rest_cost, rest = cheapest(index + 1, left)
            crowding = capacity[slot] - free[slot]
            cost = costs[index][line][0] * PREFERENCE_WEIGHT + crowding + rest_cost
            if best is None or cost < best[0]:
                best = (cost, (line, *rest))
        rest_cost, rest = cheapest(index + 1, free)
        benched = BENCHED * PREFERENCE_WEIGHT + rest_cost
        if best is None or benched < best[0]:
            best = (benched, (BENCH, *rest))
        return best

    _, chosen = cheapest(0, capacity)
    return {
        player_id: Placement(line, None if line == BENCH else costs[index][line][1])
        for index, (player_id, line) in enumerate(zip(order, chosen))
    }
