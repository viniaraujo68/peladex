import pytest

from tests.conftest import PELADA_DAY

ROTATION = {
    "date": "2026-10-07",
    "teams": [
        {"name": "branco", "players": ["tico", "bento"]},
        {"name": "azul", "players": ["duda", "lelo"]},
        {"name": "verde", "players": ["biel", "beto"]},
    ],
    "matches": [
        {
            "home": "branco",
            "away": "azul",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "tico"}],
            "lineup_changes": [
                {"team": "branco", "player": "gil", "kind": "goalkeeper"},
                {"team": "azul", "player": "nico", "kind": "goalkeeper"},
            ],
        },
        {
            "home": "branco",
            "away": "verde",
            "home_score": 0,
            "away_score": 0,
            "lineup_changes": [
                {"team": "branco", "player": "gil", "kind": "goalkeeper"},
                {"team": "verde", "player": "nico", "kind": "goalkeeper"},
            ],
        },
        {
            "home": "verde",
            "away": "azul",
            "home_score": 1,
            "away_score": 2,
            "goals": [
                {"player": "lelo", "own_goal": True},
                {"player": "duda"},
                {"player": "lelo"},
            ],
            "lineup_changes": [
                {"team": "verde", "player": "nico", "kind": "goalkeeper"},
                {"team": "azul", "player": "gil", "kind": "goalkeeper"},
            ],
        },
        {
            "home": "azul",
            "away": "branco",
            "home_score": 0,
            "away_score": 0,
            "lineup_changes": [
                {"team": "azul", "player": "gil", "kind": "goalkeeper"},
                {"team": "branco", "player": "nico", "kind": "goalkeeper"},
            ],
        },
    ],
}

FIXED = {
    "date": "2026-10-14",
    "teams": [
        {"name": "branco", "players": ["tico", "bento", "zeca"], "goalkeeper": "zeca"},
        {"name": "azul", "players": ["duda", "lelo", "gil"], "goalkeeper": "gil"},
    ],
    "matches": [
        {"home": "branco", "away": "azul", "home_score": 0, "away_score": 0},
        {
            "home": "branco",
            "away": "azul",
            "home_score": 0,
            "away_score": 1,
            "goals": [{"player": "duda"}],
            "lineup_changes": [
                {"team": "azul", "player": "gil", "kind": "out"},
                {"team": "azul", "player": "biel", "kind": "goalkeeper"},
            ],
        },
        {
            "home": "azul",
            "away": "branco",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "lelo"}],
        },
    ],
}

SINGLE = {
    "date": "2026-10-21",
    "teams": [
        {"name": "branco", "players": ["tico", "bento", "gil"], "goalkeeper": "gil"},
        {"name": "azul", "players": ["duda", "lelo"]},
    ],
    "matches": [
        {
            "home": "branco",
            "away": "azul",
            "home_score": 3,
            "away_score": 2,
            "goals": [
                {"player": "tico"},
                {"player": "tico"},
                {"player": "bento"},
                {"player": "duda"},
                {"player": "lelo"},
            ],
        },
    ],
}


def ranking(api, group: int, query: str = "") -> dict[str, dict]:
    r = api.get(f"/api/groups/{group}/stats{query}")
    assert r.status_code == 200, r.text
    return {row["name"]: row for row in r.json()["ranking"]}


def keeping(api, group: int, query: str = "") -> dict[str, dict]:
    return {
        name: row["goalkeeping"]
        for name, row in ranking(api, group, query).items()
        if row["goalkeeping"] is not None
    }


