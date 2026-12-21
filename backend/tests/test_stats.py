import pytest

from app.services import min_qualifying_matchdays
from tests.conftest import PELADA_DAY

FOUR_DAYS = [
    {
        "date": "2026-09-03",
        "teams": [
            {"name": "branco", "players": ["ana", "bia", "caio"]},
            {"name": "azul", "players": ["davi", "edu", "fabio"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 2,
                "away_score": 0,
                "goals": [{"player": "ana"}, {"player": "bia"}],
            },
        ],
    },
    {
        "date": "2026-09-10",
        "teams": [
            {"name": "branco", "players": ["ana", "bia", "davi"]},
            {"name": "azul", "players": ["caio", "edu", "fabio"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "bia"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 3,
                "away_score": 0,
                "goals": [{"player": "ana"}, {"player": "ana"}, {"player": "bia"}],
            },
        ],
    },
    {
        "date": "2026-09-17",
        "teams": [
            {"name": "branco", "players": ["ana", "bia", "edu"]},
            {"name": "azul", "players": ["caio", "davi", "fabio"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 2,
                "away_score": 1,
                "goals": [{"player": "ana"}, {"player": "bia"}, {"player": "caio"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
        ],
    },
    {
        "date": "2026-09-24",
        "teams": [
            {"name": "branco", "players": ["ana", "bia", "fabio"]},
            {"name": "azul", "players": ["caio", "davi", "edu"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
        ],
    },
]

GUEST_ON_THE_LAST_DAY = [
    {
        "date": "2026-09-03",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio"}],
            },
        ],
    },
    {
        "date": "2026-09-10",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "bia"}],
            },
            {
                "home": "azul",
                "away": "branco",
                "home_score": 2,
                "away_score": 0,
                "goals": [{"player": "caio"}, {"player": "davi"}],
            },
        ],
    },
    {
        "date": "2026-09-17",
        "teams": [
            {"name": "branco", "players": ["ana", "zeca"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "zeca"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 2,
                "away_score": 0,
                "goals": [{"player": "zeca"}, {"player": "ana"}],
            },
        ],
    },
]

GUEST_ON_ONE_OF_FOUR_DAYS = [
    {
        "date": "2026-08-27",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {"home": "branco", "away": "azul", "home_score": 0, "away_score": 0},
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio"}],
            },
        ],
    },
    *GUEST_ON_THE_LAST_DAY,
]


def test_the_real_matchday_produces_the_expected_table(api, group):
    api.record_day(group, PELADA_DAY)
    stats = api.get(f"/api/groups/{group}/stats").json()
    assert stats["total_matchdays"] == 1
    assert stats["total_matches"] == 8
    assert stats["total_goals"] == 6

    by_name = {row["name"]: row for row in stats["ranking"]}
    tico = by_name["tico"]
    assert tico["matches"] == 6
    assert (tico["wins"], tico["draws"], tico["losses"]) == (3, 3, 0)
    assert tico["points"] == 12
    assert round(tico["win_rate"], 4) == round(12 / 18, 4)
    assert tico["goals"] == 3
    assert tico["titles"] == 1
    assert tico["mvp_count"] == 1

    lelo = by_name["lelo"]
    assert lelo["points"] == 4
    assert round(lelo["win_rate"], 4) == round(4 / 15, 4)
    assert lelo["titles"] == 0

    tuca = by_name["tuca"]
    assert (tuca["wins"], tuca["draws"], tuca["losses"]) == (0, 3, 2)
    assert tuca["points"] == 3


def test_the_stats_report_the_draw_rate(api, group):
    api.record_day(group, PELADA_DAY)
    stats = api.get(f"/api/groups/{group}/stats").json()
    assert round(stats["draw_rate"], 6) == round(5 / 8, 6)


def test_evolution_pads_series_before_a_player_debuts(api, group):
    api.record_days(group, FOUR_DAYS)
    evolution = api.get(f"/api/groups/{group}/evolution").json()
    assert len(evolution["dates"]) == 4
    for series in evolution["series"]:
        assert len(series["win_rate"]) == 4
        assert series["win_rate"][-1] is not None


def test_partner_stats_need_a_minimum_of_shared_days(api, group):
    api.record_days(group, FOUR_DAYS)
    players = {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}

    tight = api.get(
        f"/api/groups/{group}/players/{players['ana']}/detail?min_matchdays=4"
    ).json()
    assert [p["name"] for p in tight["partners"]] == ["bia"]
    assert tight["partners"][0]["matchdays"] == 4

    loose = api.get(
        f"/api/groups/{group}/players/{players['ana']}/detail?min_matchdays=1"
    ).json()
    assert len(loose["partners"]) == 5

    bia = next(p for p in loose["partners"] if p["name"] == "bia")
    assert (bia["matchdays"], bia["matchdays_without"]) == (4, 0)
    assert bia["win_rate_without"] is None
    assert bia["delta"] is None

    caio = next(p for p in loose["partners"] if p["name"] == "caio")
    assert (caio["matchdays"], caio["matchdays_without"]) == (1, 3)
    assert caio["delta"] is not None


def test_player_history_lists_every_day_they_played(api, group):
    api.record_days(group, FOUR_DAYS)
    players = {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}
    detail = api.get(f"/api/groups/{group}/players/{players['ana']}/detail").json()
    assert len(detail["history"]) == 4
    assert [row["date"] for row in detail["history"]][0] == "2026-09-24"
    assert all(row["team_name"] == "branco" for row in detail["history"])
    assert detail["summary"]["titles"] == 3
    assert [row["champion"] for row in detail["history"]] == [False, True, True, True]


def test_opponent_stats_are_the_head_to_head_of_the_day(api, group):
    api.record_days(group, FOUR_DAYS)
    players = {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}
    detail = api.get(f"/api/groups/{group}/players/{players['ana']}/detail?min_matchdays=1").json()
    caio = next(o for o in detail["opponents"] if o["name"] == "caio")
    assert caio["matchdays"] == 3
    bia = [o for o in detail["opponents"] if o["name"] == "bia"]
    assert bia == []


def test_a_group_with_no_matchdays_reports_empty_stats(api, group):
    stats = api.get(f"/api/groups/{group}/stats").json()
    assert stats["ranking"] == []
    assert stats["total_matchdays"] == 0
    assert stats["draw_rate"] == 0


@pytest.mark.parametrize(
    ("total", "expected"),
    [(0, 0), (1, 1), (2, 1), (3, 1), (4, 2), (6, 2), (7, 3), (9, 3), (10, 4), (15, 5), (40, 14)],
)
def test_the_qualifying_minimum_is_a_third_of_the_days(total, expected):
    assert min_qualifying_matchdays(total) == expected


def test_players_below_the_minimum_rank_after_the_qualified_ones(api, group):
    api.record_days(group, GUEST_ON_ONE_OF_FOUR_DAYS)
    stats = api.get(f"/api/groups/{group}/stats").json()
    assert stats["min_qualifying_matchdays"] == 2

    by_name = {row["name"]: row for row in stats["ranking"]}
    assert by_name["zeca"]["win_rate"] == 1.0
    assert by_name["zeca"]["qualified"] is False
    assert all(by_name[name]["qualified"] for name in ("ana", "bia", "caio", "davi"))
    assert stats["ranking"][-1]["name"] == "zeca"


def test_goal_rates_are_reported_per_match_and_per_day(api, group):
    api.record_days(group, FOUR_DAYS)
    ana = next(
        row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
        if row["name"] == "ana"
    )
    assert (ana["goals"], ana["matches"], ana["matchdays"]) == (7, 8, 4)
    assert ana["goals_per_match"] == pytest.approx(7 / 8)
    assert ana["goals_per_matchday"] == pytest.approx(7 / 4)
    assert ana["contributions_per_match"] == pytest.approx(7 / 8)
    assert ana["assists_per_match"] is None


def test_goal_share_is_measured_against_the_goals_of_the_players_teams(api, group):
    api.record_days(group, FOUR_DAYS)
    by_name = {
        row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    assert by_name["ana"]["team_goals"] == 11
    assert by_name["ana"]["goal_share"] == pytest.approx(7 / 11)
    assert by_name["ana"]["contribution_share"] == pytest.approx(7 / 11)
    assert by_name["fabio"]["team_goals"] == 2
    assert by_name["fabio"]["goal_share"] == 0


def test_goal_share_is_empty_when_the_players_teams_never_scored(api, group):
    day = {
        "date": "2026-09-24",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "gil"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio"}],
            },
        ],
    }
    api.record_day(group, day)
    by_name = {
        row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    assert by_name["ana"]["team_goals"] == 0
    assert by_name["ana"]["goal_share"] is None
    assert by_name["gil"]["team_goals"] == 1
    assert by_name["gil"]["goal_share"] == 0


def test_evolution_carries_the_running_matches_and_days(api, group):
    api.record_days(group, GUEST_ON_THE_LAST_DAY)
    evolution = api.get(f"/api/groups/{group}/evolution").json()
    series = {s["name"]: s for s in evolution["series"]}
    assert series["bia"]["scorer_matches"] == [2, 4, 4]
    assert series["bia"]["scorer_matchdays"] == [1, 2, 2]
    assert series["zeca"]["scorer_matches"] == [0, 0, 2]
    assert (series["bia"]["matchdays"], series["zeca"]["matchdays"]) == (2, 1)


def test_ranks_follow_the_win_rate_and_report_the_rank_before_the_last_day(api, group):
    api.record_days(group, GUEST_ON_THE_LAST_DAY)
    by_name = {
        row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    assert (by_name["zeca"]["rank"], by_name["zeca"]["previous_rank"]) == (1, None)
    assert (by_name["ana"]["rank"], by_name["ana"]["previous_rank"]) == (2, 1)
    assert (by_name["bia"]["rank"], by_name["bia"]["previous_rank"]) == (3, 1)
    assert (by_name["caio"]["rank"], by_name["davi"]["rank"]) == (4, 4)


def test_recent_form_lists_the_team_position_of_each_day(api, group):
    api.record_days(group, GUEST_ON_THE_LAST_DAY)
    ana = next(
        row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
        if row["name"] == "ana"
    )
    assert [(f["position"], f["teams"], f["champion"]) for f in ana["recent_form"]] == [
        (1, 2, False), (2, 2, False), (1, 2, True)
    ]
    assert ana["matches_per_matchday"] == 2.0


def test_streaks_count_goals_and_attendance_up_to_the_latest_day(api, group):
    api.record_days(group, GUEST_ON_THE_LAST_DAY)
    by_name = {
        row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    ana, bia, caio = by_name["ana"], by_name["bia"], by_name["caio"]
    assert (ana["goal_streak"], ana["goal_drought"], ana["presence_streak"]) == (1, 0, 3)
    assert (bia["goal_streak"], bia["presence_streak"], bia["absent_matchdays"]) == (1, 0, 1)
    assert (caio["goal_streak"], caio["goal_drought"], caio["absent_matchdays"]) == (0, 1, 0)


CLEAN_SHEETS = [
    {
        "date": "2026-09-03",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "gil"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
            {"home": "branco", "away": "azul", "home_score": 0, "away_score": 0},
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio"}],
            },
        ],
    },
    {
        "date": "2026-09-10",
        "teams": [
            {"name": "branco", "players": ["ana", "caio"]},
            {"name": "azul", "players": ["bia", "davi"]},
        ],
        "matches": [
            {"home": "branco", "away": "azul", "home_score": 0, "away_score": 0},
            {
                "home": "branco",
                "away": "azul",
                "home_score": 2,
                "away_score": 0,
                "goals": [{"player": "ana"}, {"player": "caio"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
        ],
    },
    {
        "date": "2026-09-17",
        "teams": [
            {"name": "branco", "players": ["ana", "davi"]},
            {"name": "azul", "players": ["caio", "gil"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio"}],
            },
            {"home": "azul", "away": "branco", "home_score": 0, "away_score": 0},
        ],
    },
]


def test_the_clean_sheet_record_counts_matches_in_a_row_across_the_days_played(api, group):
    api.record_days(group, CLEAN_SHEETS)
    best = {
        row["name"]: row["best_clean_sheet_streak"]
        for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    assert best == {"ana": 3, "bia": 2, "caio": 7, "davi": 1, "gil": 4}


def test_the_player_detail_carries_the_rank_movement(api, group):
    api.record_days(group, GUEST_ON_THE_LAST_DAY)
    players = {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}
    summary = api.get(f"/api/groups/{group}/players/{players['bia']}/detail").json()["summary"]
    assert (summary["rank"], summary["previous_rank"]) == (3, 1)


def test_stats_carry_the_ranking_before_the_last_day(api, group):
    api.record_days(group, GUEST_ON_THE_LAST_DAY)
    stats = api.get(f"/api/groups/{group}/stats").json()
    previous = {row["name"]: row for row in stats["previous_ranking"]}
    assert set(previous) == {"ana", "bia", "caio", "davi"}
    assert previous["ana"]["matchdays"] == 2
    assert previous["ana"]["goals"] == 1


def test_a_single_day_has_no_previous_ranking(api, group):
    api.record_day(group, PELADA_DAY)
    assert api.get(f"/api/groups/{group}/stats").json()["previous_ranking"] == []


TWO_DAYS_WITH_ASSISTS = [
    {
        "date": "2026-09-03",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 2,
                "away_score": 0,
                "goals": [{"player": "ana", "assist": "bia"}, {"player": "ana", "assist": "bia"}],
            },
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "caio", "assist": "davi"}],
            },
        ],
    },
    {
        "date": "2026-09-10",
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "branco",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "davi", "assist": "caio"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "bia"}],
            },
        ],
    },
]


