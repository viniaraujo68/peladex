from datetime import date

import pytest
from sqlmodel import Session, select

from app import models
from app.db import engine


@pytest.fixture
def season(api):
    group = api.group(visibility="public")
    ana, bia, caio = (api.player(group, name) for name in ("ana", "bia", "caio"))
    field, court = api.venue(group, "campo"), api.venue(group, "quadra")

    def day(played_on, home, away, venue, matches=1, goals=None):
        api.matchday(
            group,
            played_on,
            [{"name": "BRANCO", "player_ids": home}, {"name": "AZUL", "player_ids": away}],
            [
                {
                    "home_team_index": 0,
                    "away_team_index": 1,
                    "home_score": 1,
                    "away_score": 0,
                    "goals": [{"player_id": home[0]}] if goals is None else goals,
                }
                for _ in range(matches)
            ],
            venue_id=venue,
        )

    day("2026-09-01", [ana], [bia], field, matches=2)
    day("2026-09-08", [ana], [bia], field)
    day("2026-09-09", [ana], [caio], court, matches=2)
    day("2026-09-15", [ana, caio], [bia], court, matches=2, goals=[])
    day("2026-09-22", [bia], [caio], field, matches=2)
    with Session(engine) as db:
        second = db.exec(
            select(models.Matchday).where(
                models.Matchday.group_id == group,
                models.Matchday.date == date(2026, 9, 9),
            )
        ).one()
        second.date = date(2026, 9, 8)
        db.commit()
    return {"group": group, "ana": ana, "bia": bia, "caio": caio, "field": field, "court": court}


def page(api, season, **params):
    return api.get(f"/api/groups/{season['group']}/matchdays", params=params).json()


def dates(body):
    return [day["date"] for day in body["items"]]


def test_pages_walk_from_the_newest_day_to_the_oldest(api, season):
    first = page(api, season, limit=2)
    assert dates(first) == ["2026-09-22", "2026-09-15"]
    assert first["next_before"] == "2026-09-15"

    second = page(api, season, limit=2, before=first["next_before"])
    assert dates(second) == ["2026-09-08", "2026-09-08"]

    last = page(api, season, limit=2, before=second["next_before"])
    assert dates(last) == ["2026-09-01"]
    assert last["next_before"] is None


def test_a_page_never_splits_two_days_of_the_same_date(api, season):
    first = page(api, season, limit=3)
    assert dates(first) == ["2026-09-22", "2026-09-15", "2026-09-08", "2026-09-08"]
    assert dates(page(api, season, limit=3, before=first["next_before"])) == ["2026-09-01"]


def test_filters_narrow_the_pages_and_the_counts_say_how_much(api, season):
    with_ana = page(api, season, player_id=season["ana"], limit=2)
    assert (with_ana["total"], with_ana["matching"]) == (5, 4)
    assert dates(with_ana) == ["2026-09-15", "2026-09-08", "2026-09-08"]
    rest = page(api, season, player_id=season["ana"], limit=2, before=with_ana["next_before"])
    assert dates(rest) == ["2026-09-01"]

    together = page(api, season, player_id=[season["ana"], season["caio"]])
    assert dates(together) == ["2026-09-15", "2026-09-08"]

    narrowed = page(
        api,
        season,
        player_id=season["ana"],
        venue_id=season["court"],
        date_from="2026-09-10",
        matchday_type="winner_stays_on",
    )
    assert dates(narrowed) == ["2026-09-15"]
    assert narrowed["matching"] == 1

    single = page(api, season, matchday_type="single")
    assert dates(single) == ["2026-09-08"]
    assert single["mixed_types"] is True


def test_the_mismatch_count_covers_every_day_whatever_the_filters(api, season):
    assert page(api, season, venue_id=season["field"], limit=1)["mismatch_count"] == 1


def test_the_public_group_carries_the_first_page_of_its_filters(api, client, season):
    slug = api.last_group["slug"]
    body = client.get(f"/api/public/{slug}", params={"player_id": season["caio"], "limit": 2}).json()
    assert dates(body["matchdays"]) == ["2026-09-22", "2026-09-15"]
    assert body["matchdays"]["matching"] == 3
    assert [player["name"] for player in body["players"]] == ["ana", "bia", "caio"]

    older = client.get(
        f"/api/public/{slug}/matchdays",
        params={"player_id": season["caio"], "before": body["matchdays"]["next_before"]},
    ).json()
    assert dates(older) == ["2026-09-08"]
