import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app import models, named_matchday
from app.db import engine
from app.named_matchday import NamedMatchday, NamedMatchdayError


def two_teams(goals: list[dict] | None = None, **match) -> dict:
    return {
        "date": "2026-09-16",
        "teams": [
            {"name": "branco", "players": ["tico", "bento"]},
            {"name": "azul", "players": ["tuca", "paulo"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": goals if goals is not None else [{"player": "tico"}],
                **match,
            },
        ],
    }


def record(group_id: int, day: dict, create_missing_players: bool = True):
    with Session(engine) as db:
        recorded = named_matchday.record(
            db,
            db.get(models.Group, group_id),
            NamedMatchday.model_validate(day),
            create_missing_players,
        )
        db.commit()
        return recorded.matchday.id, recorded.created_players, recorded.warnings


def preview(group_id: int, day: dict) -> named_matchday.Preview:
    with Session(engine) as db:
        return named_matchday.preview(
            db,
            db.get(models.Group, group_id),
            NamedMatchday.model_validate(day),
        )


def roster(api, group: int) -> dict[str, int]:
    return {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def test_names_resolve_ignoring_case_and_accents(api, group):
    ids = {name: api.player(group, name) for name in ("joão", "tico", "tuca", "paulo")}
    day = two_teams()
    day["teams"] = [
        {"name": "Branco", "players": ["TICO", "Joao"]},
        {"name": "Azul", "players": ["Túca", "paulo"]},
    ]
    day["matches"][0] |= {"home": "BRANCO", "away": "azúl"}
    day["matches"][0]["goals"] = [{"player": "Joáo", "assist": "tiço"}]
    day["mvp"] = "JOÃO"

    matchday_id, created, _ = record(group, day, create_missing_players=False)

    assert created == []
    assert roster(api, group) == ids
    saved = api.get(f"/api/groups/{group}/matchdays/{matchday_id}").json()
    goal = saved["matches"][0]["goals"][0]
    assert (goal["player_id"], goal["assist_player_id"]) == (ids["joão"], ids["tico"])
    assert saved["mvp_player_id"] == ids["joão"]
    branco = next(s for s in saved["standings"] if s["name"] == "branco")
    assert {m["player_id"] for m in branco["members"]} == {ids["tico"], ids["joão"]}


def test_unknown_players_are_refused_unless_they_may_be_created(api, group):
    api.player(group, "tico")
    with pytest.raises(NamedMatchdayError) as refused:
        record(group, two_teams(), create_missing_players=False)
    assert refused.value.code == "unknown_players"
    assert refused.value.details == ["bento", "tuca", "paulo"]
    assert list(roster(api, group)) == ["tico"]

    _, created, _ = record(group, two_teams())
    assert created == ["bento", "tuca", "paulo"]
    assert sorted(roster(api, group)) == ["bento", "paulo", "tico", "tuca"]


@pytest.mark.parametrize(
    ("change", "team"),
    [
        ({"home": "verde"}, "verde"),
        ({"lineup_changes": [{"team": "vermelho", "player": "tico", "kind": "out"}]}, "vermelho"),
    ],
)
def test_a_team_the_day_does_not_have_is_an_error(api, group, change, team):
    with pytest.raises(NamedMatchdayError) as refused:
        record(group, two_teams(**change))
    assert refused.value.code == "unknown_team"
    assert f"“{team}”" in refused.value.message
    assert api.get(f"/api/groups/{group}/players").json() == []

    shown = preview(group, two_teams(**change))
    assert not shown.ok
    assert [(i.severity, i.code) for i in shown.issues] == [("error", "unknown_team")]


def test_two_teams_with_the_same_name_are_an_error(api, group):
    day = two_teams()
    day["teams"][1]["name"] = "Brânco"
    with pytest.raises(NamedMatchdayError) as refused:
        record(group, day)
    assert refused.value.code == "duplicate_team"
    assert api.get(f"/api/groups/{group}/matchdays").json() == []


def test_a_new_player_close_to_an_existing_one_is_a_warning(api, group):
    for name in ("tico", "bento", "tuca"):
        api.player(group, name)
    day = two_teams()
    day["teams"][0]["players"] = ["tico", "bentto"]

    _, created, warnings = record(group, day)

    assert created == ["bentto", "paulo"]
    assert [(w.code, w.message) for w in warnings] == [
        ("similar_player", "“bentto” is not in the group yet. Did you mean “bento”?"),
    ]


@pytest.mark.parametrize(
    ("score", "goals", "code"),
    [
        ((2, 0), [{"player": "tico"}], "goal_count_mismatch"),
        ((1, 1), [{"player": "tico"}, {"player": "bento"}], "goal_side_mismatch"),
        ((1, 1), [{"player": "tico"}, {"player": "tuca", "own_goal": True}], "goal_side_mismatch"),
        ((1, 1), [{"player": "tico"}, {"player": "bento", "own_goal": True}], None),
        ((0, 1), [{"player": "tico", "own_goal": True}], None),
    ],
)
def test_goals_that_do_not_add_up_to_the_score_are_a_warning(api, group, score, goals, code):
    home_score, away_score = score
    day = two_teams(goals, home_score=home_score, away_score=away_score)

    matchday_id, _, warnings = record(group, day)

    assert [w.code for w in warnings] == ([code] if code else [])
    saved = api.get(f"/api/groups/{group}/matchdays/{matchday_id}").json()
    assert len(saved["matches"][0]["goals"]) == len(goals)


def test_a_group_without_scorers_is_not_warned_about_a_match_without_goals(api, group):
    api.patch(f"/api/groups/{group}", json={"track_scorers": False})
    _, _, warnings = record(group, two_teams([]))
    assert warnings == []

    api.patch(f"/api/groups/{group}", json={"track_scorers": True})
    _, _, warnings = record(group, {**two_teams([]), "date": "2026-09-23"})
    assert [w.code for w in warnings] == ["goal_count_mismatch"]


def test_a_new_venue_is_created_and_a_known_one_is_reused(api, group):
    known = api.venue(group, "Campo do Zé")
    first, _, _ = record(group, {**two_teams(), "venue": "CAMPO DO ZE"})
    second, _, _ = record(group, {**two_teams(), "date": "2026-09-23", "venue": "Society Nova"})

    venues = {v["name"]: v["id"] for v in api.get(f"/api/groups/{group}/venues").json()}
    assert sorted(venues) == ["Campo do Zé", "Society Nova"]
    day = api.get(f"/api/groups/{group}/matchdays/{first}").json()
    assert day["venue_id"] == known
    assert api.get(f"/api/groups/{group}/matchdays/{second}").json()["venue_name"] == "Society Nova"


def test_the_form_rules_refuse_a_day_through_the_same_errors(api, group):
    day = two_teams([{"player": "tico", "assist": "tuca"}])
    with pytest.raises(HTTPException) as refused:
        record(group, day)
    assert refused.value.detail["code"] == "assist_other_team"
    assert api.get(f"/api/groups/{group}/players").json() == []


def test_a_preview_rolls_everything_back(api, group):
    api.player(group, "tico")
    day = {**two_teams(), "venue": "Society Nova", "mvp": "Tico", "notes": "  frio  "}

    shown = preview(group, day)

    assert shown.ok, shown.issues
    assert shown.new_players == ["bento", "tuca", "paulo"]
    assert shown.day.mvp == "tico"
    assert shown.card.venue_name == "Society Nova"
    assert shown.card.notes == "frio"
    assert shown.card.mvp_name == "tico"
    assert [(row.name, row.points) for row in shown.card.standings] == [("branco", 3), ("azul", 0)]
    assert list(roster(api, group)) == ["tico"]
    assert api.get(f"/api/groups/{group}/venues").json() == []
    assert api.get(f"/api/groups/{group}/matchdays").json() == []


def test_a_preview_of_a_taken_date_says_the_day_exists(api, group):
    record(group, two_teams())

    shown = preview(group, {**two_teams(), "notes": "de novo"})

    assert not shown.ok
    assert shown.already_exists
    assert [(i.code, i.message) for i in shown.issues] == [
        ("matchday_exists", "The group already has a matchday on 2026-09-16."),
    ]
    assert shown.card is None
    assert len(api.get(f"/api/groups/{group}/matchdays").json()) == 1
