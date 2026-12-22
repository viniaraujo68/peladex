import pytest

THREE_TEAMS = {
    "date": "2026-09-16",
    "teams": [
        {"name": "branco", "players": ["ana", "bia"]},
        {"name": "azul", "players": ["caio", "davi"]},
        {"name": "verde", "players": ["edu", "fabio"]},
    ],
    "matches": [
        {
            "home": "branco",
            "away": "azul",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "edu"}],
            "lineup_changes": [
                {"team": "branco", "player": "bia", "kind": "out"},
                {"team": "branco", "player": "edu", "kind": "in"},
            ],
        },
        {
            "home": "azul",
            "away": "verde",
            "home_score": 2,
            "away_score": 0,
            "goals": [{"player": "caio"}, {"player": "davi"}],
        },
        {
            "home": "verde",
            "away": "branco",
            "home_score": 0,
            "away_score": 1,
            "goals": [{"player": "ana"}],
        },
    ],
}

OUTSIDER = {
    "date": "2026-09-16",
    "teams": [{"name": "branco", "players": ["ana"]}, {"name": "azul", "players": ["caio"]}],
    "matches": [
        {
            "home": "branco",
            "away": "azul",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "zeca"}],
            "lineup_changes": [{"team": "branco", "player": "zeca", "kind": "in"}],
        },
        {
            "home": "azul",
            "away": "branco",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "caio"}],
        },
    ],
}


def by_name(api, group: int) -> dict[str, dict]:
    return {row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]}


