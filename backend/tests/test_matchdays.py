import pytest


def teams(*groups):
    return [{"name": name, "player_ids": ids} for name, ids in groups]


def test_create_read_and_delete_a_matchday(api, group):
    a, b = api.player(group, "ana"), api.player(group, "bia")
    day = api.matchday(
        group, "2026-09-16",
        teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 2, "away_score": 1,
          "goals": [{"player_id": a}, {"player_id": a}, {"player_id": b}]}],
    )
    assert day["total_goals"] == 3
    assert day["goal_mismatch"] is False
    assert [s["name"] for s in day["standings"]] == ["branco", "azul"]
    assert day["champion_team_id"] == day["standings"][0]["team_id"]
    assert [s["goals"] for s in day["top_scorers"]] == [2, 1]

    assert api.get(f"/api/groups/{group}/matchdays/{day['id']}").status_code == 200
    assert api.delete(f"/api/groups/{group}/matchdays/{day['id']}").status_code == 204
    assert api.get(f"/api/groups/{group}/matchdays/{day['id']}").status_code == 404
    assert api.get(f"/api/groups/{group}/matchdays").json()["total"] == 0


def test_updating_a_matchday_replaces_its_teams_and_matches(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
                       [{"home_team_index": 0, "away_team_index": 1,
                         "home_score": 1, "away_score": 0, "goals": [{"player_id": a}]}])
    updated = api.put(
        f"/api/groups/{group}/matchdays/{day['id']}",
        json={"date": "2026-09-17", "teams": teams(("VERDE", [a]), ("PRETO", [b])),
              "matches": [{"home_team_index": 0, "away_team_index": 1,
                           "home_score": 0, "away_score": 3,
                           "goals": [{"player_id": b}] * 3}]},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["date"] == "2026-09-17"
    assert {s["name"] for s in body["standings"]} == {"verde", "preto"}
    assert body["standings"][0]["name"] == "preto"
    assert api.get(f"/api/groups/{group}/matchdays").json()["total"] == 1


def test_own_goal_is_credited_to_the_other_team(api, group):
    a, b = api.player(group, "ana"), api.player(group, "bia")
    day = api.matchday(
        group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 1, "away_score": 0,
          "goals": [{"player_id": b, "own_goal": True}]}],
    )
    branco = next(s for s in day["standings"] if s["name"] == "branco")
    assert day["goal_mismatch"] is False
    assert day["matches"][0]["goals"][0]["team_id"] == branco["team_id"]
    assert day["top_scorers"] == []


def test_own_goals_reach_the_ranking_per_match_and_per_matchday(api, group):
    a, b = api.player(group, "ana"), api.player(group, "bia")
    api.matchday(
        group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 2, "away_score": 0,
          "goals": [{"player_id": b, "own_goal": True}, {"player_id": b, "own_goal": True}]},
         {"home_team_index": 0, "away_team_index": 1, "home_score": 0, "away_score": 0,
          "goals": []}],
    )
    by_name = {r["name"]: r for r in api.get(f"/api/groups/{group}/stats").json()["ranking"]}
    bia = by_name["bia"]
    assert bia["own_goals"] == 2
    assert bia["own_goals_per_match"] == 2 / 2
    assert bia["own_goals_per_matchday"] == 2 / 1
    assert bia["goals"] == 0
    assert by_name["ana"]["own_goals"] == 0


def test_scores_stay_authoritative_when_scorers_are_missing(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(
        group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 3, "away_score": 0,
          "goals": [{"player_id": a}]}],
    )
    assert day["total_goals"] == 3
    assert day["goal_mismatch"] is True
    assert day["standings"][0]["goals_for"] == 3


def test_a_scored_match_without_any_scorer_is_incomplete(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(
        group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 1, "away_score": 0}],
    )
    assert day["goal_mismatch"] is True


