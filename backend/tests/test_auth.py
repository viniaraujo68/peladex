import pytest
from sqlmodel import Session as DBSession

from app.db import engine
from app.models import User
from app.security import hash_password
from tests.conftest import PASSWORD, unique


def test_register_logs_the_user_in(client):
    name = unique("newuser")
    r = client.post("/api/auth/register", json={"username": name, "password": PASSWORD})
    assert r.status_code == 201
    assert client.get("/api/auth/me").json()["username"] == name


def test_a_duplicate_username_is_refused(api, client):
    r = client.post("/api/auth/register",
                    json={"username": api.username, "password": PASSWORD})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "username_taken"


def test_a_wrong_password_is_refused(api, client):
    r = client.post("/api/auth/login",
                    json={"username": api.username, "password": "errada123"})
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "invalid_credentials"


def test_an_unknown_username_reports_the_same_error(client):
    r = client.post("/api/auth/login",
                    json={"username": unique("ghost"), "password": PASSWORD})
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "invalid_credentials"


def test_a_short_password_at_login_is_just_a_wrong_password(api, client):
    r = client.post("/api/auth/login", json={"username": api.username, "password": "abc"})
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "invalid_credentials"


def test_a_validation_error_names_the_fields_without_echoing_the_input(client):
    r = client.post("/api/auth/register", json={"username": unique("user"), "password": "vaza"})
    assert r.status_code == 422
    assert r.json() == {"detail": {
        "code": "validation_error",
        "message": "The request has invalid fields.",
        "fields": ["body.password"],
    }}


def test_logout_drops_the_session(api):
    assert api.post("/api/auth/logout").status_code == 204
    assert api.get("/api/auth/me").status_code == 401


def test_changing_the_password_keeps_this_session_and_kills_the_others(api):
    from fastapi.testclient import TestClient

    from app.main import app

    second = TestClient(app)
    assert second.post("/api/auth/login",
                       json={"username": api.username, "password": PASSWORD}).status_code == 200

    r = api.post("/api/auth/change-password",
                 json={"current_password": PASSWORD, "new_password": "novasenha1"})
    assert r.status_code == 204
    assert api.get("/api/auth/me").status_code == 200
    assert second.get("/api/auth/me").status_code == 401


@pytest.mark.ratelimit
def test_login_is_rate_limited(client, rate_limits):
    name = unique("bruteforce")
    client.post("/api/auth/register", json={"username": name, "password": PASSWORD})
    statuses = [
        client.post("/api/auth/login", json={"username": name, "password": "errada"}).status_code
        for _ in range(8)
    ]
    assert 429 in statuses


@pytest.mark.ratelimit
def test_guessing_the_current_password_is_rate_limited(api, rate_limits):
    statuses = [
        api.post(
            "/api/auth/change-password",
            json={
                "current_password": "errada",
                "new_password": "novasenha1",
            },
        ).status_code
        for _ in range(8)
    ]
    assert statuses[0] == 401
    assert 429 in statuses


def test_registration_can_be_closed(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "allow_registration", False)
    r = client.post("/api/auth/register",
                    json={"username": unique("blocked"), "password": PASSWORD})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "registration_closed"


def test_login_still_works_with_registration_closed(api, client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "allow_registration", False)
    r = client.post("/api/auth/login", json={"username": api.username, "password": PASSWORD})
    assert r.status_code == 200



def test_a_username_taken_in_another_case_or_with_spaces_is_refused(api, client):
    r = client.post(
        "/api/auth/register",
        json={
            "username": f"  {api.username.upper()} ",
            "password": PASSWORD,
        },
    )
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "username_taken"


@pytest.mark.parametrize("username", ["teste\u200b", "t\u0435ste", "   ", "ab"])
def test_a_username_with_invisible_or_lookalike_characters_is_refused(client, username):
    r = client.post("/api/auth/register", json={"username": username, "password": PASSWORD})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "username_invalid"


def test_login_ignores_the_case_of_the_username(api, client):
    r = client.post(
        "/api/auth/login",
        json={
            "username": api.username.capitalize(),
            "password": PASSWORD,
        },
    )
    assert r.status_code == 200
    assert r.json()["username"] == api.username


def _stored_user(username: str) -> None:
    with DBSession(engine) as db:
        db.add(User(username=username, password_hash=hash_password(PASSWORD)))
        db.commit()


def test_a_legacy_username_stored_with_spaces_still_logs_in(client):
    name = unique("legacy")
    _stored_user(f"{name} ")
    r = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["username"] == f"{name} "


def test_registering_the_name_of_a_legacy_spaced_username_is_refused(client):
    name = unique("carol")
    _stored_user(f"{name} ")
    r = client.post(
        "/api/auth/register",
        json={
            "username": name.capitalize(),
            "password": PASSWORD,
        },
    )
    assert r.status_code == 409
    login = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert login.status_code == 200


def test_an_ambiguous_login_is_refused_and_an_exact_match_wins(client):
    name = unique("twin")
    _stored_user(name)
    _stored_user(f"{name.upper()} ")
    ambiguous = client.post(
        "/api/auth/login",
        json={
            "username": name.capitalize(),
            "password": PASSWORD,
        },
    )
    assert ambiguous.status_code == 401
    exact = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert exact.json()["username"] == name
