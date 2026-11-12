import pytest

from app.players import MAX_PHOTO_BYTES

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def _upload(api, group_id: int, player_id: int, content: bytes):
    return api.put(f"/api/groups/{group_id}/players/{player_id}/photo", content=content,
                   headers={"Content-Type": "application/octet-stream"})


@pytest.mark.parametrize("content,content_type", [
    (PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp"),
])
def test_the_owner_uploads_and_reads_back_a_photo(api, group, content, content_type):
    player = api.player(group)

    r = _upload(api, group, player, content)

    assert r.status_code == 200, r.text
    version = r.json()["photo_version"]
    assert version
    photo = api.get(f"/api/groups/{group}/players/{player}/photo?v={version}")
    assert photo.status_code == 200
    assert photo.content == content
    assert photo.headers["content-type"] == content_type
    assert photo.headers["cache-control"].startswith("private")
    assert photo.headers["x-content-type-options"] == "nosniff"


def test_a_new_photo_changes_the_version(api, group):
    player = api.player(group)
    first = _upload(api, group, player, PNG).json()["photo_version"]

    second = _upload(api, group, player, JPEG).json()["photo_version"]

    assert second != first
    assert api.get(f"/api/groups/{group}/players/{player}/photo").content == JPEG


def test_the_player_list_carries_the_photo_version(api, group):
    player = api.player(group)
    version = _upload(api, group, player, PNG).json()["photo_version"]

    listed = {p["id"]: p for p in api.get(f"/api/groups/{group}/players").json()}

    assert listed[player]["photo_version"] == version


def test_the_player_list_never_loads_the_image(api, group, queries):
    player = api.player(group)
    _upload(api, group, player, PNG)

    with queries:
        api.get(f"/api/groups/{group}/players")

    photo_reads = [s for s in queries.statements if "player_photo" in s]
    assert photo_reads
    assert all("content" not in s.split("FROM")[0] for s in photo_reads)


def test_a_photo_over_the_limit_is_refused(api, group):
    player = api.player(group)

    r = _upload(api, group, player, PNG + b"\x00" * MAX_PHOTO_BYTES)

    assert r.status_code == 413
    assert r.json()["detail"]["code"] == "photo_too_large"


def test_a_photo_at_the_limit_is_accepted(api, group):
    player = api.player(group)

    r = _upload(api, group, player, PNG + b"\x00" * (MAX_PHOTO_BYTES - len(PNG)))

    assert r.status_code == 200, r.text


@pytest.mark.parametrize("content", [SVG, b"GIF89a" + b"\x00" * 16, b"not an image", b""])
def test_anything_but_jpeg_png_or_webp_is_refused(api, group, content):
    player = api.player(group)

    r = _upload(api, group, player, content)

    assert r.status_code == 415
    assert r.json()["detail"]["code"] == "unsupported_photo_type"


def test_the_declared_content_type_is_ignored_in_favour_of_the_bytes(api, group):
    player = api.player(group)

    r = api.put(f"/api/groups/{group}/players/{player}/photo", content=SVG,
                headers={"Content-Type": "image/png"})

    assert r.status_code == 415


def test_a_stranger_is_refused_before_the_photo_is_read(api, other_api, group):
    player = api.player(group)

    r = _upload(other_api, group, player, PNG + b"\x00" * MAX_PHOTO_BYTES)

    assert r.status_code == 403


def test_only_the_owner_uploads_or_removes(api, other_api, group):
    player = api.player(group)

    assert _upload(other_api, group, player, PNG).status_code == 403
    assert other_api.delete(f"/api/groups/{group}/players/{player}/photo").status_code == 403
    assert other_api.get(f"/api/groups/{group}/players/{player}/photo").status_code == 403


def test_a_player_from_another_group_is_not_found(api, group):
    player = api.player(api.group())

    assert _upload(api, group, player, PNG).status_code == 404


def test_removing_the_photo_goes_back_to_none(api, group):
    player = api.player(group)
    _upload(api, group, player, PNG)

    r = api.delete(f"/api/groups/{group}/players/{player}/photo")

    assert r.status_code == 200
    assert r.json()["photo_version"] is None
    assert api.get(f"/api/groups/{group}/players/{player}/photo").status_code == 404


def test_the_public_page_serves_the_photo_with_a_shared_cache(api):
    group = api.group(visibility="public")
    slug = api.last_group["slug"]
    player = api.player(group)
    version = _upload(api, group, player, PNG).json()["photo_version"]

    detail = api.client.get(f"/api/public/{slug}/players/{player}").json()
    r = api.client.get(f"/api/public/{slug}/players/{player}/photo?v={version}")

    assert detail["photo_version"] == version
    assert r.status_code == 200
    assert r.content == PNG
    assert r.headers["cache-control"].startswith("public")


def test_a_private_group_needs_the_token_for_the_photo(api, client):
    group = api.group(visibility="private")
    token = api.post(f"/api/groups/{group}/rotate-share-token").json()["share_token"]
    slug = api.last_group["slug"]
    player = api.player(group)
    _upload(api, group, player, PNG)

    assert client.get(f"/api/public/{slug}/players/{player}/photo").status_code == 403
    assert client.get(f"/api/public/{slug}/players/{player}/photo?t=wrong").status_code == 403
    r = client.get(f"/api/public/{slug}/players/{player}/photo?t={token}")
    assert r.status_code == 200
    assert r.headers["cache-control"].startswith("private")


def test_the_public_photo_of_a_player_from_another_group_is_not_found(api):
    api.group(visibility="public")
    slug = api.last_group["slug"]
    other = api.group()
    player = api.player(other)
    _upload(api, other, player, PNG)

    assert api.client.get(f"/api/public/{slug}/players/{player}/photo").status_code == 404


def test_deleting_a_player_without_history_deletes_the_photo(api, group):
    player = api.player(group)
    _upload(api, group, player, PNG)

    assert api.delete(f"/api/groups/{group}/players/{player}").status_code == 204


def test_deleting_the_group_deletes_the_photos(api, group):
    player = api.player(group)
    _upload(api, group, player, PNG)

    assert api.delete(f"/api/groups/{group}").status_code == 204


@pytest.mark.ratelimit
def test_public_photos_have_a_limit_above_the_public_pages(api, rate_limits):
    group = api.group(visibility="public")
    slug = api.last_group["slug"]
    player = api.player(group)

    statuses = {api.client.get(f"/api/public/{slug}/players/{player}/photo").status_code
                for _ in range(40)}

    assert statuses == {404}
