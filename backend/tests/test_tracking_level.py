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


def ranking(api, group, query: str = "") -> dict:
    stats = api.get(f"/api/groups/{group}/stats{query}").json()
    return {row["name"]: row for row in stats["ranking"]}


def test_each_statistic_only_counts_the_days_that_track_it(api, group):
    api.record_days(group, [
        day("2026-09-03", "score", ("ana", "bia"), [{"player": "ana"}]),
        day("2026-09-10", "scorers", ("ana", "bia"), [{"player": "ana"}, {"player": "ana"}]),
        day("2026-09-17", "scorers", ("ana", "duda"), [{"player": "ana", "assist": "duda"}]),
        day("2026-09-24", "assists", ("ana", "edu"), [{"player": "ana", "assist": "edu"}]),
    ])
    stats = api.get(f"/api/groups/{group}/stats").json()
    rows = {row["name"]: row for row in stats["ranking"]}

    assert stats["coverage"] == {"scorer_matchdays": 3, "assist_matchdays": 1}
    assert stats["total_goals"] == 5
    assert stats["total_assists"] == 1

    ana = rows["ana"]
    assert (ana["matches"], ana["scorer_matches"], ana["assist_matches"]) == (4, 3, 1)
    assert (ana["goals"], ana["assists"], ana["contributions"]) == (4, 0, 4)
    assert ana["goals_per_match"] == pytest.approx(4 / 3)
    assert ana["goal_share"] == pytest.approx(1)

    edu = rows["edu"]
    assert (edu["goals"], edu["assists"], edu["contributions"]) == (0, 1, 1)
    assert edu["assists_per_match"] == pytest.approx(1)
    assert edu["contributions_per_match"] == pytest.approx(1)
    assert edu["top_contributor_matchdays"] == 1

    duda = rows["duda"]
    assert (duda["goals"], duda["assists"], duda["contributions"]) == (0, None, 0)
    assert duda["assists_per_match"] is None
    assert duda["top_assister_matchdays"] is None

    only_score = ranking(api, group, "?date_to=2026-09-03")
    assert only_score["ana"]["goals"] is None
    assert only_score["ana"]["contributions"] is None


def test_a_goal_streak_skips_the_days_that_do_not_track_scorers(api, group):
    api.record_days(group, [
        day("2026-09-03", "scorers", ("ana", "bia"), [{"player": "ana"}]),
        day("2026-09-10", "score", ("ana", "bia"), []),
        day("2026-09-17", "scorers", ("ana", "bia"), [{"player": "ana"}]),
    ])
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
        "matches": [{
            "home_team_index": 0,
            "away_team_index": 1,
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player_id": ana, "assist_player_id": bia}],
        }],
    }
    created = api.matchday(group, **body, tracking_level="assists")
    url = f"/api/groups/{group}/matchdays/{created['id']}"
    assert ranking(api, group)["bia"]["assists"] == 1

    lowered = api.put(url, json={**body, "tracking_level": "scorers"}).json()
    assert lowered["matches"][0]["goals"][0]["assist_name"] == "bia"
    assert ranking(api, group)["bia"]["assists"] is None

    assert api.put(url, json=body).json()["tracking_level"] == "scorers"
    api.put(url, json={**body, "tracking_level": "assists"})
    assert ranking(api, group)["bia"]["assists"] == 1


def test_a_new_day_takes_the_group_default_and_older_days_keep_theirs(api, group):
    first = api.record_day(group, {**day("2026-09-03", "scorers", ("ana", "bia"), [])})
    api.patch(f"/api/groups/{group}", json={"default_tracking_level": "assists"})
    unset = day("2026-09-10", "assists", ("ana", "bia"), [])
    del unset["tracking_level"]
    second = api.record_day(group, unset)

    levels = {
        row["id"]: row["tracking_level"]
        for row in api.get(f"/api/groups/{group}/matchdays").json()
    }
    assert levels == {first: "scorers", second: "assists"}


def test_a_pair_without_a_shared_day_that_tracks_assists_has_no_assist_count(api, group):
    api.record_days(group, [
        day("2026-09-03", "scorers", ("ana", "bia"), [{"player": "ana", "assist": "bia"}]),
        day("2026-09-10", "assists", ("ana", "edu"), [{"player": "ana", "assist": "edu"}]),
    ])
    board = api.get(f"/api/groups/{group}/pairs?min_matchdays=1").json()
    pairs = {(row["player_a"], row["player_b"]): row for row in board["together"]}
    assert pairs[("ana", "bia")]["assists_b_to_a"] is None
    assert pairs[("ana", "edu")]["assists_b_to_a"] == 1
    assert [(link["assist_name"], link["goals"]) for link in board["assists"]] == [("edu", 1)]
