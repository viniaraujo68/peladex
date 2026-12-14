import pytest

from tests.conftest import PELADA_TEXT, unique


@pytest.fixture
def foreign_group(other_api):
    return other_api.group()


OWNER_ONLY = [
    ("get", "/api/groups/{gid}"),
    ("patch", "/api/groups/{gid}"),
    ("delete", "/api/groups/{gid}"),
    ("get", "/api/groups/{gid}/players"),
    ("post", "/api/groups/{gid}/players"),
    ("get", "/api/groups/{gid}/positions"),
    ("get", "/api/groups/{gid}/venues"),
    ("get", "/api/groups/{gid}/matchdays"),
    ("post", "/api/groups/{gid}/matchdays"),
    ("get", "/api/groups/{gid}/stats"),
    ("get", "/api/groups/{gid}/evolution"),
    ("post", "/api/groups/{gid}/import/preview"),
    ("post", "/api/groups/{gid}/import"),
]


def _call(http, method: str, url: str):
    body = {} if method in ("post", "put", "patch") else None
    return http.request(method.upper(), url, json=body)


@pytest.mark.parametrize("method,path", OWNER_ONLY)
def test_another_user_cannot_touch_the_group(api, foreign_group, method, path):
    response = _call(api.client, method, path.format(gid=foreign_group))
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "group_not_found"


@pytest.mark.parametrize("method,path", OWNER_ONLY)
def test_an_anonymous_visitor_cannot_touch_the_group(client, foreign_group, method, path):
    response = _call(client, method, path.format(gid=foreign_group))
    assert response.status_code == 401


def test_a_private_group_needs_its_share_token(api, client):
    gid = api.group(visibility="private")
    slug = api.last_group["slug"]
    assert client.get(f"/api/public/{slug}").json()["detail"]["code"] == "group_unavailable"

    token = api.post(f"/api/groups/{gid}/rotate-share-token").json()["share_token"]
    assert client.get(f"/api/public/{slug}?t={token}").status_code == 200
    assert client.get(f"/api/public/{slug}?t=wrong").status_code == 404


def test_a_public_group_is_readable_by_anyone(api, client):
    gid = api.group(visibility="public")
    slug = api.last_group["slug"]
    api.import_text(gid, PELADA_TEXT)

    body = client.get(f"/api/public/{slug}").json()
    assert body["stats"]["total_matchdays"] == 1
    assert len(body["matchdays"]) == 1
    assert body["matchdays"][0]["mvp_name"] == "tico"

    player_id = body["stats"]["ranking"][0]["player_id"]
    detail = client.get(f"/api/public/{slug}/players/{player_id}")
    assert detail.status_code == 200
    assert detail.json()["summary"]["matchdays"] == 1


def test_a_missing_slug_is_a_404(client):
    assert client.get("/api/public/nao-existe").status_code == 404


def test_renaming_a_group_moves_its_public_link(api, client):
    gid = api.group(visibility="public")
    old = api.last_group["slug"]
    name = unique("Pelada Nova ")
    renamed = api.patch(f"/api/groups/{gid}", json={"name": name}).json()
    assert renamed["slug"] == name.lower().replace(" ", "-")
    assert client.get(f"/api/public/{renamed['slug']}").status_code == 200
    assert client.get(f"/api/public/{old}").status_code == 404


def test_a_slug_drops_accents_and_punctuation(api):
    name = unique("Ação & Zé ")
    api.group(name)
    assert api.last_group["slug"] == "acao-ze-" + name.rsplit(" ", 1)[1]


def test_a_rename_that_keeps_the_slug_keeps_it(api):
    gid = api.group()
    slug = api.last_group["slug"]
    renamed = api.patch(f"/api/groups/{gid}", json={"name": api.last_group["name"].upper()})
    assert renamed.json()["slug"] == slug


def test_a_rename_into_a_taken_slug_gets_a_suffix(api, other_api):
    other_api.group()
    taken = other_api.last_group
    gid = api.group()
    renamed = api.patch(f"/api/groups/{gid}", json={"name": taken["name"]}).json()
    assert renamed["slug"] == f"{taken['slug']}-2"


def test_an_id_beyond_the_database_integer_is_a_validation_error(api, group):
    slug = api.last_group["slug"]
    huge = 2**64
    player = api.player(group)

    public = api.client.get(f"/api/public/{slug}/players/{huge}")
    created = api.post(
        f"/api/groups/{group}/matchdays",
        json={
            "date": "2026-09-16",
            "mvp_player_id": huge,
            "teams": [{"name": "a", "player_ids": [player]}],
        },
    )

    assert public.status_code == 422
    assert public.json()["detail"]["fields"] == ["path.player_id"]
    assert created.status_code == 422
    assert created.json()["detail"]["fields"] == ["body.mvp_player_id"]


def test_the_stats_endpoint_matches_the_full_public_page_for_a_period(api, client):
    gid = api.group(visibility="public")
    slug = api.last_group["slug"]
    api.import_text(gid, PELADA_TEXT)
    query = "?date_from=2026-09-01&matchday_type=all"

    full = client.get(f"/api/public/{slug}{query}").json()
    light = client.get(f"/api/public/{slug}/stats{query}")

    assert light.json() == {"stats": full["stats"], "evolution": full["evolution"]}


def test_a_combo_with_a_player_from_outside_the_group_is_not_found(api, client):
    gid = api.group(visibility="public")
    player = api.player(gid)
    body = {"together": [player], "against": [player + 10_000]}
    r = client.post(f"/api/public/{api.last_group['slug']}/combo", json=body)
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "player_not_found"
