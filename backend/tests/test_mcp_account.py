import time
from datetime import timedelta

import pytest
from sqlmodel import Session as DBSession

from app import models, oauth
from app.mcp_server import account
from app.db import engine
from tests.conftest import CLAUDE_CALLBACK, PASSWORD, PELADA_TEXT, OAuthFlow, mcp_as

NEXT_DAY_TEXT = "2026-09-23\nBRANCO: tico, bento\nAZUL: tuca, novato\nBRANCO 1x0 AZUL: tico\n"


def test_the_mcp_endpoint_points_an_anonymous_client_to_the_oauth_metadata(running_app):
    r = running_app.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401
    assert "/.well-known/oauth-protected-resource/mcp" in r.headers["www-authenticate"]

    resource = running_app.get("/.well-known/oauth-protected-resource/mcp").json()
    server = running_app.get("/.well-known/oauth-authorization-server").json()
    assert resource["authorization_servers"] == [server["issuer"]]
    assert server["registration_endpoint"].endswith("/mcp/register")


def test_the_whole_flow_ends_in_a_token_that_sees_only_its_own_account(
        running_app, api, other_api, oauth_flow):
    api.group(name="Pelada do Flow")
    other_api.group()
    tokens = oauth_flow.tokens(api)
    groups = mcp_as(running_app, tokens["access_token"]).ok("my_groups")["groups"]
    assert [group["name"] for group in groups] == ["Pelada do Flow"]


def test_a_client_cannot_register_a_redirect_outside_the_allowlist(running_app):
    refused = OAuthFlow(running_app, "https://evil.example/callback").registration
    assert refused.status_code == 400
    assert refused.json()["error"] == "invalid_redirect_uri"
    assert OAuthFlow(running_app, "http://localhost:43123/callback").registration.status_code == 201


def test_a_client_asking_for_a_secret_is_registered_as_public(running_app):
    r = running_app.post("/mcp/register", json={
        "client_name": "x", "redirect_uris": [CLAUDE_CALLBACK],
        "token_endpoint_auth_method": "client_secret_post",
    })
    assert r.status_code == 201, r.text
    assert r.json()["token_endpoint_auth_method"] == "none"
    assert not r.json().get("client_secret")


def test_consent_needs_a_session_and_a_request_is_approved_only_once(
        running_app, api, oauth_flow):
    request_id = oauth_flow.request_id()
    assert running_app.post(f"/api/oauth/requests/{request_id}/approve").status_code == 401
    assert api.get(f"/api/oauth/requests/{request_id}").json() == {
        "client_name": "Test Assistant", "redirect_host": "claude.ai"}
    assert api.post(f"/api/oauth/requests/{request_id}/approve").status_code == 200
    assert api.post(f"/api/oauth/requests/{request_id}/approve").status_code == 404


def test_denying_sends_the_client_an_error_and_no_code(api, oauth_flow):
    request_id = oauth_flow.request_id()
    redirect_to = api.post(f"/api/oauth/requests/{request_id}/deny").json()["redirect_to"]
    assert redirect_to.startswith("https://claude.ai/api/mcp/auth_callback?error=access_denied")
    assert api.post(f"/api/oauth/requests/{request_id}/approve").status_code == 404


def test_a_code_is_single_use_and_bound_to_its_verifier(api, oauth_flow):
    code = oauth_flow.code(api)
    form = {"grant_type": "authorization_code", "code": code,
            "redirect_uri": oauth_flow.redirect_uri}
    assert oauth_flow.exchange(**form, code_verifier="wrong" * 10).status_code == 400
    assert oauth_flow.exchange(**form, code_verifier=oauth_flow.verifier).status_code == 200
    assert oauth_flow.exchange(**form, code_verifier=oauth_flow.verifier).status_code == 400


def test_refreshing_rotates_both_tokens(running_app, api, oauth_flow):
    first = oauth_flow.tokens(api)
    second = oauth_flow.refresh(first)
    assert second.status_code == 200
    assert mcp_as(running_app, second.json()["access_token"]).ok("my_groups") == {"groups": []}
    assert mcp_as(running_app, first["access_token"]).request("tools/list").status_code == 401

    assert oauth_flow.refresh(first).status_code == 400
    assert oauth_flow.refresh(second.json()).status_code == 200


def test_a_refresh_token_replayed_after_the_grace_period_ends_the_connection(
        running_app, api, oauth_flow, monkeypatch):
    monkeypatch.setattr(oauth, "REUSE_GRACE", timedelta(0))
    first = oauth_flow.tokens(api)
    second = oauth_flow.refresh(first).json()
    assert oauth_flow.refresh(first).status_code == 400
    assert mcp_as(running_app, second["access_token"]).request("tools/list").status_code == 401
    assert oauth_flow.refresh(second).status_code == 400
    assert api.get("/api/oauth/grants").json() == []


