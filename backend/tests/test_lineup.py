from collections import Counter

import pytest

from app import models
from app.lineup import BENCH, place_team

LINES = {
    "goalkeeper": "goalkeeper",
    "left_back": "defense",
    "center_back": "defense",
    "right_back": "defense",
    "left_midfielder": "midfield",
    "midfielder": "midfield",
    "right_midfielder": "midfield",
    "defensive_midfielder": "midfield",
    "left_winger": "attack",
    "forward": "attack",
    "right_winger": "attack",
}


def _group(defense=3, midfield=3, attack=1) -> models.Group:
    return models.Group(owner_id=1, name="g", slug="g", defense_slots=defense,
                        midfield_slots=midfield, attack_slots=attack)


def _place(preferences: dict[int, list[str]], team_id=1, group=None, players=None):
    return place_team(team_id, players or list(preferences), preferences, LINES,
                      group or _group())


def _lines(placements) -> dict[int, str]:
    return {player_id: placement.line for player_id, placement in placements.items()}


@pytest.mark.parametrize("team_id", range(1, 9))
def test_the_second_choice_gives_way_to_a_player_with_no_other_option(team_id):
    placed = _place({1: ["forward", "midfielder"], 2: ["forward"]}, team_id=team_id)

    assert _lines(placed) == {1: "midfield", 2: "attack"}
    assert placed[1].position == "midfielder"


def test_a_player_whose_preferences_are_full_still_plays_on_another_line():
    placed = _place({1: ["forward"], 2: ["forward"]})

    assert BENCH not in _lines(placed).values()
    assert Counter(_lines(placed).values())["attack"] == 1


def test_the_side_of_the_preferred_position_is_kept():
    placed = _place({1: ["left_back"], 2: ["right_winger"]})

    assert placed[1] == ("defense", "left_back")
    assert placed[2] == ("attack", "right_winger")


def test_the_goal_stays_empty_when_nobody_plays_there():
    placed = _place({player_id: [] for player_id in range(1, 9)})

    assert "goalkeeper" not in _lines(placed).values()
    assert Counter(_lines(placed).values())[BENCH] == 1


def test_only_one_goalkeeper_takes_the_goal():
    placed = _place({1: ["goalkeeper"], 2: ["goalkeeper", "center_back"]})

    assert _lines(placed) == {1: "goalkeeper", 2: "defense"}


def test_players_beyond_the_slots_go_to_the_bench_without_positions_first():
    preferences = {1: ["forward"], 2: ["midfielder"], 3: ["midfielder"], 4: ["center_back"],
                   5: ["center_back"], 6: [], 7: [], 8: [], 9: []}

    lines = _lines(_place(preferences, group=_group(defense=2, midfield=2, attack=1)))

    assert [lines[player_id] for player_id in range(1, 6)] == [
        "attack", "midfield", "midfield", "defense", "defense"
    ]
    assert [lines[player_id] for player_id in range(6, 10)] == [BENCH] * 4


def test_the_bench_takes_whoever_fits_worst():
    preferences = {1: ["forward"], 2: ["forward"], 3: ["center_back"], 4: ["midfielder"]}

    lines = _lines(_place(preferences, group=_group(defense=1, midfield=1, attack=1)))

    assert lines[3] == "defense"
    assert lines[4] == "midfield"
    assert sorted([lines[1], lines[2]]) == ["attack", BENCH]


def test_players_without_positions_fill_the_open_slots():
    preferences = {1: ["forward"], 2: [], 3: [], 4: []}

    lines = _lines(_place(preferences, group=_group(defense=1, midfield=2, attack=1)))

    assert lines[1] == "attack"
    assert sorted(lines[p] for p in (2, 3, 4)) == ["defense", "midfield", "midfield"]


@pytest.mark.parametrize("team_id", range(1, 9))
def test_players_without_positions_spread_over_the_lines(team_id):
    lines = _lines(_place({player_id: [] for player_id in range(1, 6)}, team_id=team_id))

    assert Counter(lines.values()) == {"defense": 2, "midfield": 2, "attack": 1}


def test_the_draw_is_the_same_every_time_for_the_same_team():
    preferences = {player_id: [] for player_id in range(1, 8)}

    assert _place(preferences, team_id=42) == _place(preferences, team_id=42)


