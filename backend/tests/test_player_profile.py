from datetime import date, timedelta

import pytest

from app.players import age_on
from tests.conftest import PELADA_DAY


def _public_group(api) -> tuple[int, str]:
    group_id = api.group(visibility="public")
    return group_id, api.last_group["slug"]


def _patch(api, group_id: int, player_id: int, **body):
    return api.patch(f"/api/groups/{group_id}/players/{player_id}", json=body)


def test_positions_keep_the_order_of_preference(api, group):
    player = api.player(group)

    r = _patch(api, group, player, positions=["forward", "goalkeeper", "midfielder"])

    assert r.status_code == 200, r.text
    assert r.json()["positions"] == ["forward", "goalkeeper", "midfielder"]
    listed = {p["id"]: p for p in api.get(f"/api/groups/{group}/players").json()}
    assert listed[player]["positions"] == ["forward", "goalkeeper", "midfielder"]


def test_new_positions_replace_the_old_ones(api, group):
    player = api.player(group)
    _patch(api, group, player, positions=["forward", "midfielder"])

    r = _patch(api, group, player, positions=["midfielder"])

    assert r.json()["positions"] == ["midfielder"]


def test_an_empty_list_clears_the_positions(api, group):
    player = api.player(group)
    _patch(api, group, player, positions=["forward"])

    assert _patch(api, group, player, positions=[]).json()["positions"] == []


def test_renaming_leaves_the_positions_alone(api, group):
    player = api.player(group)
    _patch(api, group, player, positions=["forward"])

    assert _patch(api, group, player, name="novo nome").json()["positions"] == ["forward"]


def test_an_unknown_position_is_refused(api, group):
    player = api.player(group)

    r = _patch(api, group, player, positions=["forward", "libero"])

    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "unknown_position"


def test_a_repeated_position_is_refused(api, group):
    player = api.player(group)

    assert _patch(api, group, player, positions=["forward", "forward"]).status_code == 422


@pytest.mark.parametrize("birth,today,age", [
    (date(1990, 6, 15), date(2026, 6, 14), 35),
    (date(1990, 6, 15), date(2026, 6, 15), 36),
    (date(1990, 6, 15), date(2026, 6, 16), 36),
    (date(2000, 2, 29), date(2026, 2, 28), 25),
    (date(2000, 2, 29), date(2026, 3, 1), 26),
])
def test_age_turns_on_the_birthday(birth, today, age):
    assert age_on(birth, today) == age


def test_the_owner_sees_the_birth_date_and_the_age(api, group):
    player = api.player(group)
    birth = date.today().replace(year=date.today().year - 30)

    r = _patch(api, group, player, birth_date=birth.isoformat())

    assert r.status_code == 200, r.text
    assert r.json()["birth_date"] == birth.isoformat()
    assert r.json()["age"] == 30


def test_null_clears_the_birth_date(api, group):
    player = api.player(group)
    _patch(api, group, player, birth_date="1990-01-01")

    r = _patch(api, group, player, birth_date=None)

    assert r.json()["birth_date"] is None
    assert r.json()["age"] is None


def test_a_patch_without_birth_date_keeps_it(api, group):
    player = api.player(group)
    _patch(api, group, player, birth_date="1990-01-01")

    assert _patch(api, group, player, active=True).json()["birth_date"] == "1990-01-01"


@pytest.mark.parametrize("birth", [
    (date.today() + timedelta(days=1)).isoformat(),
    "1899-12-31",
])
def test_an_implausible_birth_date_is_refused(api, group, birth):
    player = api.player(group)

    assert _patch(api, group, player, birth_date=birth).status_code == 422


def test_the_public_profile_shows_the_age_and_never_the_birth_date(api):
    group, slug = _public_group(api)
    player = api.player(group)
    _patch(api, group, player, birth_date="1990-01-01", positions=["center_back"])

    r = api.client.get(f"/api/public/{slug}/players/{player}")

    assert r.status_code == 200, r.text
    assert r.json()["age"] == age_on(date(1990, 1, 1), date.today())
    assert r.json()["positions"] == ["center_back"]
    assert "1990-01-01" not in r.text
    assert "birth_date" not in r.text


def test_the_public_group_page_never_carries_the_birth_date(api):
    group, slug = _public_group(api)
    day = {
        "date": "2026-09-16",
        "teams": [
            {"name": "a", "players": ["ana", "bia"]},
            {"name": "b", "players": ["cris", "dani"]},
        ],
        "matches": [
            {
                "home": "a",
                "away": "b",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
        ],
    }
    api.record_day(group, day)
    player = next(p["id"] for p in api.get(f"/api/groups/{group}/players").json()
                  if p["name"] == "ana")
    _patch(api, group, player, birth_date="1990-01-01")

    r = api.client.get(f"/api/public/{slug}")

    assert r.status_code == 200, r.text
    assert "1990-01-01" not in r.text


def test_the_owner_profile_carries_the_age_and_positions(api, group):
    player = api.player(group)
    _patch(api, group, player, birth_date="1990-01-01", positions=["forward"])

    r = api.get(f"/api/groups/{group}/players/{player}/detail")

    assert r.json()["age"] == age_on(date(1990, 1, 1), date.today())
    assert r.json()["positions"] == ["forward"]


def test_deleting_a_player_without_history_deletes_the_positions(api, group):
    player = api.player(group)
    _patch(api, group, player, positions=["forward"])

    assert api.delete(f"/api/groups/{group}/players/{player}").status_code == 204
    assert all(p["id"] != player for p in api.get(f"/api/groups/{group}/players").json())


def test_deleting_the_group_deletes_the_player_positions(api, group):
    player = api.player(group)
    _patch(api, group, player, positions=["forward"])

    assert api.delete(f"/api/groups/{group}").status_code == 204


def test_the_ranking_lists_each_field_line_once_in_order_of_preference(api, group):
    api.record_day(group, PELADA_DAY)
    listed = {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}
    _patch(api, group, listed["tico"], positions=["forward", "midfielder", "left_winger"])

    ranking = api.get(f"/api/groups/{group}/stats").json()["ranking"]
    lines = {row["name"]: row["lines"] for row in ranking}
    assert lines["tico"] == ["attack", "midfield"]
    assert lines["bento"] == []
