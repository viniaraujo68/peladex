import pytest


def day(date: str, level: str, players: tuple[str, str], goals: list[dict]) -> dict:
    return {
        "date": date,
        "tracking_level": level,
        "teams": [
            {"name": "branco", "players": list(players)},
            {"name": "azul", "players": ["caio"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": len(goals),
                "away_score": 0,
                "goals": goals,
            },
        ],
    }


MIXED_DAYS = [
    day(
        "2026-09-03",
        "score",
        ("ana", "bia"),
        [{"player": "ana"}, {"player": "caio", "own_goal": True}],
    ),
    day(
        "2026-09-10",
        "scorers",
        ("ana", "bia"),
        [{"player": "ana"}, {"player": "ana"}],
    ),
    day(
        "2026-09-17",
        "scorers",
        ("ana", "duda"),
        [{"player": "ana", "assist": "duda"}, {"player": "duda", "assist": "ana"}],
    ),
    day(
        "2026-09-24",
        "assists",
        ("ana", "edu"),
        [{"player": "ana", "assist": "edu"}, {"player": "ana"}, {"player": "edu", "assist": "ana"}],
    ),
]


def ranking(api, group, query: str = "") -> dict:
    stats = api.get(f"/api/groups/{group}/stats{query}").json()
    return {row["name"]: row for row in stats["ranking"]}


def test_each_statistic_only_counts_the_days_that_track_it(api, group):
    api.record_days(group, MIXED_DAYS)
    stats = api.get(f"/api/groups/{group}/stats").json()
    rows = {row["name"]: row for row in stats["ranking"]}

    assert stats["coverage"] == {
        "scorer_matchdays": 3,
        "assist_matchdays": 1,
        "min_qualifying_scorer_matchdays": 1,
        "min_qualifying_assist_matchdays": 1,
    }
    assert stats["total_goals"] == 9
    assert stats["total_assists"] == 2

    ana = rows["ana"]
    assert (ana["matches"], ana["scorer_matches"], ana["assist_matches"]) == (4, 3, 1)
    assert (ana["goals"], ana["assists"], ana["contributions"]) == (5, 1, 6)
    assert ana["goals_per_match"] == pytest.approx(5 / 3)
    assert ana["assists_per_match"] == pytest.approx(1)
    assert ana["contributions_per_match"] == pytest.approx(5 / 3 + 1)
    assert ana["goal_share"] == pytest.approx(5 / 7)
    assert ana["assist_share"] == pytest.approx(1 / 3)
    assert ana["contribution_share"] == pytest.approx(5 / 7 + 1 / 3)
    assert ana["top_contributor_matchdays"] == 1

    edu = rows["edu"]
    assert (edu["goals"], edu["assists"], edu["contributions"]) == (1, 1, 2)
    assert edu["contributions_per_match"] == pytest.approx(2)
    assert edu["top_contributor_matchdays"] == 0

    duda = rows["duda"]
    assert (duda["goals"], duda["assists"], duda["contributions"]) == (1, None, 1)
    assert duda["assists_per_match"] is None
    assert duda["top_assister_matchdays"] is None
    assert (duda["scorer_qualified"], duda["assist_qualified"]) == (True, False)

    assert rows["caio"]["own_goals"] == 0

    only_score = ranking(api, group, "?date_to=2026-09-03")
    assert only_score["ana"]["goals"] is None
    assert only_score["ana"]["contributions"] is None
    assert only_score["caio"]["own_goals"] is None


def test_the_other_views_count_the_same_days(api, group):
    api.record_days(group, MIXED_DAYS)
    ids = {name: row["player_id"] for name, row in ranking(api, group).items()}

    timeline = api.get(f"/api/groups/{group}/timeline").json()
    assert [point["assists"] for point in timeline["points"]] == [None, None, None, 2]
    assert timeline["assists_per_matchday"] == pytest.approx(2)
    only_scorers = api.get(f"/api/groups/{group}/timeline?date_to=2026-09-17").json()
    assert only_scorers["assists_per_matchday"] is None

    evolution = api.get(f"/api/groups/{group}/evolution").json()
    points = next(s["points"] for s in evolution["series"] if s["name"] == "ana")
    assert [point["goals"] for point in points] == [None, 2, 3, 5]
    assert [point["assists"] for point in points] == [None, None, None, 1]
    assert (points[-1]["matches"], points[-1]["scorer_matches"]) == (4, 3)
    assert (points[-1]["matchdays"], points[-1]["assist_matchdays"]) == (4, 1)

    detail = api.get(f"/api/groups/{group}/players/{ids['ana']}/detail").json()
    assert [row["goals"] for row in detail["history"]] == [2, 1, 2, None]
    assert [row["assists"] for row in detail["history"]] == [1, None, None, None]
    assert (detail["summary"]["goals"], detail["summary"]["assists"]) == (5, 1)

    scorers_day = api.post(
        f"/api/groups/{group}/combo",
        json={"together": [ids["ana"], ids["duda"]]},
    ).json()
    by_name = {row["name"]: row for row in scorers_day["players"]}
    assert (by_name["ana"]["goals"], by_name["ana"]["assists"]) == (1, None)
    assert scorers_day["assist_links"] == []

    both_levels = api.post(
        f"/api/groups/{group}/combo",
        json={"together": [ids["ana"], ids["bia"]]},
    ).json()
    by_name = {row["name"]: row for row in both_levels["players"]}
    assert (by_name["ana"]["matches"], by_name["ana"]["goals"]) == (2, 2)


def test_a_goal_streak_skips_the_days_that_do_not_track_scorers(api, group):
    api.record_days(
        group,
        [
            day("2026-09-03", "scorers", ("ana", "bia"), [{"player": "ana"}]),
            day("2026-09-10", "score", ("ana", "bia"), []),
            day("2026-09-17", "scorers", ("ana", "bia"), [{"player": "ana"}]),
        ],
    )
    rows = ranking(api, group)
    assert (rows["ana"]["goal_streak"], rows["ana"]["goal_drought"]) == (2, 0)
    assert (rows["bia"]["goal_streak"], rows["bia"]["goal_drought"]) == (0, 2)


def test_lowering_a_day_keeps_what_was_recorded_out_of_the_numbers_only(api, group):
    ana, bia, caio = (api.player(group, name) for name in ("ana", "bia", "caio"))
    body = {
        "date": "2026-09-03",
        "teams": [
            {"name": "branco", "player_ids": [ana, bia]},
            {"name": "azul", "player_ids": [caio]},
        ],
        "matches": [
            {
                "home_team_index": 0,
                "away_team_index": 1,
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player_id": ana, "assist_player_id": bia}],
            },
        ],
    }
    created = api.matchday(group, **body, tracking_level="assists")
    url = f"/api/groups/{group}/matchdays/{created['id']}"
    assert ranking(api, group)["bia"]["assists"] == 1

    lowered = api.put(url, json={**body, "tracking_level": "score"}).json()
    assert lowered["matches"][0]["goals"][0]["assist_name"] == "bia"
    assert ranking(api, group)["ana"]["goals"] is None

    assert api.put(url, json=body).json()["tracking_level"] == "score"
    api.put(url, json={**body, "tracking_level": "assists"})
    assert ranking(api, group)["bia"]["assists"] == 1


def test_a_new_day_takes_the_group_default_and_older_days_keep_theirs(api, group):
    ana, bia = api.player(group, "ana"), api.player(group, "bia")
    teams = [{"name": "branco", "player_ids": [ana]}, {"name": "azul", "player_ids": [bia]}]
    matches = [{"home_team_index": 0, "away_team_index": 1}]
    first = api.matchday(group, "2026-09-03", teams, matches)
    api.patch(f"/api/groups/{group}", json={"default_tracking_level": "assists"})
    second = api.matchday(group, "2026-09-10", teams, matches)

    levels = {
        row["id"]: row["tracking_level"]
        for row in api.get(f"/api/groups/{group}/matchdays").json()["items"]
    }
    assert levels == {first["id"]: "scorers", second["id"]: "assists"}


def test_a_pair_without_a_shared_day_that_tracks_assists_has_no_assist_count(api, group):
    api.record_days(
        group,
        [
            day("2026-09-03", "scorers", ("ana", "bia"), [{"player": "ana", "assist": "bia"}]),
            day("2026-09-10", "assists", ("ana", "edu"), [{"player": "ana", "assist": "edu"}]),
        ],
    )
    board = api.get(f"/api/groups/{group}/pairs?min_matchdays=1").json()
    pairs = {(row["player_a"], row["player_b"]): row for row in board["together"]}
    assert pairs[("ana", "bia")]["assists_b_to_a"] is None
    assert pairs[("ana", "edu")]["assists_b_to_a"] == 1
    assert [(link["assist_name"], link["goals"]) for link in board["assists"]] == [("edu", 1)]