def test_the_draw_changes_between_teams():
    preferences = {player_id: [] for player_id in range(1, 8)}

    draws = {tuple(sorted(_lines(_place(preferences, team_id=t)).items())) for t in range(1, 20)}

    assert len(draws) > 1


@pytest.mark.parametrize("size", [5, 7, 8, 11])
def test_no_line_holds_more_than_its_slots(size):
    preferences = {player_id: ["forward", "midfielder"] for player_id in range(1, size + 1)}
    preferences[1] = ["goalkeeper"]

    counts = Counter(_lines(_place(preferences)).values())

    assert counts["goalkeeper"] == 1
    assert counts["defense"] <= 3 and counts["midfield"] <= 3 and counts["attack"] <= 1
    assert counts[BENCH] == max(0, size - 8)


def test_a_full_squad_of_forty_places_quickly():
    preferences = {player_id: ["forward", "midfielder", "center_back"]
                   for player_id in range(1, 41)}

    lines = _lines(_place(preferences, group=_group(defense=4, midfield=3, attack=3)))

    assert Counter(lines.values())[BENCH] == 30


def _teams(*groups):
    return [{"name": name, "player_ids": ids} for name, ids in groups]


def _day(api, group, home, away):
    return api.matchday(group, "2026-09-16", _teams(("BRANCO", home), ("AZUL", away)),
                        [{"home_team_index": 0, "away_team_index": 1,
                          "home_score": 0, "away_score": 0, "goals": []}])


def test_the_lineup_carries_line_position_and_photo(api, group):
    keeper, back, nobody = api.player(group), api.player(group), api.player(group)
    api.patch(f"/api/groups/{group}/players/{keeper}", json={"positions": ["goalkeeper"]})
    api.patch(f"/api/groups/{group}/players/{back}", json={"positions": ["left_back"]})
    version = api.put(f"/api/groups/{group}/players/{back}/photo",
                      content=b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
                      headers={"Content-Type": "application/octet-stream"}
                      ).json()["photo_version"]

    day = _day(api, group, [keeper, back, nobody], [])

    members = {m["player_id"]: m for s in day["standings"] for m in s["members"]}
    assert members[keeper]["line"] == "goalkeeper"
    assert members[back]["line"] == "defense"
    assert members[back]["position"] == "left_back"
    assert members[back]["photo_version"] == version
    assert members[nobody]["position"] is None
    assert members[nobody]["line"] in ("defense", "midfield", "attack")


def test_the_public_lineup_is_placed_too(api):
    group = api.group(visibility="public")
    slug = api.last_group["slug"]
    striker = api.player(group)
    api.patch(f"/api/groups/{group}/players/{striker}", json={"positions": ["forward"]})
    _day(api, group, [striker], [])

    day = api.client.get(f"/api/public/{slug}").json()["matchdays"][0]

    members = [m for s in day["standings"] for m in s["members"]]
    assert members[0]["line"] == "attack"
    assert members[0]["position"] == "forward"


def test_the_group_line_slots_change_who_goes_to_the_bench(api, group):
    players = [api.player(group) for _ in range(7)]
    api.patch(f"/api/groups/{group}", json={"defense_slots": 2, "midfield_slots": 2,
                                            "attack_slots": 1})

    day = _day(api, group, players, [])

    lines = Counter(m["line"] for s in day["standings"] for m in s["members"])
    assert lines[BENCH] == 2


def test_a_group_starts_with_three_three_one(api, group):
    body = api.get(f"/api/groups/{group}").json()

    assert (body["defense_slots"], body["midfield_slots"], body["attack_slots"]) == (3, 3, 1)


def test_the_owner_changes_the_line_slots(api, group):
    r = api.patch(f"/api/groups/{group}", json={"midfield_slots": 2})

    assert r.status_code == 200, r.text
    assert (r.json()["defense_slots"], r.json()["midfield_slots"]) == (3, 2)


@pytest.mark.parametrize("body", [
    {"defense_slots": 0, "midfield_slots": 0, "attack_slots": 0},
    {"defense_slots": 5, "midfield_slots": 5, "attack_slots": 1},
    {"defense_slots": -1},
    {"attack_slots": 11},
])
def test_line_slots_outside_one_to_ten_are_refused(api, group, body):
    r = api.patch(f"/api/groups/{group}", json=body)

    assert r.status_code == 422
    assert api.get(f"/api/groups/{group}").json()["defense_slots"] == 3
