import pytest

TWO_ROTATION_DAYS_THEN_A_SINGLE_GAME = [
    {
        "date": "2026-09-03",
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
            {"home": "azul", "away": "branco", "home_score": 0, "away_score": 0},
        ],
    },
    {
        "date": "2026-09-10",
        "teams": [
            {"name": "branco", "players": ["ana", "caio"]},
            {"name": "azul", "players": ["bia", "davi"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "branco",
                "home_score": 2,
                "away_score": 0,
                "goals": [{"player": "bia"}, {"player": "davi"}],
            },
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1,
                "away_score": 1,
                "goals": [{"player": "ana"}, {"player": "davi"}],
            },
        ],
    },
    {
        "date": "2026-10-14",
        "teams": [
            {"name": "azul", "players": ["ana", "bia", "zeca"]},
            {"name": "vermelho", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "vermelho",
                "home_score": 4,
                "away_score": 2,
                "goals": [
                    {"player": "ana"},
                    {"player": "ana"},
                    {"player": "ana"},
                    {"player": "zeca"},
                    {"player": "caio"},
                    {"player": "davi"},
                ],
            },
        ],
        "mvp": "ana",
    },
]

ONLY_SINGLE_GAMES = [
    {
        "date": "2026-10-14",
        "teams": [
            {"name": "azul", "players": ["ana", "bia"]},
            {"name": "vermelho", "players": ["caio", "davi"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "vermelho",
                "home_score": 4,
                "away_score": 2,
                "goals": [
                    {"player": "ana"},
                    {"player": "ana"},
                    {"player": "ana"},
                    {"player": "bia"},
                    {"player": "caio"},
                    {"player": "davi"},
                ],
            },
        ],
    },
    {
        "date": "2026-10-21",
        "teams": [
            {"name": "azul", "players": ["ana", "caio"]},
            {"name": "vermelho", "players": ["bia", "davi"]},
        ],
        "matches": [
            {
                "home": "azul",
                "away": "vermelho",
                "home_score": 1,
                "away_score": 3,
                "goals": [
                    {"player": "ana"},
                    {"player": "bia"},
                    {"player": "bia"},
                    {"player": "davi"},
                ],
            },
        ],
    },
]


@pytest.fixture
def season(api, group) -> int:
    api.record_days(group, TWO_ROTATION_DAYS_THEN_A_SINGLE_GAME)
    return group


def stats(api, group, query=""):
    return api.get(f"/api/groups/{group}/stats{query}").json()


def ranking(api, group, query="") -> dict[str, dict]:
    return {row["name"]: row for row in stats(api, group, query)["ranking"]}


def player_ids(api, group) -> dict[str, int]:
    return {p["name"]: p["id"] for p in api.get(f"/api/groups/{group}/players").json()}


def test_the_winner_stays_on_view_is_the_default_when_there_are_such_matchdays(api, season):
    body = stats(api, season)
    assert body["matchday_types"] == {
        "matchday_type": "winner_stays_on", "winner_stays_on_matchdays": 2, "single_match_matchdays": 1,
    }
    assert body["total_matchdays"] == 2
    ana = {row["name"]: row for row in body["ranking"]}["ana"]
    assert (ana["matchdays"], ana["matches"], ana["goals"], ana["titles"]) == (2, 4, 2, 1)
    assert ana["win_rate"] == pytest.approx(5 / 12)
    assert ana["mvp_count"] == 0
    assert "zeca" not in {row["name"] for row in body["ranking"]}


def test_the_single_game_view_counts_only_single_games(api, season):
    body = stats(api, season, "?matchday_type=single")
    assert body["matchday_types"]["matchday_type"] == "single"
    assert (body["total_matchdays"], body["total_matches"], body["total_goals"]) == (1, 1, 6)
    rows = {row["name"]: row for row in body["ranking"]}
    assert set(rows) == {"ana", "bia", "zeca", "caio", "davi"}
    ana = rows["ana"]
    assert (ana["matches"], ana["wins"], ana["goals"], ana["titles"], ana["mvp_count"]) == (
        1, 1, 3, 1, 1
    )
    assert ana["win_rate"] == 1.0
    assert ana["goal_share"] == pytest.approx(3 / 4)


def test_the_all_view_mixes_every_day(api, season):
    body = stats(api, season, "?matchday_type=all")
    assert body["matchday_types"]["matchday_type"] == "all"
    assert body["total_matchdays"] == 3
    ana = {row["name"]: row for row in body["ranking"]}["ana"]
    assert (ana["matchdays"], ana["matches"], ana["goals"], ana["titles"]) == (3, 5, 5, 2)


def test_a_group_without_winner_stays_on_matchdays_defaults_to_every_matchday(api, group):
    api.record_days(group, ONLY_SINGLE_GAMES)
    body = stats(api, group)
    assert body["matchday_types"] == {
        "matchday_type": "all", "winner_stays_on_matchdays": 0, "single_match_matchdays": 2,
    }
    assert body["total_matchdays"] == 2


def test_the_player_detail_follows_the_day_type(api, season):
    ana = player_ids(api, season)["ana"]
    rotation = api.get(f"/api/groups/{season}/players/{ana}/detail").json()
    assert rotation["matchday_types"]["matchday_type"] == "winner_stays_on"
    assert [row["single_match"] for row in rotation["history"]] == [False, False]

    single = api.get(f"/api/groups/{season}/players/{ana}/detail?matchday_type=single").json()
    assert [row["single_match"] for row in single["history"]] == [True]
    assert single["summary"]["goals"] == 3


def test_evolution_timeline_and_assists_follow_the_day_type(api, season):
    base = f"/api/groups/{season}"
    assert api.get(f"{base}/evolution").json()["dates"] == ["2026-09-03", "2026-09-10"]
    assert api.get(f"{base}/evolution?matchday_type=single").json()["dates"] == ["2026-10-14"]

    timeline = api.get(f"{base}/timeline?matchday_type=all").json()
    assert [point["single_match"] for point in timeline["points"]] == [False, False, True]
    assert len(api.get(f"{base}/timeline").json()["points"]) == 2


def test_pairs_follow_the_day_type(api, season):
    base = f"/api/groups/{season}/pairs?min_matchdays=1"
    rotation = api.get(base).json()
    single = api.get(f"{base}&matchday_type=single").json()
    names = lambda board: {(r["player_a"], r["player_b"]) for r in board["together"]}  # noqa: E731
    assert not any("zeca" in pair for pair in names(rotation))
    assert any("zeca" in pair for pair in names(single))


def test_the_combo_follows_the_day_type(api, season):
    ana = player_ids(api, season)["ana"]
    url = f"/api/groups/{season}/combo"

    def days(**extra):
        return api.post(url, json={"together": [ana], **extra}).json()["matchdays"]

    assert days() == 2
    assert days(matchday_type="single") == 1
    assert days(matchday_type="all") == 3


def test_the_matchday_list_keeps_every_day_and_flags_the_single_game(api, season):
    matchdays = api.get(f"/api/groups/{season}/matchdays").json()["items"]
    flags = {day["date"]: day["single_match"] for day in matchdays}
    assert flags == {"2026-09-03": False, "2026-09-10": False, "2026-10-14": True}


def test_the_public_group_splits_the_stats_and_the_listed_days(api, client):
    group = api.group(visibility="public")
    slug = api.last_group["slug"]
    api.record_days(group, TWO_ROTATION_DAYS_THEN_A_SINGLE_GAME)

    default = client.get(f"/api/public/{slug}").json()
    assert default["stats"]["matchday_types"]["matchday_type"] == "winner_stays_on"
    assert default["stats"]["total_matchdays"] == 2
    assert default["matchdays"]["total"] == 3
    assert default["evolution"]["dates"] == ["2026-09-03", "2026-09-10"]

    single = client.get(f"/api/public/{slug}?matchday_type=single").json()
    assert single["stats"]["total_matchdays"] == 1
    assert (single["matchdays"]["matching"], single["matchdays"]["total"]) == (1, 3)

    ana = {row["name"]: row["player_id"] for row in single["stats"]["ranking"]}["ana"]
    detail = client.get(f"/api/public/{slug}/players/{ana}?matchday_type=single").json()
    assert detail["summary"]["goals"] == 3
    timeline = client.get(f"/api/public/{slug}/timeline?matchday_type=single").json()
    assert len(timeline["points"]) == 1
