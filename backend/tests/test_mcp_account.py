import time
from datetime import timedelta

import pytest
from sqlmodel import Session as DBSession

from app import models, oauth
from app.db import engine
from app.mcp_server import account
from app.named_matchday import NamedMatchday
from tests.conftest import CLAUDE_CALLBACK, PASSWORD, PELADA_DAY, OAuthFlow, mcp_as

NEXT_DAY = {
    "date": "2026-09-23",
    "teams": [
        {"name": "branco", "players": ["tico", "bento"]},
        {"name": "azul", "players": ["tuca", "novato"]},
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
    api.record_day(group["id"], PELADA_DAY)

    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=NEXT_DAY)
    assert (preview["ok"], preview["issues"], preview["new_players"]) == (True, [], ["novato"])
    assert preview["matchday"]["table"][0] == {
        "name": "branco", "points": 3, "played": 1, "wins": 1, "draws": 0, "losses": 0}
    assert api.get(f"/api/groups/{group['id']}/matchdays").json()["total"] == 1

    commit = {
        "group": group["slug"],
        "matchday": NEXT_DAY,
        "preview_token": preview["preview_token"],
    }
    refused = mcp_account.error("commit_matchday", **commit)
    assert "novato" in refused and "create_missing_players" in refused
    assert len(api.get(f"/api/groups/{group['id']}/players").json()) == 21

    saved = mcp_account.ok("commit_matchday", **commit, create_missing_players=True)
    assert saved == {"saved_date": "2026-09-23", "created_players": ["novato"], "warnings": []}

    again = mcp_account.error("commit_matchday", **commit)
    assert "already exists on 2026-09-23" in again
    assert api.get(f"/api/groups/{group['id']}/matchdays").json()["total"] == 2


def test_a_preview_shows_the_whole_day_and_saves_nothing(api, mcp_account):
    api.group()
    group = api.last_group
    api.record_day(group["id"], PELADA_DAY)
    day = {
        "date": "2026-09-30",
        "venue": "Campo Novo",
        "mvp": "Tico",
        "notes": "chuva no segundo tempo",
        "teams": [
            {"name": "Branco", "players": ["TICO", "Bentó", "duda"]},
            {"name": "Azul", "players": ["tuca", "paulo"]},
            {"name": "Verde", "players": ["lelo", "estreante"]},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "AZUL",
                "home_score": 2,
                "away_score": 1,
                "goals": [
                    {"player": "tico", "assist": "bento"},
                    {"player": "tuca", "own_goal": True},
                    {"player": "lelo"},
                ],
                "lineup_changes": [
                    {"team": "azul", "player": "lelo", "kind": "in"},
                    {"team": "branco", "player": "duda", "kind": "out"},
                ],
            },
            {"home": "verde", "away": "branco", "home_score": 0, "away_score": 0},
        ],
    }

    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=day)

    assert preview["ok"], preview["issues"]
    assert preview["new_players"] == ["estreante"]
    assert preview["matchday"] == {
        "date": "2026-09-30",
        "venue": "Campo Novo",
        "mvp": "tico",
        "tracking_level": "scorers",
        "champion": "branco",
        "notes": "chuva no segundo tempo",
        "teams": [
            {"name": "branco", "players": ["tico", "bento", "duda"]},
            {"name": "azul", "players": ["tuca", "paulo"]},
            {"name": "verde", "players": ["lelo", "estreante"]},
        ],
        "matches": [
            {
                "home": "branco",
                "home_score": 2,
                "away_score": 1,
                "away": "azul",
                "goals": [
                    {"player": "tico", "assist": "bento"},
                    {"player": "tuca", "own_goal": True},
                    {"player": "lelo"},
                ],
                "lineup_changes": [
                    {"team": "azul", "player": "lelo", "kind": "in"},
                    {"team": "branco", "player": "duda", "kind": "out"},
                ],
            },
            {"home": "verde", "home_score": 0, "away_score": 0, "away": "branco", "goals": []},
        ],
        "table": [
            {"name": "branco", "points": 4, "played": 2, "wins": 1, "draws": 1, "losses": 0},
            {"name": "verde", "points": 1, "played": 1, "wins": 0, "draws": 1, "losses": 0},
            {"name": "azul", "points": 0, "played": 1, "wins": 0, "draws": 0, "losses": 1},
        ],
    }
    players = [player["name"] for player in api.get(f"/api/groups/{group['id']}/players").json()]
    assert "estreante" not in players and len(players) == 21
    assert api.get(f"/api/groups/{group['id']}/venues").json()[0]["name"] == "Campo do Ze"
    assert len(api.get(f"/api/groups/{group['id']}/venues").json()) == 1
    assert api.get(f"/api/groups/{group['id']}/matchdays").json()["total"] == 1


