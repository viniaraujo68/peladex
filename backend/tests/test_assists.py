def teams(*groups):
    return [{"name": name, "player_ids": ids} for name, ids in groups]


def test_api_stores_and_returns_the_assist(api, group):
    a, b, c = api.player(group, "ana"), api.player(group, "bia"), api.player(group, "caio")
    day = api.matchday(
        group,
        "2026-09-16",
        teams(("BRANCO", [a, b]), ("AZUL", [c])),
        [
            {
                "home_team_index": 0,
                "away_team_index": 1,
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player_id": a, "assist_player_id": b}],
            },
        ],
        tracking_level="assists",
    )
    goal = day["matches"][0]["goals"][0]
    assert goal["assist_name"] == "bia"
    assert day["total_assists"] == 1
    assert day["top_assisters"][0]["name"] == "bia"

    stats = api.get(f"/api/groups/{group}/stats").json()
    by_name = {r["name"]: r for r in stats["ranking"]}
    assert by_name["bia"]["assists"] == 1
    assert by_name["ana"]["goals"] == 1
    assert by_name["ana"]["contributions"] == 1
    assert by_name["bia"]["contributions"] == 1
    assert stats["total_assists"] == 1


def test_api_rejects_an_assist_from_the_other_team(api, group):
    a, c = api.player(group), api.player(group)
    r = api.post(f"/api/groups/{group}/matchdays", json={
        "date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [c])),
        "matches": [{"home_team_index": 0, "away_team_index": 1, "home_score": 1,
                     "away_score": 0, "goals": [{"player_id": a, "assist_player_id": c}]}],
    })
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "assist_other_team"


def test_api_rejects_a_self_assist(api, group):
    a, c = api.player(group), api.player(group)
    r = api.post(f"/api/groups/{group}/matchdays", json={
        "date": "2026-09-16", "teams": teams(("BRANCO", [a]), ("AZUL", [c])),
        "matches": [{"home_team_index": 0, "away_team_index": 1, "home_score": 1,
                     "away_score": 0, "goals": [{"player_id": a, "assist_player_id": a}]}],
    })
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "self_assist"


def test_api_rejects_an_assist_on_an_own_goal(api, group):
    a, c = api.player(group), api.player(group)
    b = api.player(group)
    r = api.post(f"/api/groups/{group}/matchdays", json={
        "date": "2026-09-16", "teams": teams(("BRANCO", [a, b]), ("AZUL", [c])),
        "matches": [{"home_team_index": 0, "away_team_index": 1, "home_score": 0,
                     "away_score": 1, "goals": [
                         {"player_id": a, "own_goal": True, "assist_player_id": b}]}],
    })
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "own_goal_assist"


def test_a_recorded_day_carries_assists_through(api, group):
    assisted = {
        "date": "2026-09-16",
        "venue": "Campo do Ze",
        "teams": [
            {"name": "branco", "players": ["tico", "bento"]},
            {"name": "azul", "players": ["tuca", "paulo"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 2,
                "away_score": 0,
                "goals": [
                    {"player": "tico", "assist": "bento"},
                    {"player": "bento", "assist": "tico"},
                ],
            },
        ],
    }
    api.record_day(group, assisted)
    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    assert day["venue_name"] == "Campo do Ze"
    assert [g["assist_name"] for g in day["matches"][0]["goals"]] == ["bento", "tico"]
    assert day["total_assists"] == 2


def test_the_group_can_carry_a_default_venue(api, group):
    venue = api.venue(group, "Campo do Ze")
    updated = api.patch(f"/api/groups/{group}", json={"default_venue_id": venue})
    assert updated.status_code == 200
    body = updated.json()
    assert body["default_venue_id"] == venue
    assert body["default_venue_name"] == "Campo do Ze"

    cleared = api.patch(f"/api/groups/{group}", json={"default_venue_id": None})
    assert cleared.status_code == 200
    assert cleared.json()["default_venue_id"] is None


def one_match_day(venue: str | None = None) -> dict:
    return {
        "date": "2026-09-16",
        **({"venue": venue} if venue else {}),
        "teams": [
            {"name": "branco", "players": ["a", "b"]},
            {"name": "azul", "players": ["c", "d"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "a"}],
            },
        ],
    }


def test_a_day_recorded_without_a_venue_falls_back_to_the_default(api, group):
    venue = api.venue(group, "Campo do Ze")
    api.patch(f"/api/groups/{group}", json={"default_venue_id": venue})

    api.record_day(group, one_match_day())
    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    assert day["venue_name"] == "Campo do Ze"


def test_a_venue_named_in_the_day_beats_the_default(api, group):
    venue = api.venue(group, "Campo do Ze")
    api.patch(f"/api/groups/{group}", json={"default_venue_id": venue})

    api.record_day(group, one_match_day("Society da Vila"))
    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    assert day["venue_name"] == "Society da Vila"


def test_deleting_the_default_venue_clears_it(api, group):
    venue = api.venue(group, "Campo do Ze")
    api.patch(f"/api/groups/{group}", json={"default_venue_id": venue})
    assert api.delete(f"/api/groups/{group}/venues/{venue}").status_code == 204
    assert api.get(f"/api/groups/{group}").json()["default_venue_id"] is None


def test_a_default_venue_from_another_group_is_rejected(api, other_api, group):
    stranger = other_api.venue(other_api.group())
    r = api.patch(f"/api/groups/{group}", json={"default_venue_id": stranger})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "venue_in_other_group"


def test_deleting_a_group_that_has_a_default_venue(api):
    group = api.group()
    venue = api.venue(group, "Campo do Ze")
    api.patch(f"/api/groups/{group}", json={"default_venue_id": venue})
    a, b = api.player(group), api.player(group)
    api.matchday(
        group,
        "2026-09-16",
        [{"name": "BRANCO", "player_ids": [a]}, {"name": "AZUL", "player_ids": [b]}],
        [{"home_team_index": 0, "away_team_index": 1}],
        venue_id=venue,
    )
    assert api.delete(f"/api/groups/{group}").status_code == 204
    assert api.get(f"/api/groups/{group}").status_code in (403, 404)
