from collections import Counter

import pytest

from app import models
from app.lineup import BENCH, default_formation, place_team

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


def _group(outfield_players=7) -> models.Group:
    return models.Group(owner_id=1, name="g", slug="g", outfield_players=outfield_players)


def _place(preferences: dict[int, list[str]], matchday_id=1, group=None, rates=None):
    return place_team(matchday_id, list(preferences), preferences, LINES, group or _group(),
                      rates or {})


def _lines(placements) -> dict[int, str]:
    return {player_id: placement.line for player_id, placement in placements.items()}


def _squad(*positions: list[str]) -> dict[int, list[str]]:
    return {player_id: list(choice) for player_id, choice in enumerate(positions, start=1)}


@pytest.mark.parametrize(("outfield", "expected"), [
    (10, (4, 4, 2)), (9, (4, 3, 2)), (8, (3, 3, 2)), (7, (3, 3, 1)), (6, (3, 2, 1)),
    (5, (2, 2, 1)), (4, (2, 1, 1)), (3, (1, 1, 1)), (0, (0, 0, 0)),
])
def test_each_team_size_has_a_default_formation(outfield, expected):
    formation = default_formation(outfield)

    assert (formation["defense"], formation["midfield"], formation["attack"]) == expected


@pytest.mark.parametrize("matchday_id", range(1, 9))
def test_players_without_positions_play_the_default_formation(matchday_id):
    lines = _lines(_place(_squad(*[[]] * 7), matchday_id=matchday_id))

    assert Counter(lines.values()) == {"defense": 3, "midfield": 3, "attack": 1}


def test_a_team_of_six_plays_three_two_one():
    lines = _lines(_place(_squad(*[[]] * 6)))

    assert Counter(lines.values()) == {"defense": 3, "midfield": 2, "attack": 1}


def test_the_formation_bends_to_the_positions():
    squad = _squad(*[["center_back"]] * 4, *[["midfielder"]] * 2, ["forward"])

    lines = _lines(_place(squad))

    assert Counter(lines.values()) == {"defense": 4, "midfield": 2, "attack": 1}


def test_a_line_bends_by_one_at_most():
    squad = _squad(*[["center_back"]] * 5, *[["midfielder"]] * 2)

    lines = _lines(_place(squad))

    assert Counter(lines.values()) == {"defense": 4, "midfield": 2, "attack": 1}


def test_a_line_with_a_default_slot_never_empties():
    squad = _squad(*[["center_back"]] * 3, *[["midfielder"]] * 3)

    lines = _lines(_place(squad))

    assert Counter(lines.values()) == {"defense": 3, "midfield": 2, "attack": 1}


@pytest.mark.parametrize("matchday_id", range(1, 9))
def test_the_second_choice_comes_before_bending_the_formation(matchday_id):
    squad = _squad(["forward", "midfielder"], ["forward"], *[["center_back"]] * 3,
                   *[["midfielder"]] * 2)

    placed = _place(squad, matchday_id=matchday_id)

    assert _lines(placed)[1] == "midfield" and _lines(placed)[2] == "attack"
    assert placed[1].position == "midfielder"


def test_bending_comes_before_playing_off_preference():
    lines = _lines(_place(_squad(*[["forward"]] * 7)))

    assert Counter(lines.values())["attack"] == 2
    assert BENCH not in lines.values()


def test_the_side_of_the_preferred_position_is_kept():
    placed = _place(_squad(["left_back"], ["right_winger"], *[[]] * 5))

    assert placed[1] == ("defense", "left_back")
    assert placed[2] == ("attack", "right_winger")


def _positions(placements, *player_ids) -> list[str | None]:
    return [placements[player_id].position for player_id in player_ids]


def test_a_full_back_moves_to_the_free_side_instead_of_doubling_one():
    placed = _place(_squad(
        ["center_back", "right_back", "left_back"],
        ["right_back", "left_back"],
        ["right_back", "left_back"],
        ["midfielder"], ["midfielder"], ["midfielder"], ["forward"],
    ))

    assert placed[1] == ("defense", "center_back")
    assert sorted(_positions(placed, 2, 3)) == ["left_back", "right_back"]