def player_ids(api, group: int) -> dict[str, int]:
    return {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def counts(record: dict) -> tuple:
    return tuple(
        record[key]
        for key in (
            "matchdays",
            "matches",
            "wins",
            "draws",
            "losses",
            "goals_conceded",
            "clean_sheets",
            "best_clean_sheet_streak",
        )
    )


@pytest.fixture
def season(api, group) -> int:
    api.record_days(group, [ROTATION, FIXED, SINGLE])
    return group


def test_rotating_goalkeepers_count_every_match_they_kept_goal_for_any_team(api, group):
    api.record_day(group, ROTATION)
    keepers = keeping(api, group)

    assert set(keepers) == {"gil", "nico"}
    assert counts(keepers["gil"]) == (1, 4, 2, 2, 0, 1, 3, 2)
    assert counts(keepers["nico"]) == (1, 4, 0, 2, 2, 3, 2, 1)


def test_an_own_goal_against_the_keepers_team_is_conceded(api, group):
    api.record_day(group, ROTATION)
    gil = keeping(api, group)["gil"]

    assert gil["goals_conceded"] == 1
    assert gil["goals_conceded_per_match"] == 0.25


def test_a_fixed_goalkeeper_keeps_every_match_of_his_team_except_the_ones_he_is_out_of(api, group):
    api.record_day(group, FIXED)
    keepers = keeping(api, group)

    assert set(keepers) == {"zeca", "gil", "biel"}
    assert counts(keepers["zeca"]) == (1, 3, 0, 1, 2, 2, 1, 1)
    assert counts(keepers["gil"]) == (1, 2, 1, 1, 0, 0, 2, 2)
    assert counts(keepers["biel"]) == (1, 1, 1, 0, 0, 0, 1, 1)


def test_clean_sheets_and_the_streak_run_across_matchdays_in_order(api, season):
    gil = keeping(api, season)["gil"]

    assert (gil["matchdays"], gil["matches"]) == (2, 6)
    assert (gil["clean_sheets"], gil["clean_sheet_rate"]) == (5, 5 / 6)
    assert gil["best_clean_sheet_streak"] == 3
    assert round(gil["goals_conceded_per_match"], 6) == round(1 / 6, 6)


def test_the_win_rate_in_goal_follows_the_group_points(api, season):
    gil = keeping(api, season)["gil"]
    assert (gil["wins"], gil["draws"], gil["losses"]) == (3, 3, 0)
    assert round(gil["win_rate"], 6) == round(12 / 18, 6)

    r = api.patch(f"/api/groups/{season}", json={"win_points": 2, "draw_points": 1})
    assert r.status_code == 200, r.text
    assert keeping(api, season)["gil"]["win_rate"] == 0.75


def test_goalkeeping_follows_the_period_and_the_matchday_type(api, season):
    later = keeping(api, season, "?date_from=2026-10-14")
    assert set(later) == {"zeca", "gil", "biel"}
    assert (later["gil"]["matches"], later["gil"]["goals_conceded"]) == (2, 0)

    single = keeping(api, season, "?matchday_type=single")
    assert set(single) == {"gil"}
    assert counts(single["gil"]) == (1, 1, 1, 0, 0, 2, 0, 0)

    every = keeping(api, season, "?matchday_type=all")
    assert counts(every["gil"]) == (3, 7, 4, 3, 0, 3, 5, 3)


def test_the_player_detail_carries_goalkeeping_only_for_keepers(api, season):
    ids = player_ids(api, season)
    base = f"/api/groups/{season}/players"

    gil = api.get(f"{base}/{ids['gil']}/detail").json()["summary"]["goalkeeping"]
    assert counts(gil) == (2, 6, 3, 3, 0, 1, 5, 3)
    assert api.get(f"{base}/{ids['tico']}/detail").json()["summary"]["goalkeeping"] is None

    filtered = api.get(f"{base}/{ids['gil']}/detail?date_to=2026-10-07").json()["summary"]
    assert filtered["goalkeeping"]["matches"] == 4


def test_a_day_without_goalkeepers_keeps_every_stat_as_it_was(api, group):
    api.record_day(group, PELADA_DAY)
    ids = player_ids(api, group)
    query = "?date_to=2026-09-16"
    stats_before = api.get(f"/api/groups/{group}/stats{query}")
    detail_before = api.get(f"/api/groups/{group}/players/{ids['tico']}/detail{query}")

    api.record_days(group, [ROTATION, FIXED])

    stats_after = api.get(f"/api/groups/{group}/stats{query}")
    detail_after = api.get(f"/api/groups/{group}/players/{ids['tico']}/detail{query}")
    assert stats_after.text == stats_before.text
    assert detail_after.text == detail_before.text

    body = stats_after.json()
    assert all(row["goalkeeping"] is None for row in body["ranking"] + body["previous_ranking"])
    assert detail_after.json()["summary"]["goalkeeping"] is None

    mixed = ranking(api, group)
    assert mixed["tico"]["goalkeeping"] is None
    assert mixed["gil"]["goalkeeping"]["matches"] == 6


def test_the_mcp_player_carries_goalkeeping_only_for_keepers(api, season, mcp_public):
    api.patch(f"/api/groups/{season}", json={"visibility": "public"})
    slug = api.last_group["slug"]

    gil = mcp_public.ok("player", group=slug, name="gil")
    assert gil["goalkeeping"] == {
        "matchdays": 2,
        "matches": 6,
        "wins": 3,
        "draws": 3,
        "losses": 0,
        "win_rate": 0.667,
        "goals_conceded": 1,
        "goals_conceded_per_match": 0.167,
        "clean_sheets": 5,
        "clean_sheet_rate": 0.833,
        "best_clean_sheet_streak": 3,
    }
    assert "goalkeeping" not in mcp_public.ok("player", group=slug, name="tico")


def test_the_mcp_lists_who_concedes_the_least(api, season, mcp_public):
    api.patch(f"/api/groups/{season}", json={"visibility": "public"})
    slug = api.last_group["slug"]

    board = mcp_public.ok("goalkeepers", group=slug)
    assert board["goalkeepers_total"] == 4
    assert [(row["name"], row["goals_conceded_per_match"]) for row in board["goalkeepers"]] == [
        ("biel", 0.0),
        ("gil", 0.167),
        ("zeca", 0.667),
        ("nico", 0.75),
    ]

    later = mcp_public.ok("goalkeepers", group=slug, date_from="2026-10-14", limit=2)
    assert later["goalkeepers_total"] == 3
    assert [(row["name"], row["matches"]) for row in later["goalkeepers"]] == [
        ("gil", 2),
        ("biel", 1),
    ]

    single = mcp_public.ok("goalkeepers", group=slug, matchday_type="single")
    assert [row["name"] for row in single["goalkeepers"]] == ["gil"]


def test_outfield_matches_leave_out_the_matches_in_goal(api, season):
    api.record_day(
        season,
        {
            "date": "2026-10-28",
            "teams": [
                {"name": "branco", "players": ["tico", "bento"]},
                {"name": "azul", "players": ["duda", "lelo"]},
                {"name": "verde", "players": ["biel", "beto"]},
            ],
            "matches": [
                {
                    "home": "branco",
                    "away": "azul",
                    "home_score": 0,
                    "away_score": 0,
                    "lineup_changes": [
                        {"team": "branco", "player": "biel", "kind": "goalkeeper"},
                    ],
                },
                {
                    "home": "branco",
                    "away": "verde",
                    "home_score": 1,
                    "away_score": 0,
                    "goals": [{"player": "tico"}],
                },
                {"home": "verde", "away": "azul", "home_score": 0, "away_score": 0},
            ],
        },
    )
    rows = ranking(api, season)
    outfield = {
        name: (
            row["outfield_matchdays"],
            row["outfield_matches"],
            row["outfield_matches_per_matchday"],
        )
        for name, row in rows.items()
    }

    assert (rows["gil"]["matchdays"], rows["gil"]["matches"]) == (2, 6)
    assert outfield["gil"] == (0, 0, 0.0)
    assert (rows["biel"]["matchdays"], rows["biel"]["matches"]) == (3, 6)
    assert outfield["biel"] == (2, 4, 2.0)
    assert (rows["tico"]["matchdays"], rows["tico"]["matches"]) == (3, 8)
    assert outfield["tico"][:2] == (3, 8)
