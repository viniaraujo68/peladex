from datetime import date

import pytest

from app.mcp_server.reads import _months_ago
from tests.conftest import PELADA_TEXT

SINGLE_GAME_TEXT = "2026-09-23\nBRANCO: tico, bento\nAZUL: tuca, paulo\nBRANCO 3x2 AZUL\n"


@pytest.fixture
def pelada(api) -> dict:
    api.group()
    assert api.import_text(api.last_group["id"], PELADA_TEXT).status_code == 200
    return api.last_group


def publish(api, group: dict) -> None:
    assert api.patch(f"/api/groups/{group['id']}", json={"visibility": "public"}).status_code == 200


def test_a_private_group_opens_only_with_its_share_link(api, pelada, mcp_public):
    assert "private" in mcp_public.error("group_summary", group=pelada["slug"])
    assert "private" in mcp_public.error("group_summary", group=f"{pelada['slug']}?t=wrong")

    token = api.post(f"/api/groups/{pelada['id']}/rotate-share-token").json()["share_token"]
    link = f"https://peladex.example/g/{pelada['slug']}?t={token}"
    assert mcp_public.ok("group_summary", group=link)["name"] == pelada["name"]

    publish(api, pelada)
    assert len(mcp_public.ok("group_summary", group=pelada["slug"])["players"]) == 21


def test_a_player_is_found_by_part_of_the_name_and_ambiguity_lists_the_options(
        api, pelada, mcp_public):
    publish(api, pelada)
    assert mcp_public.ok("player", group=pelada["slug"], name="TON")["name"] == "tonho"
    assert mcp_public.ok("player", group=pelada["slug"], name="paulo")["name"] == "paulo"
    message = mcp_public.error("player", group=pelada["slug"], name="pau")
    assert "paulo, paulo souza" in message


def test_the_day_type_defaults_to_rotation_and_to_all_without_rotation_days(
        api, pelada, mcp_public):
    publish(api, pelada)
    assert api.import_text(pelada["id"], SINGLE_GAME_TEXT).status_code == 200
    mixed = mcp_public.ok("ranking", group=pelada["slug"])
    assert (mixed["day_type"], mixed["matchdays"]) == ("rotation", 1)

    only_single = mcp_public.ok("ranking", group=pelada["slug"], date_from="2026-09-20")
    assert (only_single["day_type"], only_single["matchdays"]) == ("all", 1)


def test_scorers_stay_out_when_the_group_does_not_track_them(api, pelada, mcp_public):
    publish(api, pelada)
    api.patch(f"/api/groups/{pelada['id']}", json={"track_scorers": False})
    row = mcp_public.ok("ranking", group=pelada["slug"], limit=1)["players"][0]
    day = mcp_public.ok("recent_days", group=pelada["slug"])["days"][0]
    assert "goals" not in row
    assert all("goals" not in match for match in day["matches"])


def test_a_combo_resolves_names_on_both_sides(api, pelada, mcp_public):
    publish(api, pelada)
    combo = mcp_public.ok("combo", group=pelada["slug"], together=["tico", "bento"],
                          against=["lelo"])
    assert (combo["days"], combo["matches"], combo["wins"], combo["draws"]) == (1, 3, 1, 2)
    assert {p["name"]: p["side"] for p in combo["players"]} == {
        "tico": "together", "bento": "together", "lelo": "against"}


@pytest.mark.ratelimit
def test_the_public_server_limits_each_group_on_its_own(api, other_api, mcp_public,
                                                        rate_limits):
    api.group(visibility="public")
    other_api.group(visibility="public")
    busy, quiet = api.last_group["slug"], other_api.last_group["slug"]
    outcomes = [mcp_public.call("group_summary", group=busy)[0] for _ in range(65)]
    assert outcomes[:60] == [False] * 60
    assert outcomes[60:] == [True] * 5
    assert mcp_public.call("group_summary", group=quiet)[0] is False


def test_months_back_clamps_to_the_end_of_a_shorter_month():
    assert _months_ago(date(2026, 3, 31), 1) == date(2026, 2, 28)
    assert _months_ago(date(2026, 1, 15), 2) == date(2025, 11, 15)
