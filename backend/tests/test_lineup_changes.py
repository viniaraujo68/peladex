import time
from datetime import date

import pytest

from app import parser

TODAY = date(2026, 12, 17)

THREE_TEAMS = """2026-09-16
BRANCO: ana, bia
AZUL: caio, davi
VERDE: edu, fabio
BRANCO 1x0 AZUL: edu
Complete branco: edu no lugar de bia
AZUL 2x0 VERDE: caio, davi
VERDE 0x1 BRANCO: ana
"""

OUTSIDER = """2026-09-16
BRANCO: ana
AZUL: caio
BRANCO 1x0 AZUL: zeca
Complete branco: zeca
AZUL 1x0 BRANCO: caio
"""


def parse(text: str, outfield_players: int | None = None) -> parser.ParseResult:
    return parser.parse(text, today=TODAY, outfield_players=outfield_players)


def changes(match: parser.ParsedMatch) -> list[tuple[str, str, str]]:
    return [(c.player, c.team, c.kind) for c in match.lineup_changes]


def codes(result: parser.ParseResult) -> list[str]:
    return [issue.code for issue in result.issues]


def test_a_completer_goes_to_the_only_team_a_player_short():
    result = parse(
        "2026-09-16\n"
        "BRANCO: ana, bia\n"
        "AZUL: caio\n"
        "VERDE: edu, fabio\n"
        "BRANCO 0x2 AZUL: edu, caio\n"
        "Complete: edu\n",
        outfield_players=2,
    )
    assert result.ok, result.issues
    match = result.matchdays[0].matches[0]
    assert changes(match) == [("edu", "azul", "in")]
    assert [(g.player, g.team) for g in match.goals] == [("edu", "azul"), ("caio", "azul")]


def test_without_a_single_short_team_the_completer_needs_the_team_named():
    text = "2026-09-16\nBRANCO: ana\nAZUL: caio\nVERDE: edu\nBRANCO 0x0 AZUL\nComplete: edu\n"
    assert "completer_team_unknown" in codes(parse(text, outfield_players=2))
    assert "completer_team_unknown" in codes(parse(text, outfield_players=1))

    named = parse(text.replace("Complete:", "Complete azul:"), outfield_players=1)
    assert named.ok, named.issues
    assert changes(named.matchdays[0].matches[0]) == [("edu", "azul", "in")]


def test_in_place_of_marks_the_replaced_player_out_on_their_team():
    result = parse(THREE_TEAMS)
    assert result.ok, result.issues
    first, second, third = result.matchdays[0].matches
    assert changes(first) == [("bia", "branco", "out"), ("edu", "branco", "in")]
    assert changes(second) == changes(third) == []


def test_fora_takes_a_player_out_of_one_match_only():
    result = parse(
        "2026-09-16\nBRANCO: ana, bia\nAZUL: caio\n"
        "BRANCO 0x0 AZUL\nFora: bia\nBRANCO 1x0 AZUL: bia\n"
    )
    assert result.ok, result.issues
    first, second = result.matchdays[0].matches
    assert changes(first) == [("bia", "branco", "out")]
    assert changes(second) == []
    assert [g.player for g in second.goals] == ["bia"]


@pytest.mark.parametrize(
    ("lines", "code"),
    [
        ("BRANCO 1x0 AZUL: bia\nFora: bia", "scorer_left_out"),
        ("BRANCO 0x0 AZUL\nComplete branco: caio", "completer_in_match"),
        ("BRANCO 0x0 AZUL\nComplete verde: edu", "lineup_change_off_match"),
        ("BRANCO 0x0 AZUL\nFora: edu", "left_out_not_in_match"),
        ("BRANCO 0x0 AZUL\nComplete branco: edu\nComplete azul: edu", "duplicate_lineup_change"),
        ("BRANCO 1x0 AZUL: edu", "scorer_off_match"),
    ],
)
def test_lineup_changes_that_contradict_the_match_are_errors(lines, code):
    result = parse("2026-09-16\nBRANCO: ana, bia\nAZUL: caio\nVERDE: edu\n" + lines + "\n")
    assert code in codes(result)
    assert not result.ok