def test_top_scorer_of_the_day_counts_every_player_tied_at_the_top(api, group):
    api.record_days(group, FOUR_DAYS)
    by_name = {
        row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    assert by_name["ana"]["top_scorer_matchdays"] == 4
    assert (by_name["bia"]["top_scorer_matchdays"], by_name["caio"]["top_scorer_matchdays"]) == (1, 1)
    assert by_name["davi"]["top_scorer_matchdays"] == 0
    assert all(row["top_assister_matchdays"] is None for row in by_name.values())


def test_day_leaders_for_assists_and_goal_contributions(api, group):
    api.patch(f"/api/groups/{group}", json={"default_tracking_level": "assists"})
    api.record_days(group, TWO_DAYS_WITH_ASSISTS)
    by_name = {
        row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]
    }
    assert {n: r["top_scorer_matchdays"] for n, r in by_name.items()} == {
        "ana": 1, "bia": 1, "caio": 0, "davi": 1
    }
    assert {n: r["top_assister_matchdays"] for n, r in by_name.items()} == {
        "ana": 0, "bia": 1, "caio": 1, "davi": 0
    }
    assert {n: r["top_contributor_matchdays"] for n, r in by_name.items()} == {
        "ana": 1, "bia": 2, "caio": 1, "davi": 1
    }
