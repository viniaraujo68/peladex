import pytest


@pytest.mark.parametrize(
    "url",
    [
        "/api/groups",
        "/api/groups/{group}/players",
        "/api/groups/{group}/venues",
    ],
)
def test_a_name_that_is_only_blanks_or_invisible_characters_is_refused(api, group, url):
    r = api.post(url.format(group=group), json={"name": " \u200b\u00a0 "})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "blank_name"


def test_an_invisible_character_does_not_make_a_new_player(api, group):
    api.player(group, "fulano")
    r = api.post(f"/api/groups/{group}/players", json={"name": "Fulano\u200b"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "player_exists"


def test_venue_and_group_names_are_unique_ignoring_case(api, group):
    api.venue(group, "Campo QA")
    venue = api.post(f"/api/groups/{group}/venues", json={"name": "campo  qa"})
    created = api.post("/api/groups", json={"name": api.last_group["name"].upper()})
    other = api.group()
    recased = api.patch(f"/api/groups/{other}", json={"name": api.last_group["name"].lower()})
    assert venue.json()["detail"]["code"] == "venue_exists"
    assert created.json()["detail"]["code"] == "name_taken"
    assert recased.status_code == 200


@pytest.mark.parametrize(
    "points",
    [
        {"win_points": 1, "draw_points": 2, "loss_points": 3},
        {"win_points": 0, "draw_points": 0, "loss_points": 0},
        {"loss_points": 3},
    ],
)
def test_points_that_reward_losing_are_refused(api, group, points):
    r = api.patch(f"/api/groups/{group}", json=points)
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "invalid_points"


def test_the_group_list_names_the_default_venue(api, group):
    venue = api.venue(group, "Piraquê")
    api.patch(f"/api/groups/{group}", json={"default_venue_id": venue})
    listed = next(g for g in api.get("/api/groups").json() if g["id"] == group)
    assert listed["default_venue_name"] == "Piraquê"
