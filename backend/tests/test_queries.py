import re
from datetime import date, timedelta

from sqlmodel import Session

from app import models, named_matchday
from app.db import engine


START = date(2026, 1, 8)


def _day(week: int) -> dict:
    return {
        "date": (START + timedelta(weeks=week)).isoformat(),
        "teams": [
            {"name": "branco", "players": ["ana", "bia"]},
            {"name": "azul", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 0,
                "goals": [{"player": "ana"}],
            },
            {
                "home": "azul",
                "away": "branco",
                "home_score": 2,
                "away_score": 1,
                "goals": [{"player": "caio"}, {"player": "davi"}, {"player": "bia"}],
            },
        ],
    }


def _seed(api, group, days: int) -> None:
    api.record_days(group, [_day(week) for week in range(days)])


def test_listing_matchdays_does_not_scale_its_query_count(api, queries):
    group = api.group()
    _seed(api, group, 2)
    with queries as q:
        api.get(f"/api/groups/{group}/matchdays")
    small = q.count

    bigger = api.group()
    _seed(api, bigger, 8)
    with queries as q:
        api.get(f"/api/groups/{bigger}/matchdays")
    assert q.count == small


def test_stats_do_not_scale_their_query_count(api, queries):
    group = api.group()
    _seed(api, group, 2)
    with queries as q:
        api.get(f"/api/groups/{group}/stats")
    small = q.count

    bigger = api.group()
    _seed(api, bigger, 8)
    with queries as q:
        api.get(f"/api/groups/{bigger}/stats")
    assert q.count == small


def test_listing_groups_does_not_scale_its_query_count(api, queries):
    api.group()
    with queries as q:
        api.get("/api/groups")
    one = q.count

    for _ in range(5):
        api.group()
    with queries as q:
        api.get("/api/groups")
    assert q.count == one


def _matchday_reads(statements: list[str]) -> int:
    return sum(1 for statement in statements if re.search(r"\bFROM matchday\b", statement))


def _preview_next_day(group_id: int, week: int) -> None:
    with Session(engine) as db:
        out = named_matchday.preview(
            db,
            db.get(models.Group, group_id),
            named_matchday.NamedMatchday.model_validate(_day(week)),
        )
    assert out.ok, out.issues


def test_previewing_a_day_does_not_scale_its_query_count_with_the_history(api, queries):
    group = api.group()
    _seed(api, group, 2)
    with queries as q:
        _preview_next_day(group, 2)
    small = q.count

    bigger = api.group()
    _seed(api, bigger, 6)
    with queries as q:
        _preview_next_day(bigger, 6)
    assert q.count == small


def test_recording_a_day_looks_matchdays_up_a_fixed_number_of_times(api, queries):
    group = api.group()
    _seed(api, group, 2)
    with queries as q:
        api.record_day(group, _day(2))
    small = _matchday_reads(q.statements)

    bigger = api.group()
    _seed(api, bigger, 6)
    with queries as q:
        api.record_day(bigger, _day(6))
    assert _matchday_reads(q.statements) == small