def test_a_lineup_change_before_any_match_is_an_error():
    result = parse("2026-09-16\nBRANCO: ana\nAZUL: caio\nComplete: edu\nBRANCO 0x0 AZUL\n")
    assert "lineup_change_without_match" in codes(result)
    assert not result.ok


def test_the_short_team_is_judged_after_every_change_of_the_match():
    result = parse(
        "2026-09-16\nBRANCO: ana, bia, gil\nAZUL: caio, davi, hugo\nVERDE: edu\n"
        "BRANCO 0x1 AZUL: edu\nComplete: edu\nFora: davi\n",
        outfield_players=3,
    )
    assert result.ok, result.issues
    match = result.matchdays[0].matches[0]
    assert changes(match) == [("davi", "azul", "out"), ("edu", "azul", "in")]
    assert [(g.player, g.team) for g in match.goals] == [("edu", "azul")]


def test_lineup_change_names_split_like_team_names():
    result = parse(
        "2026-09-16\nBRANCO: ana, bia\nAZUL: caio\nVERDE: edu, fabio\n"
        "BRANCO 0x0 AZUL\nComplete azul: edu fabio\nFora: ana bia\n"
    )
    assert result.ok, result.issues
    assert result.new_players == ["ana", "bia", "caio", "edu", "fabio"]
    assert changes(result.matchdays[0].matches[0]) == [
        ("edu", "azul", "in"),
        ("fabio", "azul", "in"),
        ("ana", "branco", "out"),
        ("bia", "branco", "out"),
    ]


def test_a_comma_list_of_completers_keeps_each_name_whole():
    result = parse(
        "2026-09-16\nBRANCO: ana, bia\nAZUL: caio\n"
        "BRANCO 0x0 AZUL\nComplete azul: zeca, joao pedro,\n"
    )
    assert result.ok, result.issues
    assert changes(result.matchdays[0].matches[0]) == [
        ("zeca", "azul", "in"),
        ("joao pedro", "azul", "in"),
    ]


def test_a_goal_line_splits_names_only_by_the_two_teams_of_the_match():
    result = parse(
        "2026-09-16\nBRANCO: ana, bia\nAZUL: caio\nVERDE: ana bia, zeca\n"
        "BRANCO 2x0 AZUL: ana bia\n"
    )
    assert result.ok, result.issues
    assert [g.player for g in result.matchdays[0].matches[0].goals] == ["ana", "bia"]


def test_a_goal_by_a_left_out_player_with_a_long_name_is_an_error():
    result = parse(
        "2026-09-16\nBRANCO: joao victor, bia\nAZUL: caio\n"
        "BRANCO 1x0 AZUL: joao victor\nFora: joao victor\n"
    )
    assert "scorer_left_out" in codes(result)
    assert not result.ok


def test_teams_named_like_a_lineup_change_still_import():
    result = parse(
        "2026-09-16\nCASA: ana\nFORA: caio\nCASA 1x0 FORA: ana\nFORA 0x0 CASA\n"
        "Fora: caio\n"
    )
    assert result.ok, result.issues
    first, second = result.matchdays[0].matches
    assert (first.home_team, first.away_team) == ("casa", "fora")
    assert changes(second) == [("caio", "fora", "out")]


def test_a_match_takes_a_bounded_number_of_lineup_changes():
    home = ", ".join(f"p{n}" for n in range(40))
    away = ", ".join(f"q{n}" for n in range(40))
    result = parse(
        f"2026-09-16\nBRANCO: {home}\nAZUL: {away}\nBRANCO 0x0 AZUL\n"
        f"Fora: {home}, {away}\nComplete branco: zeca\n"
    )
    assert "too_many_lineup_changes" in codes(result)
    assert not result.ok


