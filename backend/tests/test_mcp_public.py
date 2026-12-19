from datetime import date

import pytest

from app.mcp_server.reads import _months_ago
from tests.conftest import PELADA_DAY

SINGLE_GAME_DAY = {
    "date": "2026-09-23",
    "teams": [
        {"name": "branco", "players": ["tico", "bento"]},
        {"name": "azul", "players": ["tuca", "paulo"]},
    ],
    "matches": [{"home": "branco", "away": "azul", "home_score": 3, "away_score": 2}],
}


@pytest.fixture
def public_group(api) -> dict:
    api.group()
    api.record_day(api.last_group["id"], PELADA_DAY)
    return api.last_group


def publish(api, group: dict) -> None:
    assert api.patch(f"/api/groups/{group['id']}", json={"visibility": "public"}).status_code == 200


def test_a_private_group_opens_only_with_its_share_link(api, public_group, mcp_public):
    assert "private" in mcp_public.error("group_summary", group=public_group["slug"])
    assert "private" in mcp_public.error("group_summary", group=f"{public_group['slug']}?t=wrong")

    token = api.post(f"/api/groups/{public_group['id']}/rotate-share-token").json()["share_token"]
    link = f"https://peladex.example/g/{public_group['slug']}?t={token}"
    assert mcp_public.ok("group_summary", group=link)["name"] == public_group["name"]
    bare = f"{public_group['slug'].upper()}?t={token}"
    assert mcp_public.ok("group_summary", group=bare)["name"] == public_group["name"]

    publish(api, public_group)
    assert len(mcp_public.ok("group_summary", group=public_group["slug"])["players"]) == 21


def test_a_player_is_found_by_part_of_the_name_and_ambiguity_lists_the_options(
        api, public_group, mcp_public):
    publish(api, public_group)
    assert mcp_public.ok("player", group=public_group["slug"], name="TON")["name"] == "tonho"
    assert mcp_public.ok("player", group=public_group["slug"], name="paulo")["name"] == "paulo"
    message = mcp_public.error("player", group=public_group["slug"], name="pau")
    assert "paulo, paulo souza" in message


def test_the_matchday_type_defaults_to_winner_stays_on_and_to_all_without_such_matchdays(
        api, public_group, mcp_public):
    publish(api, public_group)
    api.record_day(public_group["id"], SINGLE_GAME_DAY)
    mixed = mcp_public.ok("ranking", group=public_group["slug"])
    assert (mixed["matchday_type"], mixed["matchdays"]) == ("winner_stays_on", 1)

    only_single = mcp_public.ok("ranking", group=public_group["slug"], date_from="2026-09-20")
    assert (only_single["matchday_type"], only_single["matchdays"]) == ("all", 1)


def test_the_ranking_carries_the_goals_of_each_players_teams(api, public_group, mcp_public):
    publish(api, public_group)
    stats = api.get(f"/api/groups/{public_group['id']}/stats").json()["ranking"][0]
    row = mcp_public.ok("ranking", group=public_group["slug"], limit=1)["players"][0]
    assert row["name"] == stats["name"]
    assert row["team_goals_per_match"] == round(stats["team_goals_per_match"], 3)
    assert row["goals_conceded_per_match"] == round(stats["goals_conceded_per_match"], 3)
    assert row["goal_difference_per_match"] == round(stats["goal_difference_per_match"], 3)


def test_goal_numbers_stay_out_when_no_matchday_tracks_scorers(api, mcp_public):
    group = api.group(visibility="public")
    api.record_day(group, {**PELADA_DAY, "tracking_level": "score"})
    slug = api.last_group["slug"]
    row = mcp_public.ok("ranking", group=slug, limit=1)["players"][0]
    day = mcp_public.ok("recent_matchdays", group=slug)["matchdays"][0]
    summary = mcp_public.ok("group_summary", group=slug)
    assert "goals" not in row
    assert "scorers_incomplete" not in day
    assert ["goals" in match for match in day["matches"]] == [
        bool(match.get("goals")) for match in PELADA_DAY["matches"]
    ]
    assert summary["matchdays_by_tracking_level"] == {"score": 1, "scorers": 0, "assists": 0}


def test_a_combo_resolves_names_on_both_sides(api, public_group, mcp_public):
    publish(api, public_group)
    combo = mcp_public.ok("combo", group=public_group["slug"], together=["tico", "bento"],
                          against=["lelo"])
    assert (combo["matchdays"], combo["matches"], combo["wins"], combo["draws"]) == (1, 3, 1, 2)
    assert {p["name"]: p["side"] for p in combo["players"]} == {
        "tico": "together", "bento": "together", "lelo": "against"}
    repeated = mcp_public.error("combo", group=public_group["slug"], together=["tico"],
                                against=["TICO"])
    assert "tico is repeated" in repeated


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


def test_a_period_without_matchdays_is_an_error_that_names_the_group_dates(
    api,
    public_group,
    mcp_public,
):
    publish(api, public_group)
    slug = public_group["slug"]
    inverted = mcp_public.error("ranking", group=slug, date_from="2026-12-01", date_to="2026-11-01")
    later = mcp_public.error("recent_matchdays", group=slug, date_from="2030-01-01")
    assert "Swap them" in inverted
    assert "from 2026-09-16 to 2026-09-16" in later


def test_win_rates_are_null_without_matches_and_partners_count_only_comparable_rows(
    api,
    public_group,
    mcp_public,
):
    publish(api, public_group)
    slug = public_group["slug"]
    single = mcp_public.ok("player", group=slug, name="tico", matchday_type="single")
    combo = mcp_public.ok("combo", group=slug, together=["tico"], matchday_type="single")
    partners = mcp_public.ok("player", group=slug, name="tico", min_matchdays=1)["partners"]
    assert (single["matches"], single["win_rate"]) == (0, None)
    assert combo["win_rate"] is None
    assert combo["players"][0]["win_rate"] is None
    assert partners == {"total": 0, "without_comparison": 6, "best": [], "worst": []}


def test_every_tool_schema_is_named_after_its_tool(mcp_public):
    tools = mcp_public.request("tools/list").json()["result"]["tools"]
    assert {tool["inputSchema"]["title"] for tool in tools} == {
        f"{tool['name']}Arguments" for tool in tools
    }
