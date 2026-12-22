import pytest

ROTATION = {
    "date": "2026-09-16",
    "teams": [
        {"name": "branco", "players": ["tico", "bento"]},
        {"name": "azul", "players": ["duda", "lelo"]},
        {"name": "verde", "players": ["biel", "beto"]},
    ],
    "matches": [
        {
            "home": "branco",
            "away": "azul",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "tico"}],
            "lineup_changes": [
                {"team": "branco", "player": "gil", "kind": "goalkeeper"},
                {"team": "azul", "player": "nico", "kind": "goalkeeper"},
            ],
        },
        {
            "home": "branco",
            "away": "verde",
            "home_score": 0,
            "away_score": 1,
            "goals": [{"player": "biel"}],
            "lineup_changes": [
                {"team": "branco", "player": "gil", "kind": "goalkeeper"},
                {"team": "verde", "player": "nico", "kind": "goalkeeper"},
            ],
        },
        {
            "home": "verde",
            "away": "azul",
            "home_score": 0,
            "away_score": 2,
            "goals": [{"player": "gil"}, {"player": "lelo"}],
            "lineup_changes": [
                {"team": "verde", "player": "nico", "kind": "goalkeeper"},
                {"team": "azul", "player": "gil", "kind": "goalkeeper"},
            ],
        },
    ],
}

FIXED = {
    "date": "2026-09-17",
    "teams": [
        {"name": "branco", "players": ["tico", "bento", "zeca"], "goalkeeper": "zeca"},
        {"name": "azul", "players": ["duda", "lelo"]},
    ],
    "matches": [
        {
            "home": "branco",
            "away": "azul",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "tico"}],
        },
    ],
}


def by_name(api, group: int) -> dict[str, dict]:
    return {row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]}