def test_a_side_is_shared_when_nobody_can_move():
    placed = _place(_squad(
        ["right_back"], ["right_back"], ["center_back"],
        ["midfielder"], ["midfielder"], ["midfielder"], ["forward"],
    ))

    assert _positions(placed, 1, 2, 3) == ["right_back", "right_back", "center_back"]


def test_the_centre_takes_more_than_one_player():
    placed = _place(_squad(
        ["center_back", "left_back"], ["center_back", "right_back"], ["center_back"],
        ["midfielder"], ["midfielder"], ["midfielder"], ["forward"],
    ))

    assert _positions(placed, 1, 2, 3) == ["center_back"] * 3


def test_the_goal_stays_empty_when_nobody_plays_there():
    lines = _lines(_place(_squad(*[[]] * 8)))

    assert "goalkeeper" not in lines.values()
    assert Counter(lines.values())[BENCH] == 1


def test_the_goalkeeper_does_not_count_for_the_outfield_players():
    lines = _lines(_place(_squad(*[[]] * 6, ["goalkeeper"])))

    assert Counter(lines.values()) == {"goalkeeper": 1, "defense": 3, "midfield": 2, "attack": 1}


def test_only_one_goalkeeper_takes_the_goal():
    lines = _lines(_place(_squad(["goalkeeper"], ["goalkeeper", "center_back"], *[[]] * 6)))

    assert lines[1] == "goalkeeper" and lines[2] == "defense"


def test_players_beyond_the_outfield_count_go_to_the_bench_without_positions_first():
    squad = _squad(["forward"], ["midfielder"], ["midfielder"], ["center_back"], ["center_back"],
                   *[[]] * 4)

    lines = _lines(_place(squad, group=_group(outfield_players=5)))

    assert [lines[player_id] for player_id in range(1, 6)] == [
        "attack", "midfield", "midfield", "defense", "defense"
    ]
    assert [lines[player_id] for player_id in range(6, 10)] == [BENCH] * 4


def test_the_bench_takes_whoever_fits_worst():
    squad = _squad(["forward"], ["forward"], ["center_back"], ["midfielder"])

    lines = _lines(_place(squad, group=_group(outfield_players=3)))

    assert lines[3] == "defense" and lines[4] == "midfield"
    assert sorted([lines[1], lines[2]]) == ["attack", BENCH]


@pytest.mark.parametrize("matchday_id", range(1, 9))
def test_between_equal_fits_the_worst_win_rate_goes_to_the_bench(matchday_id):
    squad = _squad(*[[]] * 9)
    rates = {1: 0.9, 2: 0.2, 3: 0.8, 4: 0.7, 5: 0.1, 6: 0.6, 7: 0.5, 8: 0.4, 9: 0.3}

    lines = _lines(_place(squad, matchday_id=matchday_id, rates=rates))

    assert sorted(pid for pid, line in lines.items() if line == BENCH) == [2, 5]


@pytest.mark.parametrize("matchday_id", range(1, 9))
def test_a_player_without_history_goes_to_the_bench_before_the_worst_win_rate(matchday_id):
    squad = _squad(*[[]] * 8)
    rates = {pid: 0.1 * pid for pid in range(1, 8)}

    lines = _lines(_place(squad, matchday_id=matchday_id, rates=rates))

    assert [pid for pid, line in lines.items() if line == BENCH] == [8]


@pytest.mark.parametrize("matchday_id", range(1, 9))
def test_the_win_rate_never_beats_the_fit_on_the_bench(matchday_id):
    squad = _squad(["forward"], ["midfielder"], ["midfielder"], ["center_back"], ["center_back"],
                   [], [])
    rates = {1: 0.1, 2: 0.1, 3: 0.1, 4: 0.1, 5: 0.1, 6: 0.9, 7: 0.9}

    lines = _lines(_place(squad, matchday_id=matchday_id, group=_group(outfield_players=5),
                          rates=rates))

    assert [lines[6], lines[7]] == [BENCH, BENCH]