def test_a_goalless_draw_without_scorers_is_complete(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(
        group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 0, "away_score": 0}],
    )
    assert day["goal_mismatch"] is False


def test_only_a_day_that_tracks_scorers_can_be_incomplete(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(
        group,
        "2026-09-16",
        teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 2, "away_score": 1}],
        tracking_level="score",
    )
    assert day["goal_mismatch"] is False

    url = f"/api/groups/{group}/matchdays/{day['id']}"
    body = {
        "date": "2026-09-16",
        "teams": teams(("BRANCO", [a]), ("AZUL", [b])),
        "matches": [
            {"home_team_index": 0, "away_team_index": 1, "home_score": 2, "away_score": 1},
        ],
        "tracking_level": "scorers",
    }
    assert api.put(url, json=body).json()["goal_mismatch"] is True


def test_a_team_cannot_play_itself(api, group):
    a = api.player(group)
    r = api.post(f"/api/groups/{group}/matchdays", json={
        "date": "2026-09-16", "teams": teams(("BRANCO", [a])),
        "matches": [{"home_team_index": 0, "away_team_index": 0}],
    })
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "same_team_twice"


def test_a_player_cannot_be_on_two_teams_the_same_day(api, group):
    a = api.player(group)
    r = api.post(
        f"/api/groups/{group}/matchdays",
        json={
            "date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [a])),
            "matches": one_match(0, 0, []),
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "player_in_two_teams"


def test_a_scorer_must_be_playing_that_day(api, group):
    a, b = api.player(group), api.player(group)
    outsider = api.player(group)
    r = api.post(f"/api/groups/{group}/matchdays", json={
        "date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [b])),
        "matches": [{"home_team_index": 0, "away_team_index": 1, "home_score": 1,
                     "away_score": 0, "goals": [{"player_id": outsider}]}],
    })
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "scorer_not_playing"


def test_an_own_goal_by_someone_off_the_match_is_refused_on_create_and_update(api, group):
    a, b, c = api.player(group), api.player(group), api.player(group)
    lineup = teams(("BRANCO", [a]), ("AZUL", [b]), ("VERDE", [c]))
    body = {"date": "2026-09-16", "teams": lineup,
            "matches": one_match(1, 0, [{"player_id": c, "own_goal": True}])}
    created = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert created.status_code == 400
    assert created.json()["detail"]["code"] == "own_goal_off_match"

    day = api.matchday(group, "2026-09-16", lineup, one_match(1, 0, [{"player_id": a}]))
    updated = api.put(f"/api/groups/{group}/matchdays/{day['id']}", json=body)
    assert updated.status_code == 400
    assert updated.json()["detail"]["code"] == "own_goal_off_match"


def test_a_goal_by_someone_off_the_match_is_refused(api, group):
    a, b, c = api.player(group), api.player(group), api.player(group)
    r = api.post(f"/api/groups/{group}/matchdays", json={
        "date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [b]), ("VERDE", [c])),
        "matches": one_match(1, 0, [{"player_id": c}]),
    })
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "scorer_team_not_in_match"


def test_a_player_from_another_group_is_rejected(api, other_api, group):
    stranger = other_api.player(other_api.group())
    r = api.post(
        f"/api/groups/{group}/matchdays",
        json={
            "date": "2026-09-16", "teams": teams(("BRANCO", [stranger]), ("AZUL", [])),
            "matches": one_match(0, 0, []),
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "player_in_other_group"


def test_a_tie_at_the_top_leaves_the_day_without_a_champion(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
                       [{"home_team_index": 0, "away_team_index": 1,
                         "home_score": 0, "away_score": 0}])
    assert day["champion_team_id"] is None


def test_the_table_ranks_by_points_unless_the_group_picks_win_rate(api, group):
    a, b, c = api.player(group), api.player(group), api.player(group)
    assert api.get(f"/api/groups/{group}").json()["standings_order"] == "points"
    day = api.matchday(
        group, "2026-09-16",
        teams(("BRANCO", [a]), ("AZUL", [b]), ("VERDE", [c])),
        [{"home_team_index": 0, "away_team_index": 2, "home_score": 1, "away_score": 0},
         {"home_team_index": 0, "away_team_index": 2, "home_score": 1, "away_score": 0},
         {"home_team_index": 1, "away_team_index": 0, "home_score": 1, "away_score": 0}],
    )
    assert [s["name"] for s in day["standings"]] == ["branco", "azul", "verde"]
    assert day["champion_team_id"] == day["standings"][0]["team_id"]

    updated = api.patch(f"/api/groups/{group}", json={"standings_order": "win_rate"})
    assert updated.json()["standings_order"] == "win_rate"
    day = api.get(f"/api/groups/{group}/matchdays/{day['id']}").json()
    assert [s["name"] for s in day["standings"]] == ["azul", "branco", "verde"]
    assert day["champion_team_id"] == day["standings"][0]["team_id"]

    assert api.patch(f"/api/groups/{group}", json={"standings_order": "goals"}).status_code == 422


def test_head_to_head_breaks_a_tie_on_points_goal_diff_and_goals(api, group):
    a, b, c = api.player(group), api.player(group), api.player(group)
    day = api.matchday(
        group, "2026-09-16",
        teams(("AZUL", [a]), ("BRANCO", [b]), ("VERDE", [c])),
        [{"home_team_index": 1, "away_team_index": 0, "home_score": 2, "away_score": 1},
         {"home_team_index": 2, "away_team_index": 1, "home_score": 1, "away_score": 0},
         {"home_team_index": 0, "away_team_index": 2, "home_score": 1, "away_score": 0}],
    )
    rows = [(s["name"], s["points"], s["goal_diff"], s["goals_for"]) for s in day["standings"]]
    assert rows == [("branco", 3, 0, 2), ("azul", 3, 0, 2), ("verde", 3, 0, 1)]
    assert day["champion_team_id"] == day["standings"][0]["team_id"]


def test_deleting_a_player_with_history_only_deactivates_them(api, group):
    a, b = api.player(group), api.player(group)
    api.matchday(group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])), one_match(0, 0, []))
    assert api.delete(f"/api/groups/{group}/players/{a}").status_code == 204
    players = {p["id"]: p for p in api.get(f"/api/groups/{group}/players").json()}
    assert players[a]["active"] is False


def test_a_deleted_matchday_no_longer_holds_its_venue_or_players(api, group):
    a, b = api.player(group), api.player(group)
    venue = api.venue(group)
    day = api.matchday(
        group, "2026-09-16", teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 1, "away_score": 0,
          "goals": [{"player_id": a}]}],
        venue_id=venue,
    )
    assert api.delete(f"/api/groups/{group}/matchdays/{day['id']}").status_code == 204

    assert api.delete(f"/api/groups/{group}/venues/{venue}").status_code == 204
    assert api.delete(f"/api/groups/{group}/players/{a}").status_code == 204
    assert a not in {p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def test_player_names_are_stored_lowercase(api, group):
    r = api.post(f"/api/groups/{group}/players", json={"name": "  Tico   Da  Silva "})
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "tico da silva"

    player_id = r.json()["id"]
    r = api.patch(f"/api/groups/{group}/players/{player_id}", json={"name": "TICO"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "tico"



def test_renaming_a_player_to_a_taken_name_is_a_conflict(api, group):
    first = api.post(f"/api/groups/{group}/players", json={"name": "tico"}).json()
    second = api.post(f"/api/groups/{group}/players", json={"name": "duda"}).json()
    r = api.patch(f"/api/groups/{group}/players/{second['id']}", json={"name": "Tico"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "player_exists"
    r = api.patch(f"/api/groups/{group}/players/{first['id']}", json={"name": "tico"})
    assert r.status_code == 200, r.text


def one_match(home_score, away_score, goals):
    return [{"home_team_index": 0, "away_team_index": 1,
             "home_score": home_score, "away_score": away_score, "goals": goals}]


def test_more_goals_than_the_score_is_refused_on_create_and_update(api, group):
    a, b = api.player(group), api.player(group)
    body = {"date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [b])),
            "matches": one_match(1, 0, [{"player_id": a}, {"player_id": a}])}
    created = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert created.status_code == 400
    assert created.json()["detail"]["code"] == "too_many_goals"

    day = api.matchday(group, "2026-09-16", body["teams"], one_match(1, 0, [{"player_id": a}]))
    updated = api.put(f"/api/groups/{group}/matchdays/{day['id']}", json=body)
    assert updated.status_code == 400
    assert updated.json()["detail"]["code"] == "too_many_goals"


def test_a_team_color_must_be_a_hex_value(api, group):
    body = {"date": "2026-09-16", "matches": [],
            "teams": [{"name": "BRANCO", "color": "red;background:url(https://example.invalid/x)"},
                      {"name": "AZUL"}]}
    assert api.post(f"/api/groups/{group}/matchdays", json=body).status_code == 422


def test_a_hex_team_color_is_kept(api, group):
    day = api.matchday(
        group,
        "2026-09-16",
        [{"name": "BRANCO", "color": "#1A2b3C"}, {"name": "AZUL", "color": ""}],
        one_match(0, 0, []),
    )
    assert {s["color"] for s in day["standings"]} == {"#1A2b3C", ""}


def test_an_mvp_who_did_not_play_is_refused(api, group):
    a, b, bench = api.player(group), api.player(group), api.player(group)
    r = api.post(
        f"/api/groups/{group}/matchdays",
        json={
            "date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [b])),
            "matches": one_match(0, 0, []), "mvp_player_id": bench,
        },
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "mvp_not_playing"


def test_a_second_matchday_on_the_same_date_is_refused_on_create_and_update(api, group):
    a, b = api.player(group), api.player(group)
    lineup = teams(("BRANCO", [a]), ("AZUL", [b]))
    first = api.matchday(group, "2026-09-16", lineup, one_match(0, 0, []))
    second = api.matchday(group, "2026-09-17", lineup, one_match(0, 0, []))
    body = {"date": "2026-09-16", "teams": lineup, "matches": one_match(1, 0, [])}

    created = api.post(f"/api/groups/{group}/matchdays", json=body)
    moved = api.put(f"/api/groups/{group}/matchdays/{second['id']}", json=body)
    kept = api.put(f"/api/groups/{group}/matchdays/{first['id']}", json=body)

    assert created.status_code == 409
    assert created.json()["detail"]["code"] == "matchday_exists"
    assert moved.status_code == 409
    assert kept.status_code == 200


@pytest.mark.parametrize(
    "body,code",
    [
        ({"date": "2026-09-16"}, "matchday_empty"),
        ({"date": "1999-12-31", "matches": one_match(0, 0, [])}, "date_out_of_range"),
        ({"date": "2026-09-16", "matches": one_match(0, 0, []) * 61}, "too_many_matches"),
    ],
)
def test_an_empty_old_or_oversized_matchday_is_refused(api, group, body, code):
    a, b = api.player(group), api.player(group)
    r = api.post(
        f"/api/groups/{group}/matchdays",
        json={
            "teams": teams(("BRANCO", [a]), ("AZUL", [b])),
            **body,
        },
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == code


def test_nul_characters_leave_the_notes_of_the_form(api, group):
    a, b = api.player(group), api.player(group)
    day = api.matchday(
        group,
        "2026-09-16",
        teams(("BRANCO", [a]), ("AZUL", [b])),
        [{"home_team_index": 0, "away_team_index": 1, "home_score": 0, "away_score": 0}],
        notes="frio\x00 e chuva",
    )
    assert day["notes"] == "frio e chuva"