def player_ids(api, group: int) -> dict[str, int]:
    return {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def members(day: dict, team: str) -> dict[str, dict]:
    standing = next(s for s in day["standings"] if s["name"] == team)
    return {member["name"]: member for member in standing["members"]}


def test_a_fixed_goalkeeper_is_stored_placed_in_goal_and_keeps_the_title(api, group):
    bento = api.player(group, "bento")
    api.patch(f"/api/groups/{group}/players/{bento}", json={"positions": ["goalkeeper"]})
    api.record_day(group, FIXED)

    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    branco = members(day, "branco")
    assert {name: member["goalkeeper"] for name, member in branco.items()} == {
        "bento": False,
        "tico": False,
        "zeca": True,
    }
    assert branco["zeca"]["line"] == "goalkeeper"
    assert branco["bento"]["line"] != "goalkeeper"
    assert not any(member["goalkeeper"] for member in members(day, "azul").values())

    zeca = by_name(api, group)["zeca"]
    assert (zeca["matchdays"], zeca["matches"], zeca["wins"], zeca["titles"]) == (1, 1, 1, 1)


def test_rotating_goalkeepers_count_for_the_matches_they_kept_goal(api, group):
    api.record_day(group, ROTATION)
    rows = by_name(api, group)

    gil = rows["gil"]
    record = tuple(gil[key] for key in ("matchdays", "matches", "wins", "draws", "losses"))
    assert record == (1, 3, 2, 0, 1)
    assert (gil["points"], gil["goals"], gil.get("titles", 0)) == (6, 1, 0)
    assert round(gil["win_rate"], 6) == round(6 / 9, 6)
    assert gil["presence"] == 1.0

    nico = rows["nico"]
    assert (nico["matches"], nico["wins"], nico["losses"], nico["points"]) == (3, 1, 2, 3)

    assert rows["duda"]["titles"] == 1
    assert rows["tico"]["matches"] == 2

    timeline = api.get(f"/api/groups/{group}/timeline").json()
    assert timeline["points"][0]["players"] == 8


def test_a_rotating_goalkeeper_pairs_and_faces_only_in_the_matches_he_kept_goal(api, group):
    api.record_day(group, ROTATION)
    ids = player_ids(api, group)

    detail = api.get(f"/api/groups/{group}/players/{ids['gil']}/detail?min_matchdays=1").json()
    partners = {p["name"]: p for p in detail["partners"]}
    assert partners["tico"]["win_rate"] == 0.5
    assert partners["duda"]["win_rate"] == 1.0
    assert "nico" not in partners
    assert "biel" not in partners

    rivals = api.get(f"/api/groups/{group}/rivalries?min_matchdays=1").json()["classics"]
    gil_nico = next(r for r in rivals if {r["leader"], r["trailer"]} == {"gil", "nico"})
    assert gil_nico["leader"] == "gil"
    assert (gil_nico["matches"], gil_nico["wins"], gil_nico["losses"]) == (3, 2, 1)
    gil_biel = next(r for r in rivals if {r["leader"], r["trailer"]} == {"gil", "biel"})
    assert gil_biel["matches"] == 2


def test_a_rotating_goalkeepers_goal_counts_for_his_team_in_that_match(api, group):
    api.record_day(group, ROTATION)
    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    azul = next(s for s in day["standings"] if s["name"] == "azul")
    assert day["champion_team_id"] == azul["team_id"]
    assert (azul["goals_for"], azul["goals_against"]) == (2, 1)
    assert day["goal_mismatch"] is False

    last = day["matches"][2]
    gil_goal = next(g for g in last["goals"] if g["player_name"] == "gil")
    assert gil_goal["team_id"] == azul["team_id"]
    assert [(c["player_name"], c["kind"], c["team_id"]) for c in last["lineup_changes"]] == [
        ("nico", "goalkeeper", last["home_team_id"]),
        ("gil", "goalkeeper", azul["team_id"]),
    ]


def test_a_rotating_goalkeeper_may_be_the_mvp(api, group):
    api.record_day(group, {**ROTATION, "mvp": "gil"})
    day = api.get(f"/api/groups/{group}/matchdays").json()["items"][0]
    assert day["mvp_name"] == "gil"


def teams(*groups, goalkeepers: dict[int, int] | None = None) -> list[dict]:
    out = [{"name": name, "player_ids": ids} for name, ids in groups]
    for index, keeper in (goalkeepers or {}).items():
        out[index]["goalkeeper_id"] = keeper
    return out


def one_match(changes: list[dict]) -> list[dict]:
    return [{
        "home_team_index": 0,
        "away_team_index": 1,
        "home_score": 0,
        "away_score": 0,
        "goals": [],
        "lineup_changes": changes,
    }]


@pytest.fixture
def squad(api, group) -> dict[str, int]:
    return {name: api.player(group, name) for name in ("tico", "duda", "biel", "gil", "nico")}


def day_body(squad: dict[str, int], changes: list[dict], goalkeepers=None) -> dict:
    return {
        "date": "2026-09-16",
        "teams": teams(
            ("branco", [squad["tico"]]),
            ("azul", [squad["duda"]]),
            ("verde", [squad["biel"]]),
            goalkeepers=goalkeepers,
        ),
        "matches": one_match(changes),
    }


def keeper(squad: dict[str, int], name: str, team_index: int) -> dict:
    return {"team_index": team_index, "player_id": squad[name], "kind": "goalkeeper"}


@pytest.mark.parametrize(
    ("changes", "goalkeepers", "code"),
    [
        (lambda s: [], lambda s: {0: s["duda"]}, "goalkeeper_not_in_team"),
        (lambda s: [keeper(s, "gil", 2)], None, "lineup_change_off_match"),
        (lambda s: [keeper(s, "duda", 0)], None, "goalkeeper_in_match"),
        (lambda s: [keeper(s, "tico", 1)], None, "goalkeeper_in_match"),
        (lambda s: [keeper(s, "gil", 0), keeper(s, "nico", 0)], None, "two_goalkeepers"),
        (lambda s: [keeper(s, "gil", 0), keeper(s, "gil", 1)], None, "duplicate_lineup_change"),
        (lambda s: [keeper(s, "gil", 0)], lambda s: {0: s["tico"]}, "fixed_goalkeeper_plays"),
    ],
)
def test_the_api_refuses_goalkeepers_that_contradict_the_match(
    api,
    group,
    squad,
    changes,
    goalkeepers,
    code,
):
    body = day_body(squad, changes(squad), goalkeepers(squad) if goalkeepers else None)
    r = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert r.status_code in (400, 422), r.text
    assert r.json()["detail"]["code"] == code


def test_a_rotating_goalkeeper_replaces_a_fixed_one_marked_out(api, group, squad):
    body = day_body(
        squad,
        [
            {"team_index": 0, "player_id": squad["tico"], "kind": "out"},
            keeper(squad, "gil", 0),
        ],
        {0: squad["tico"]},
    )
    r = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert r.status_code == 201, r.text
    assert by_name(api, group)["gil"]["matches"] == 1


def test_a_fixed_goalkeeper_of_the_resting_team_may_not_keep_goal_for_another(api, group, squad):
    body = day_body(squad, [keeper(squad, "biel", 0)], {2: squad["biel"]})
    r = api.post(f"/api/groups/{group}/matchdays", json=body)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "fixed_goalkeeper_elsewhere"


def test_the_mcp_refuses_a_fixed_goalkeeper_keeping_goal_for_another_team(api, mcp_account):
    api.group()
    group = api.last_group
    matchday = {
        "date": "2026-09-18",
        "teams": [
            {"name": "branco", "players": ["tico", "zeca"], "goalkeeper": "zeca"},
            {"name": "azul", "players": ["duda"]},
            {"name": "verde", "players": ["biel"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "verde",
                "home_score": 0,
                "away_score": 0,
                "lineup_changes": [{"team": "azul", "player": "zeca", "kind": "goalkeeper"}],
            },
        ],
    }
    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=matchday)
    assert preview["ok"] is False
    assert [issue["code"] for issue in preview["issues"]] == ["fixed_goalkeeper_elsewhere"]


def test_editing_a_matchday_replaces_its_goalkeepers(api, group, squad):
    first = day_body(
        squad,
        [keeper(squad, "gil", 0), keeper(squad, "nico", 1)],
        {2: squad["biel"]},
    )
    day = api.matchday(group, first["date"], first["teams"], first["matches"])
    assert members(day, "verde")["biel"]["goalkeeper"] is True

    second = day_body(squad, [keeper(squad, "nico", 0)])
    r = api.put(f"/api/groups/{group}/matchdays/{day['id']}", json=second)
    assert r.status_code == 200, r.text
    edited = r.json()
    assert [(c["player_id"], c["kind"]) for c in edited["matches"][0]["lineup_changes"]] == [
        (squad["nico"], "goalkeeper"),
    ]
    assert members(edited, "verde")["biel"]["goalkeeper"] is False
    rows = by_name(api, group)
    assert "gil" not in rows
    assert rows["nico"]["matches"] == 1


def test_deleting_a_rotating_goalkeeper_keeps_him_and_deleting_the_group_works(api, group):
    api.record_day(group, ROTATION)
    ids = player_ids(api, group)

    assert api.delete(f"/api/groups/{group}/players/{ids['gil']}").status_code == 204
    assert player_ids(api, group)["gil"] == ids["gil"]
    assert by_name(api, group)["gil"]["matches"] == 3

    assert api.delete(f"/api/groups/{group}").status_code == 204
    assert api.get(f"/api/groups/{group}").status_code == 404


def test_the_mcp_previews_commits_and_reads_the_goalkeepers(api, mcp_account):
    api.group()
    group = api.last_group
    matchday = {
        **ROTATION,
        "teams": [
            {"name": "branco", "players": ["tico", "bento", "zeca"], "goalkeeper": "Zeca"},
            *ROTATION["teams"][1:],
        ],
        "matches": [
            {
                **ROTATION["matches"][0],
                "lineup_changes": [{"team": "azul", "player": "nico", "kind": "goalkeeper"}],
            },
            {
                **ROTATION["matches"][1],
                "lineup_changes": [{"team": "verde", "player": "nico", "kind": "goalkeeper"}],
            },
            ROTATION["matches"][2],
        ],
    }
    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=matchday)
    assert preview["ok"] is True, preview["issues"]
    shown = preview["matchday"]
    assert shown["teams"][0]["goalkeeper"] == "zeca"
    assert "goalkeeper" not in shown["teams"][1]
    assert shown["matches"][2]["lineup_changes"] == [
        {"team": "verde", "player": "nico", "kind": "goalkeeper"},
        {"team": "azul", "player": "gil", "kind": "goalkeeper"},
    ]
    assert [match["goalkeepers"] for match in shown["matches"]] == [
        {"home": "zeca", "away": "nico"},
        {"home": "zeca", "away": "nico"},
        {"home": "nico", "away": "gil"},
    ]

    mcp_account.ok(
        "commit_matchday",
        group=group["slug"],
        matchday=matchday,
        preview_token=preview["preview_token"],
        create_missing_players=True,
    )
    recent = mcp_account.ok("recent_matchdays", group=group["slug"])["matchdays"][0]
    teams_out = {team["name"]: team for team in recent["teams"]}
    assert teams_out["branco"]["goalkeeper"] == "zeca"
    assert "goalkeeper" not in teams_out["azul"]
    assert recent["matches"][0]["lineup_changes"] == [
        {"player": "nico", "team": "azul", "kind": "goalkeeper"},
    ]


