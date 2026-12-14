import time

import pytest

from tests.conftest import PELADA_TEXT


def test_preview_reports_the_day_without_writing(api, group):
    r = api.post(f"/api/groups/{group}/import/preview", json={"text": PELADA_TEXT})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert len(body["new_players"]) == 21
    day = body["matchdays"][0]
    assert day["already_exists"] is False
    assert [s["name"] for s in day["standings"]] == ["branco", "vermelho", "azul"]
    assert [s["points"] for s in day["standings"]] == [12, 4, 3]
    assert api.get(f"/api/groups/{group}/matchdays").json() == []


@pytest.mark.parametrize("track_scorers", [True, False])
def test_preview_warns_about_missing_scorers_only_when_the_group_tracks_them(
        api, group, track_scorers):
    api.patch(f"/api/groups/{group}", json={"track_scorers": track_scorers})
    text = "2026-09-16\nBRANCO: tico\nAZUL: tuca\nBRANCO 1x0 AZUL\n"
    body = api.post(f"/api/groups/{group}/import/preview", json={"text": text}).json()
    codes = [i["code"] for i in body["issues"]]
    assert ("goal_count_mismatch" in codes) is track_scorers


def test_commit_creates_players_venue_and_the_matchday(api, group):
    r = api.import_text(group, PELADA_TEXT)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["created_players"]) == 21

    days = api.get(f"/api/groups/{group}/matchdays").json()
    assert len(days) == 1
    day = days[0]
    assert day["date"] == "2026-09-16"
    assert day["venue_name"] == "Campo do Ze"
    assert day["mvp_name"] == "tico"
    assert day["total_goals"] == 6
    assert day["goal_mismatch"] is False
    champion = next(s for s in day["standings"] if s["team_id"] == day["champion_team_id"])
    assert champion["name"] == "branco"
    assert day["top_scorers"][0] == {"player_id": day["top_scorers"][0]["player_id"],
                                     "name": "tico", "goals": 3}


def test_importing_a_date_that_already_has_a_day_always_conflicts(api, group):
    api.import_text(group, PELADA_TEXT)
    again = api.import_text(group, PELADA_TEXT)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "matchday_exists"
    assert len(api.get(f"/api/groups/{group}/matchdays").json()) == 1


def test_the_preview_reports_a_date_that_already_has_a_day_as_an_error(api, group):
    api.import_text(group, PELADA_TEXT)
    body = api.post(f"/api/groups/{group}/import/preview", json={"text": PELADA_TEXT}).json()
    assert body["ok"] is False
    assert [(i["code"], i["line"], i["severity"]) for i in body["issues"]] == [
        ("matchday_exists", 1, "error"),
    ]


def test_the_same_date_twice_in_one_text_is_an_error_on_the_second_block(api, group):
    day = "2026-09-16\nBRANCO: a\nAZUL: b\nBRANCO 1x0 AZUL: a\n"
    body = api.post(f"/api/groups/{group}/import/preview", json={"text": f"{day}---\n{day}"}).json()
    assert [(i["code"], i["line"]) for i in body["issues"]] == [("duplicate_date", 6)]

    r = api.import_text(group, f"{day}---\n{day}")
    assert r.json()["detail"]["code"] == "import_invalid"
    assert api.get(f"/api/groups/{group}/matchdays").json() == []


def test_a_second_import_reuses_the_players_already_created(api, group):
    api.import_text(group, PELADA_TEXT)
    text = (
        "2026-09-23\n"
        "BRANCO: tico, bento\n"
        "AZUL: tuca, paulo\n"
        "BRANCO 1x0 AZUL\n"
        "tico\n"
    )
    r = api.import_text(group, text)
    assert r.status_code == 200
    assert r.json()["created_players"] == []
    assert len(api.get(f"/api/groups/{group}/players").json()) == 21


def test_a_text_with_errors_is_refused(api, group):
    r = api.import_text(group, "2026-09-16\nAZUL: a\nBRANCO: b\nAZUL 0x0 AZUL\n")
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "import_invalid"
    assert api.get(f"/api/groups/{group}/matchdays").json() == []


def test_new_players_are_refused_when_creation_is_off(api, group):
    r = api.post(f"/api/groups/{group}/import",
                 json={"text": PELADA_TEXT, "create_missing_players": False})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "unknown_players"


def test_several_matchdays_import_in_one_go(api, group):
    text = (
        "2026-09-16\nBRANCO: a, b\nAZUL: c, d\nBRANCO 1x0 AZUL: a\n"
        "---\n"
        "2026-09-23\nBRANCO: a, c\nAZUL: b, d\nAZUL 2x0 BRANCO: b, d\n"
    )
    r = api.import_text(group, text)
    assert r.status_code == 200
    assert len(r.json()["created_matchday_ids"]) == 2
    assert len(api.get(f"/api/groups/{group}/matchdays").json()) == 2


def preview(api, group, text):
    return api.post(f"/api/groups/{group}/import/preview", json={"text": text})