def test_the_draw_is_the_same_every_time_for_the_same_team():
    squad = _squad(*[[]] * 8)

    assert _place(squad, matchday_id=42) == _place(squad, matchday_id=42)


def test_the_draw_changes_between_days():
    squad = _squad(*[[]] * 8)

    draws = {tuple(sorted(_lines(_place(squad, matchday_id=day)).items())) for day in range(1, 20)}

    assert len(draws) > 1


def test_the_draw_changes_when_the_team_changes():
    def pattern(first):
        placed = _place({player_id: [] for player_id in range(first, first + 8)})
        return tuple(placed[player_id].line for player_id in sorted(placed))

    assert len({pattern(first) for first in range(1, 20)}) > 1


def test_a_full_squad_of_forty_places_quickly():
    squad = _squad(*[["forward", "midfielder", "center_back"]] * 40)

    lines = _lines(_place(squad, group=_group(outfield_players=10)))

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


def test_the_outfield_count_changes_who_goes_to_the_bench(api, group):
    players = [api.player(group) for _ in range(7)]
    api.patch(f"/api/groups/{group}", json={"outfield_players": 5})

    day = _day(api, group, players, [])

    lines = Counter(m["line"] for s in day["standings"] for m in s["members"])
    assert lines[BENCH] == 2


def test_a_group_starts_with_seven_outfield_players(api, group):
    assert api.get(f"/api/groups/{group}").json()["outfield_players"] == 7


def test_the_owner_changes_the_outfield_count(api, group):
    r = api.patch(f"/api/groups/{group}", json={"outfield_players": 6})

    assert r.status_code == 200, r.text
    assert r.json()["outfield_players"] == 6


@pytest.mark.parametrize("count", [0, -1, 11])
def test_an_outfield_count_outside_one_to_ten_is_refused(api, group, count):
    r = api.patch(f"/api/groups/{group}", json={"outfield_players": count})

    assert r.status_code == 422
    assert api.get(f"/api/groups/{group}").json()["outfield_players"] == 7


def test_editing_a_day_keeps_the_lineup(api, group):
    home = [api.player(group) for _ in range(8)]
    away = [api.player(group) for _ in range(8)]
    day = _day(api, group, home, away)
    _day(api, group, away, home)
    before = {m["player_id"]: m["line"] for s in day["standings"] for m in s["members"]}

    body = {"date": day["date"], "teams": _teams(("BRANCO", home), ("AZUL", away)),
            "matches": [{"home_team_index": 0, "away_team_index": 1, "home_score": 1,
                         "away_score": 0, "goals": [{"player_id": home[0]}]}]}
    edited = api.put(f"/api/groups/{group}/matchdays/{day['id']}", json=body).json()

    after = {m["player_id"]: m["line"] for s in edited["standings"] for m in s["members"]}
    assert after == before


def test_the_bench_follows_the_win_rate_from_the_days_before(api, group):
    winners = [api.player(group) for _ in range(4)]
    losers = [api.player(group) for _ in range(4)]
    api.matchday(group, "2026-09-09", _teams(("BRANCO", winners), ("AZUL", losers)),
                 [{"home_team_index": 0, "away_team_index": 1,
                   "home_score": 2, "away_score": 0, "goals": []}])
    newcomer = api.player(group)
    api.patch(f"/api/groups/{group}", json={"outfield_players": 3})

    day = _day(api, group, [*winners[:3], losers[0]], [newcomer, *losers[1:3], winners[3]])

    benched = {team["name"]: [m["player_id"] for m in team["members"] if m["line"] == BENCH]
               for team in day["standings"]}
    assert benched == {"branco": [losers[0]], "azul": [newcomer]}