def test_changing_the_password_kills_a_code_approved_but_not_yet_exchanged(api, oauth_flow):
    code = oauth_flow.code(api)
    body = {"current_password": PASSWORD, "new_password": "outra-senha"}
    assert api.post("/api/auth/change-password", json=body).status_code == 204
    exchanged = oauth_flow.exchange(grant_type="authorization_code", code=code,
                                    redirect_uri=oauth_flow.redirect_uri,
                                    code_verifier=oauth_flow.verifier)
    assert exchanged.status_code == 400


@pytest.mark.parametrize("revoke", ["grant", "password", "logout_all"])
def test_revoking_access_kills_the_token(running_app, api, oauth_flow, revoke):
    client = mcp_as(running_app, oauth_flow.tokens(api)["access_token"])
    grants = api.get("/api/oauth/grants").json()
    assert [grant["client_name"] for grant in grants] == ["Test Assistant"]
    if revoke == "grant":
        assert api.delete(f"/api/oauth/grants/{grants[0]['id']}").status_code == 204
    elif revoke == "password":
        body = {"current_password": PASSWORD, "new_password": "outra-senha"}
        assert api.post("/api/auth/change-password", json=body).status_code == 204
    else:
        assert api.post("/api/auth/logout-all").status_code == 204
    assert client.request("tools/list").status_code == 401


def test_a_public_client_revokes_its_own_token_and_no_one_elses(running_app, api, other_api):
    owner, stranger = OAuthFlow(running_app), OAuthFlow(running_app)
    stranger.tokens(other_api)
    tokens = owner.tokens(api)
    client = mcp_as(running_app, tokens["access_token"])

    foreign = running_app.post(
        "/mcp/revoke",
        data={
            "token": tokens["access_token"],
            "client_id": stranger.client_id,
        },
    )
    assert foreign.status_code == 200
    assert client.request("tools/list").status_code == 200

    own = running_app.post(
        "/mcp/revoke",
        data={
            "token": tokens["refresh_token"],
            "client_id": owner.client_id,
        },
    )
    assert own.status_code == 200
    assert client.request("tools/list").status_code == 401


def test_nobody_revokes_someone_elses_grant(running_app, api, other_api, oauth_flow):
    client = mcp_as(running_app, oauth_flow.tokens(api)["access_token"])
    grant_id = api.get("/api/oauth/grants").json()[0]["id"]
    other_api.delete(f"/api/oauth/grants/{grant_id}")
    assert client.ok("my_groups") == {"groups": []}


def test_reads_reach_own_groups_by_name_and_other_groups_only_like_the_public_server(
        api, other_api, mcp_account):
    api.group(name="Pelada Própria")
    other_api.group()
    theirs = other_api.last_group
    assert mcp_account.ok("group_summary", group="pelada propria")["name"] == "Pelada Própria"
    assert "private" in mcp_account.error("group_summary", group=theirs["slug"])
    other_api.patch(f"/api/groups/{theirs['id']}", json={"visibility": "public"})
    assert mcp_account.ok("group_summary", group=theirs["slug"])["name"] == theirs["name"]


def test_a_day_is_previewed_then_committed_and_never_replaced(api, mcp_account):
    api.group()
    group = api.last_group
    assert api.import_text(group["id"], PELADA_TEXT).status_code == 200

    preview = mcp_account.ok("preview_matchday", group=group["slug"], text=NEXT_DAY_TEXT)
    assert (preview["ok"], preview["new_players"]) == (True, ["novato"])
    assert preview["matchdays"][0]["table"][0] == {
        "name": "branco", "points": 3, "played": 1, "wins": 1, "draws": 0, "losses": 0}
    assert len(api.get(f"/api/groups/{group['id']}/matchdays").json()) == 1

    commit = {"group": group["slug"], "text": NEXT_DAY_TEXT, "preview_token": preview["preview_token"]}
    refused = mcp_account.error("commit_matchday", **commit)
    assert "novato" in refused

    saved = mcp_account.ok("commit_matchday", **commit, create_missing_players=True)
    assert saved["saved_days"] == ["2026-09-23"]
    assert saved["created_players"] == ["novato"]

    again = mcp_account.error("commit_matchday", **commit)
    assert "2026-09-23" in again
    assert len(api.get(f"/api/groups/{group['id']}/matchdays").json()) == 2