def test_a_day_that_ends_level_at_the_top_has_no_champion(api, mcp_account):
    api.group()
    group = api.last_group
    level = {**NEXT_DAY, "matches": [{**NEXT_DAY["matches"][0], "home_score": 0, "goals": []}]}

    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=level)

    assert preview["ok"], preview["issues"]
    assert "champion" not in preview["matchday"]


@pytest.mark.parametrize(
    ("change", "goal", "code"),
    [
        ({"team": "branco", "player": "tuca", "kind": "in"}, None, "completer_in_match"),
        (None, {"player": "lelo"}, "scorer_not_playing"),
    ],
)
def test_a_day_the_form_would_refuse_comes_back_as_an_issue(api, mcp_account, change, goal, code):
    api.group()
    group = api.last_group
    day = {
        "date": "2026-09-23",
        "teams": [
            {"name": "branco", "players": ["tico", "bento"]},
            {"name": "azul", "players": ["tuca", "paulo"]},
            {"name": "verde", "players": []},
        ],
        "matches": [
            {
                "home": "branco",
                "away": "azul",
                "home_score": 1 if goal else 0,
                "away_score": 0,
                "goals": [goal] if goal else [],
                "lineup_changes": [change] if change else [],
            },
        ],
    }

    preview = mcp_account.ok("preview_matchday", group=group["slug"], matchday=day)

    assert preview["ok"] is False
    assert "preview_token" not in preview
    assert [(issue["severity"], issue["code"]) for issue in preview["issues"]] == [("error", code)]
    assert preview["matchday"]["table"] == []
    assert api.get(f"/api/groups/{group['id']}/players").json() == []


def test_a_preview_of_a_date_that_already_has_a_day_is_an_error(api, mcp_account):
    api.group()
    group = api.last_group
    api.record_day(group["id"], {**NEXT_DAY, "date": PELADA_DAY["date"]})

    preview = mcp_account.ok(
        "preview_matchday",
        group=group["slug"],
        matchday={**PELADA_DAY, "venue": None},
    )

    assert preview["ok"] is False
    assert preview["matchday"]["already_exists"] is True
    assert [issue["code"] for issue in preview["issues"] if issue["severity"] == "error"] == [
        "matchday_exists",
    ]


def test_writes_are_refused_on_a_group_the_account_does_not_own(other_api, mcp_account):
    other_api.group(visibility="public")
    theirs = other_api.last_group
    for tool, arguments in [
        ("preview_matchday", {"matchday": NEXT_DAY}),
        ("commit_matchday", {"matchday": NEXT_DAY, "preview_token": "1.x"}),
        ("set_player_positions", {"name": "tico", "positions": ["forward"]}),
    ]:
        assert "does not own" in mcp_account.error(tool, group=theirs["slug"], **arguments)
    assert other_api.get(f"/api/groups/{theirs['id']}/matchdays").json()["total"] == 0


def test_positions_are_replaced_and_show_up_in_the_ranking(api, mcp_account):
    api.group()
    group = api.last_group
    api.record_day(group["id"], PELADA_DAY)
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


def test_a_commit_needs_a_recent_preview_of_the_same_matchday_and_group(api, mcp_account):
    first = api.group()
    api.record_day(first, PELADA_DAY)
    slug = api.last_group["slug"]
    api.group()
    api.record_day(api.last_group["id"], PELADA_DAY)
    other_slug = api.last_group["slug"]
    token = mcp_account.ok("preview_matchday", group=slug, matchday=NEXT_DAY)["preview_token"]
    commit = {"preview_token": token, "create_missing_players": True}

    edited = {**NEXT_DAY, "matches": [{**NEXT_DAY["matches"][0], "home_score": 2}]}
    assert "preview_token" in mcp_account.error(
        "commit_matchday",
        group=slug,
        matchday=edited,
        **commit,
    )
    assert "preview_token" in mcp_account.error(
        "commit_matchday",
        group=other_slug,
        matchday=NEXT_DAY,
        **commit,
    )
    issued = int(time.time()) - account.PREVIEW_TTL_SECONDS - 1
    with DBSession(engine) as db:
        user = db.get(models.User, api.user_id)
        expired = account.issue_preview_token(user, first, NamedMatchday(**NEXT_DAY), issued)
    assert "preview_token" in mcp_account.error(
        "commit_matchday",
        group=slug,
        matchday=NEXT_DAY,
        **{**commit, "preview_token": expired},
    )
    assert api.get(f"/api/groups/{first}/matchdays").json()["total"] == 1
    assert mcp_account.ok("commit_matchday", group=slug, matchday=NEXT_DAY, **commit)
    assert api.get(f"/api/groups/{first}/matchdays").json()["total"] == 2


@pytest.mark.parametrize("token", ["².abc", "{now}.é"])
def test_a_malformed_preview_token_asks_for_a_preview(api, mcp_account, token):
    api.group()
    error = mcp_account.error(
        "commit_matchday",
        group=api.last_group["slug"],
        matchday=NEXT_DAY,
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
    message = mcp_account.error("preview_matchday", group="Quinta", matchday=NEXT_DAY)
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