def player_ids(api, group: int) -> dict[str, int]:
    return {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def test_each_match_counts_for_whoever_played_it(api, group):
    api.record_day(group, THREE_TEAMS)
    rows = by_name(api, group)

    edu = rows["edu"]
    assert (edu["matches"], edu["wins"], edu["losses"], edu["points"]) == (3, 1, 2, 3)
    assert edu["goals"] == 1
    assert edu.get("titles", 0) == 0

    bia = rows["bia"]
    assert (bia["matches"], bia["wins"], bia["points"]) == (1, 1, 3)
    assert bia["titles"] == 1

    ana = rows["ana"]
    assert (ana["matches"], ana["wins"], ana["points"], ana["titles"]) == (2, 2, 6, 1)


def test_the_day_table_and_the_goal_credit_follow_the_completed_team(api, group):
    api.record_day(group, THREE_TEAMS)
    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    branco = next(s for s in day["standings"] if s["name"] == "branco")
    assert (branco["played"], branco["wins"], branco["points"]) == (2, 2, 6)
    assert day["champion_team_id"] == branco["team_id"]

    first = day["matches"][0]
    assert first["goals"][0]["team_id"] == branco["team_id"]
    assert [(c["player_name"], c["kind"], c["team_id"]) for c in first["lineup_changes"]] == [
        ("bia", "out", branco["team_id"]),
        ("edu", "in", branco["team_id"]),
    ]
    assert day["matches"][1]["lineup_changes"] == []


def test_partners_rivals_and_combos_count_only_the_shared_matches(api, group):
    api.record_day(group, THREE_TEAMS)
    ids = player_ids(api, group)

    detail = api.get(f"/api/groups/{group}/players/{ids['edu']}/detail?min_matchdays=1").json()
    partners = {p["name"]: p for p in detail["partners"]}
    assert partners["ana"]["win_rate"] == 1.0
    assert round(partners["fabio"]["win_rate"], 6) == 0.0
    assert "bia" not in partners

    rivals = api.get(f"/api/groups/{group}/rivalries?min_matchdays=1").json()["classics"]
    edu_caio = next(r for r in rivals if {r["leader"], r["trailer"]} == {"edu", "caio"})
    assert (edu_caio["matches"], edu_caio["wins"], edu_caio["losses"]) == (2, 1, 1)

    combo = api.post(
        f"/api/groups/{group}/combo",
        json={"together": [ids["edu"], ids["ana"]], "against": []},
    ).json()
    assert (combo["matchdays"], combo["matches"], combo["wins"]) == (1, 1, 1)

    nobody = api.post(
        f"/api/groups/{group}/combo",
        json={"together": [], "against": [ids["edu"]]},
    ).json()
    assert (nobody["matchdays"], nobody["matches"]) == (0, 0)


def test_a_completer_on_no_team_counts_as_present(api, group):
    api.record_day(group, OUTSIDER)
    zeca = by_name(api, group)["zeca"]
    assert (zeca["matchdays"], zeca["matches"], zeca["wins"], zeca["goals"]) == (1, 1, 1, 1)

    ids = player_ids(api, group)
    history = api.get(f"/api/groups/{group}/players/{ids['zeca']}/detail").json()["history"]
    assert [(row["team_name"], row["played"]) for row in history] == [("branco", 1)]

    timeline = api.get(f"/api/groups/{group}/timeline").json()
    assert timeline["points"][0]["players"] == 3

    assert api.delete(f"/api/groups/{group}/players/{ids['zeca']}").status_code == 204
    assert player_ids(api, group)["zeca"] == ids["zeca"]


def teams(*groups):
    return [{"name": name, "player_ids": ids} for name, ids in groups]


def match(changes: list[dict], goals: list[dict] | None = None) -> list[dict]:
    return [{
        "home_team_index": 0,
        "away_team_index": 1,
        "home_score": len(goals or []),
        "away_score": 0,
        "goals": goals or [],
        "lineup_changes": changes,
    }]


@pytest.mark.parametrize(
    ("change", "goal", "code"),
    [
        ({"team_index": 2, "player": "edu", "kind": "in"}, None, "lineup_change_off_match"),
        ({"team_index": 0, "player": "caio", "kind": "in"}, None, "completer_in_match"),
        ({"team_index": 0, "player": "caio", "kind": "out"}, None, "left_out_not_in_team"),
        ({"team_index": 0, "player": "ana", "kind": "out"}, "ana", "scorer_left_out"),
    ],
)
def test_the_api_refuses_lineup_changes_that_contradict_the_match(api, group, change, goal, code):
    ids = {name: api.player(group, name) for name in ("ana", "caio", "edu")}
    body = {
        "date": "2026-09-16",
        "teams": teams(("BRANCO", [ids["ana"]]), ("AZUL", [ids["caio"]]), ("VERDE", [ids["edu"]])),
        "matches": match(
            [{"team_index": change["team_index"], "player_id": ids[change["player"]],
              "kind": change["kind"]}],
            [{"player_id": ids[goal]}] if goal else None,
        ),
    }
    r = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert r.status_code in (400, 422), r.text
    assert r.json()["detail"]["code"] == code


def test_the_api_refuses_two_changes_for_one_player_in_a_match(api, group):
    ana, caio, edu = (api.player(group, name) for name in ("ana", "caio", "edu"))
    body = {
        "date": "2026-09-16",
        "teams": teams(("BRANCO", [ana]), ("AZUL", [caio]), ("VERDE", [edu])),
        "matches": match([
            {"team_index": 0, "player_id": edu, "kind": "in"},
            {"team_index": 1, "player_id": edu, "kind": "in"},
        ]),
    }
    r = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert r.status_code == 400, r.text
    assert r.json()["detail"]["code"] == "duplicate_lineup_change"


def test_editing_a_matchday_replaces_its_lineup_changes(api, group):
    ana, caio, edu = (api.player(group, name) for name in ("ana", "caio", "edu"))
    lineup = teams(("BRANCO", [ana]), ("AZUL", [caio]), ("VERDE", [edu]))
    day = api.matchday(
        group, "2026-09-16", lineup,
        match([{"team_index": 0, "player_id": edu, "kind": "in"}], [{"player_id": edu}]),
    )
    assert day["matches"][0]["goals"][0]["team_id"] == day["matches"][0]["home_team_id"]

    r = api.put(
        f"/api/groups/{group}/matchdays/{day['id']}",
        json={"date": "2026-09-16", "teams": lineup, "matches": match([])},
    )
    assert r.status_code == 200, r.text
    assert r.json()["matches"][0]["lineup_changes"] == []
    assert by_name(api, group)["edu"]["matches"] == 0


def test_the_mcp_shows_the_lineup_changes_and_the_notes(api, mcp_account):
    api.group()
    group = api.last_group
    matchday = {**THREE_TEAMS, "notes": "bia chegou atrasada"}
    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=matchday)
    day = preview["matchday"]
    assert day["notes"] == "bia chegou atrasada"
    assert day["matches"][0]["lineup_changes"] == [
        {"team": "branco", "player": "bia", "kind": "out"},
        {"team": "branco", "player": "edu", "kind": "in"},
    ]
    assert "lineup_changes" not in day["matches"][1]

    mcp_account.ok(
        "commit_matchday",
        group=group["slug"],
        matchday=matchday,
        preview_token=preview["preview_token"],
        create_missing_players=True,
    )
    recent = mcp_account.ok("recent_matchdays", group=group["slug"])["matchdays"][0]
    assert recent["notes"] == "bia chegou atrasada"
    assert recent["matches"][0]["lineup_changes"] == [
        {"player": "bia", "team": "branco", "kind": "out"},
        {"player": "edu", "team": "branco", "kind": "in"},
    ]