def test_the_mcp_refuses_a_fixed_goalkeeper_outside_the_team(api, mcp_account):
    api.group()
    group = api.last_group
    matchday = {
        **FIXED,
        "teams": [{**FIXED["teams"][0], "goalkeeper": "duda"}, FIXED["teams"][1]],
    }
    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=matchday)
    assert preview["ok"] is False
    assert [issue["code"] for issue in preview["issues"]] == ["goalkeeper_not_in_team"]


def test_the_mcp_preview_names_the_goalkeeper_of_each_side_of_every_match(api, mcp_account):
    api.group()
    group = api.last_group
    matchday = {
        **FIXED,
        "teams": [*FIXED["teams"], {"name": "verde", "players": ["biel", "beto"]}],
        "matches": [
            *FIXED["matches"],
            {
                "home": "branco",
                "away": "verde",
                "home_score": 0,
                "away_score": 0,
                "lineup_changes": [
                    {"team": "branco", "player": "zeca", "kind": "out"},
                    {"team": "branco", "player": "gil", "kind": "goalkeeper"},
                ],
            },
            {"home": "azul", "away": "verde", "home_score": 0, "away_score": 0},
            {
                "home": "branco",
                "away": "azul",
                "home_score": 0,
                "away_score": 0,
                "lineup_changes": [{"team": "branco", "player": "zeca", "kind": "out"}],
            },
        ],
    }

    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=matchday)

    assert preview["ok"] is True, preview["issues"]
    shown = preview["matchday"]["matches"]
    assert shown[0]["goalkeepers"] == {"home": "zeca", "away": None}
    assert shown[1]["goalkeepers"] == {"home": "gil", "away": None}
    assert "goalkeepers" not in shown[2]
    assert "goalkeepers" not in shown[3]


def test_a_preview_with_two_teams_of_the_same_name_keeps_the_first_ones_goalkeeper(
    api,
    mcp_account,
):
    api.group()
    group = api.last_group
    matchday = {
        **FIXED,
        "teams": [
            FIXED["teams"][0],
            {"name": "branco", "players": ["duda", "lelo"], "goalkeeper": "lelo"},
        ],
    }

    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=matchday)

    assert [issue["code"] for issue in preview["issues"]] == ["duplicate_team"]
    assert preview["matchday"]["matches"][0]["goalkeepers"]["home"] == "zeca"