def test_a_full_roster_still_imports(api, group):
    home = ", ".join(f"h{i}" for i in range(40))
    away = ", ".join(f"a{i}" for i in range(40))
    r = api.import_text(group, f"2026-01-01\nbranco: {home}\nazul: {away}\nbranco 1x0 azul: h0\n")
    assert r.status_code == 200, r.text
    assert len(r.json()["created_players"]) == 80


@pytest.mark.timing
def test_a_200k_single_line_preview_is_fast_and_small(api, group):
    text = ("2026-01-01\na: p1\nb: p2\nc: " + "p1 " * 100_000)[:200_000]
    start = time.perf_counter()
    r = preview(api, group, text)
    assert time.perf_counter() - start < 3.0
    assert r.status_code == 200
    assert len(r.content) < 200_000


@pytest.mark.ratelimit
@pytest.mark.parametrize("path", ["import/preview", "import"])
def test_the_import_routes_are_rate_limited(api, group, rate_limits, path):
    statuses = [
        api.post(f"/api/groups/{group}/{path}", json={"text": "x"}).status_code
        for _ in range(25)
    ]
    assert 429 in statuses


def test_issues_carry_their_parameters_for_translation(api, group):
    r = preview(api, group, "2026-09-16\nAZUL: ana\nBRANCO: bia\nAZUL 1x0 ROXO\n")
    assert r.status_code == 200
    issue = next(i for i in r.json()["issues"] if i["code"] == "unknown_team")
    assert issue["params"] == {"team": "ROXO"}
    assert issue["message"] == "Team “ROXO” was not lined up on this day."


POINTS_VERSUS_RATE_TEXT = (
    "2026-09-16\nBRANCO: ana\nAZUL: bia\nVERDE: cris\n"
    "BRANCO 1x0 VERDE: ana\nBRANCO 1x0 VERDE: ana\nAZUL 1x0 BRANCO: bia\n"
)
HEAD_TO_HEAD_TEXT = (
    "2026-09-16\nAZUL: ana\nBRANCO: bia\nVERDE: cris\n"
    "BRANCO 2x1 AZUL: bia, bia, ana\nVERDE 1x0 BRANCO: cris\nAZUL 1x0 VERDE: ana\n"
)
SHARED_STANDING_FIELDS = ["name", "played", "wins", "draws", "losses", "goals_for",
                          "goals_against", "goal_diff", "points", "win_rate"]


def preview_order(api, group, text):
    body = preview(api, group, text).json()
    assert body["ok"] is True, body["issues"]
    return [s["name"] for s in body["matchdays"][0]["standings"]]


def test_the_preview_ranks_by_points_unless_the_group_picks_win_rate(api, group):
    assert preview_order(api, group, POINTS_VERSUS_RATE_TEXT) == ["branco", "azul", "verde"]
    api.patch(f"/api/groups/{group}", json={"standings_order": "win_rate"})
    assert preview_order(api, group, POINTS_VERSUS_RATE_TEXT) == ["azul", "branco", "verde"]


def test_the_preview_breaks_a_two_team_tie_by_head_to_head(api, group):
    assert preview_order(api, group, HEAD_TO_HEAD_TEXT) == ["branco", "azul", "verde"]


@pytest.mark.parametrize("standings_order", ["points", "win_rate"])
@pytest.mark.parametrize("text", [POINTS_VERSUS_RATE_TEXT, HEAD_TO_HEAD_TEXT],
                         ids=["points_versus_rate", "head_to_head"])
def test_the_preview_standings_match_the_saved_day(api, group, standings_order, text):
    api.patch(f"/api/groups/{group}", json={"standings_order": standings_order})
    previewed = preview(api, group, text).json()["matchdays"][0]["standings"]
    assert api.import_text(group, text).status_code == 200
    saved = api.get(f"/api/groups/{group}/matchdays").json()[0]["standings"]
    assert all(set(row) == set(SHARED_STANDING_FIELDS) for row in previewed)
    assert previewed == [{key: row[key] for key in SHARED_STANDING_FIELDS} for row in saved]


def test_the_preview_card_is_the_day_as_it_will_be_saved(api, group):
    card = preview(api, group, PELADA_TEXT).json()["matchdays"][0]["card"]
    assert api.get(f"/api/groups/{group}/players").json() == []
    assert api.get(f"/api/groups/{group}/matchdays").json() == []

    assert api.import_text(group, PELADA_TEXT).status_code == 200
    saved = api.get(f"/api/groups/{group}/matchdays").json()[0]

    def shape(day):
        champion = next(s["name"] for s in day["standings"] if s["team_id"] == day["champion_team_id"])
        return {
            "date": day["date"],
            "venue_name": day["venue_name"],
            "mvp_name": day["mvp_name"],
            "champion": champion,
            "standings": [(s["name"], s["points"], [m["name"] for m in s["members"]])
                          for s in day["standings"]],
            "top_scorers": [(s["name"], s["goals"]) for s in day["top_scorers"]],
            "matches": [(m["home_team_name"], m["home_score"], m["away_score"],
                         m["away_team_name"], [g["player_name"] for g in m["goals"]])
                        for m in day["matches"]],
            "total_goals": day["total_goals"],
            "single_match": day["single_match"],
        }

    assert shape(card) == shape(saved)