@pytest.mark.timing
def test_a_200k_text_full_of_completers_parses_fast():
    lines = []
    for day in range(6):
        lines += [
            f"2026-0{day + 1}-10",
            "A: " + ", ".join(f"p{n}" for n in range(40)),
            "B: " + ", ".join(f"q{n}" for n in range(40)),
        ]
        for match in range(60):
            lines += ["A 0x0 B", "Complete a: " + ", ".join(f"c{day}x{match}x{n}" for n in range(80))]
        lines.append("---")
    text = "\n".join(lines)[:200_000]
    start = time.perf_counter()
    parse(text)
    assert time.perf_counter() - start < 2.0


def test_a_completer_on_no_team_is_a_new_player_and_can_be_the_mvp():
    result = parse(OUTSIDER + "MVP: zeca\n")
    assert result.ok, result.issues
    assert result.new_players == ["ana", "caio", "zeca"]
    assert result.matchdays[0].mvp == "zeca"


def by_name(api, group: int) -> dict[str, dict]:
    return {row["name"]: row for row in api.get(f"/api/groups/{group}/stats").json()["ranking"]}


def player_ids(api, group: int) -> dict[str, int]:
    return {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def test_each_match_counts_for_whoever_played_it(api, group):
    assert api.import_text(group, THREE_TEAMS).status_code == 200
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
    api.import_text(group, THREE_TEAMS)
    day = api.get(f"/api/groups/{group}/matchdays").json()[0]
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
    api.import_text(group, THREE_TEAMS)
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
    assert api.import_text(group, OUTSIDER).status_code == 200
    zeca = by_name(api, group)["zeca"]
    assert (zeca["matchdays"], zeca["matches"], zeca["wins"], zeca["goals"]) == (1, 1, 1, 1)

    ids = player_ids(api, group)
    history = api.get(f"/api/groups/{group}/players/{ids['zeca']}/detail").json()["history"]
    assert [(row["team_name"], row["played"]) for row in history] == [("branco", 1)]

    timeline = api.get(f"/api/groups/{group}/timeline").json()
    assert timeline["points"][0]["players"] == 3

    assert api.delete(f"/api/groups/{group}/players/{ids['zeca']}").status_code == 204
    assert player_ids(api, group)["zeca"] == ids["zeca"]


def test_the_short_team_is_found_with_the_group_lineup_size(api, group):
    api.patch(f"/api/groups/{group}", json={"outfield_players": 2})
    text = "2026-09-16\nBRANCO: ana, bia\nAZUL: caio\nVERDE: edu\nBRANCO 0x1 AZUL: edu\nComplete: edu\n"
    preview = api.post(f"/api/groups/{group}/import/preview", json={"text": text}).json()
    assert preview["ok"], preview["issues"]
    assert preview["matchdays"][0]["matches"][0]["lineup_changes"] == [
        {"team": "azul", "player": "edu", "kind": "in"},
    ]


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
    text = THREE_TEAMS + "Obs: bia chegou atrasada\n"
    preview = mcp_account.ok("preview_matchday", group=group["slug"], text=text)
    day = preview["matchdays"][0]
    assert day["notes"] == "bia chegou atrasada"
    assert day["matches"][0]["lineup_changes"] == [
        {"team": "branco", "player": "bia", "kind": "out"},
        {"team": "branco", "player": "edu", "kind": "in"},
    ]
    assert "lineup_changes" not in day["matches"][1]

    mcp_account.ok(
        "commit_matchday",
        group=group["slug"],
        text=text,
        preview_token=preview["preview_token"],
        create_missing_players=True,
    )
    recent = mcp_account.ok("recent_matchdays", group=group["slug"])["matchdays"][0]
    assert recent["matches"][0]["lineup_changes"] == [
        {"player": "bia", "team": "branco", "kind": "out"},
        {"player": "edu", "team": "branco", "kind": "in"},
    ]