def test_writes_are_refused_on_a_group_the_account_does_not_own(other_api, mcp_account):
    other_api.group(visibility="public")
    theirs = other_api.last_group
    for tool, arguments in [
        ("preview_matchday", {"text": NEXT_DAY_TEXT}),
        ("commit_matchday", {"text": NEXT_DAY_TEXT, "preview_token": "1.x"}),
        ("set_player_positions", {"name": "tico", "positions": ["forward"]}),
    ]:
        assert "does not own" in mcp_account.error(tool, group=theirs["slug"], **arguments)
    assert other_api.get(f"/api/groups/{theirs['id']}/matchdays").json() == []


def test_positions_are_replaced_and_show_up_in_the_ranking(api, mcp_account):
    api.group()
    group = api.last_group
    assert api.import_text(group["id"], PELADA_TEXT).status_code == 200
    mcp_account.ok("set_player_positions", group=group["slug"], name="tico",
                   positions=["forward", "left_winger"])
    mcp_account.ok("set_player_positions", group=group["slug"], name="tico",
                   positions=["goalkeeper"])
    assert "'goalkeeper', 'left_back'" in mcp_account.error(
        "set_player_positions",
        group=group["slug"],
        name="tico",
        positions=["striker"],
    )
    assert "tonho" in mcp_account.error(
        "set_player_positions", group=group["slug"], name="ton", positions=["forward"])
    rows = mcp_account.ok("ranking", group=group["slug"], limit=50)["players"]
    assert next(row for row in rows if row["name"] == "tico")["positions"] == ["goalkeeper"]


def test_a_commit_needs_a_recent_preview_of_the_same_text_and_group(api, mcp_account):
    first = api.group()
    api.import_text(first, PELADA_TEXT)
    slug = api.last_group["slug"]
    api.group()
    api.import_text(api.last_group["id"], PELADA_TEXT)
    other_slug = api.last_group["slug"]
    token = mcp_account.ok("preview_matchday", group=slug, text=NEXT_DAY_TEXT)["preview_token"]
    commit = {"preview_token": token, "create_missing_players": True}

    edited = NEXT_DAY_TEXT.replace("1x0", "2x0")
    assert "preview_token" in mcp_account.error("commit_matchday", group=slug, text=edited, **commit)
    assert "preview_token" in mcp_account.error(
        "commit_matchday",
        group=other_slug,
        text=NEXT_DAY_TEXT,
        **commit,
    )
    issued = int(time.time()) - account.PREVIEW_TTL_SECONDS - 1
    with DBSession(engine) as db:
        user = db.get(models.User, api.user_id)
        expired = account.issue_preview_token(user, first, NEXT_DAY_TEXT, issued)
    assert "preview_token" in mcp_account.error(
        "commit_matchday",
        group=slug,
        text=NEXT_DAY_TEXT,
        **{**commit, "preview_token": expired},
    )
    assert len(api.get(f"/api/groups/{first}/matchdays").json()) == 1


@pytest.mark.parametrize("token", ["².abc", "{now}.é"])
def test_a_malformed_preview_token_asks_for_a_preview(api, mcp_account, token):
    api.group()
    error = mcp_account.error(
        "commit_matchday",
        group=api.last_group["slug"],
        text=NEXT_DAY_TEXT,
        preview_token=token.format(now=int(time.time())),
    )
    assert "preview_token" in error


def test_a_name_shared_by_two_own_groups_asks_for_the_slug(api, mcp_account):
    api.group(name="Quinta")
    first = api.last_group["slug"]
    second = api.group(name="Quinta antiga")
    with DBSession(engine) as db:
        db.get(models.Group, second).name = "quinta"
        db.commit()
    message = mcp_account.error("preview_matchday", group="Quinta", text=NEXT_DAY_TEXT)
    assert first in message and api.last_group["slug"] in message
    assert mcp_account.ok("group_summary", group=first)["slug"] == first


def test_an_own_group_name_that_is_the_slug_of_another_public_group_asks_which(
    api,
    other_api,
    mcp_account,
):
    other_api.group(visibility="public")
    theirs = other_api.last_group["slug"]
    api.group(name=theirs)
    ours = api.last_group["slug"]
    message = mcp_account.error("group_summary", group=theirs)
    assert ours in message and theirs in message
    assert mcp_account.ok("group_summary", group=ours)["slug"] == ours
    link = f"https://peladex.example/g/{theirs}"
    assert mcp_account.ok("group_summary", group=link)["slug"] == theirs


@pytest.mark.ratelimit
def test_the_account_server_limits_each_account(api, mcp_account, rate_limits):
    outcomes = [mcp_account.call("my_groups")[0] for _ in range(62)]
    assert outcomes[:60] == [False] * 60
    assert outcomes[60:] == [True, True]
