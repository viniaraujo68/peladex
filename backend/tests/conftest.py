import base64
import hashlib
import itertools
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

TEST_DB_DIR = tempfile.mkdtemp(prefix="peladex-pytest-")
TEST_DB_PATH = os.path.join(TEST_DB_DIR, "test.db")
os.environ["PELADEX_DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["PELADEX_COOKIE_SECURE"] = "false"
os.environ["PELADEX_RATE_LIMIT_ENABLED"] = "false"
os.environ["PELADEX_PUBLIC_URL"] = "http://localhost:5173"
os.environ["PELADEX_OAUTH_REDIRECT_URIS"] = "https://claude.ai/api/mcp/auth_callback"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app import models, named_matchday, ratelimit  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "senha123"
_seq = itertools.count(1)


def unique(prefix: str) -> str:
    return f"{prefix}{next(_seq)}"


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    assert settings.database_url == f"sqlite:///{TEST_DB_PATH}", settings.database_url
    init_db()
    yield TEST_DB_PATH


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class Api:
    def __init__(self, username: str | None = None):
        self.client = TestClient(app)
        self.username = username or unique("user")
        r = self.client.post(
            "/api/auth/register", json={"username": self.username, "password": PASSWORD}
        )
        assert r.status_code == 201, r.text
        self.user_id = r.json()["id"]

    def get(self, url, **kw):
        return self.client.get(url, **kw)

    def post(self, url, **kw):
        return self.client.post(url, **kw)

    def put(self, url, **kw):
        return self.client.put(url, **kw)

    def patch(self, url, **kw):
        return self.client.patch(url, **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, **kw)

    def group(self, name: str | None = None, **extra) -> int:
        r = self.post("/api/groups", json={"name": name or unique("Pelada "), **extra})
        assert r.status_code == 201, r.text
        self.last_group = r.json()
        return r.json()["id"]

    def player(self, group_id: int, name: str | None = None) -> int:
        r = self.post(f"/api/groups/{group_id}/players",
                      json={"name": name or unique("Jogador ")})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def venue(self, group_id: int, name: str | None = None) -> int:
        r = self.post(f"/api/groups/{group_id}/venues", json={"name": name or unique("Campo ")})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def matchday(self, group_id: int, date: str, teams: list[dict],
                 matches: list[dict], **extra):
        body = {"date": date, "teams": teams, "matches": matches, **extra}
        r = self.post(f"/api/groups/{group_id}/matchdays", json=body)
        assert r.status_code == 201, r.text
        return r.json()

    def record_day(self, group_id: int, day: dict) -> int:
        with Session(engine) as db:
            recorded = named_matchday.record(
                db,
                db.get(models.Group, group_id),
                named_matchday.NamedMatchday.model_validate(day),
                create_missing_players=True,
            )
            matchday_id = recorded.matchday.id
            db.commit()
        return matchday_id

    def record_days(self, group_id: int, days: list[dict]) -> list[int]:
        return [self.record_day(group_id, day) for day in days]


@pytest.fixture
def api() -> Api:
    return Api()


@pytest.fixture
def other_api() -> Api:
    return Api()


@pytest.fixture
def group(api) -> int:
    return api.group()


class QueryCounter:
    def __init__(self):
        self.count = 0
        self.statements: list[str] = []

    def _on_exec(self, conn, cursor, statement, params, context, executemany):
        self.count += 1
        self.statements.append(statement)

    def __enter__(self):
        self.count = 0
        self.statements.clear()
        event.listen(engine, "before_cursor_execute", self._on_exec)
        return self

    def __exit__(self, *exc):
        event.remove(engine, "before_cursor_execute", self._on_exec)
        return False


@pytest.fixture
def queries() -> QueryCounter:
    return QueryCounter()


@pytest.fixture
def rate_limits():
    ratelimit.reset()
    ratelimit.limiter.enabled = True
    yield ratelimit.limiter
    ratelimit.limiter.enabled = False
    ratelimit.reset()


class McpClient:
    HEADERS = {"Accept": "application/json, text/event-stream",
               "Content-Type": "application/json"}

    def __init__(self, client: TestClient, path: str, headers: dict[str, str] | None = None):
        self.client = client
        self.path = path
        self.headers = {**self.HEADERS, **(headers or {})}

    def request(self, method: str, params: dict | None = None):
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        return self.client.post(self.path, json=body, headers=self.headers)

    def call(self, tool: str, /, **arguments) -> tuple[bool, str]:
        r = self.request("tools/call", {"name": tool, "arguments": arguments})
        assert r.status_code == 200, r.text
        result = r.json()["result"]
        return bool(result.get("isError")), result["content"][0]["text"]

    def ok(self, tool: str, /, **arguments) -> dict:
        failed, text = self.call(tool, **arguments)
        assert not failed, text
        return json.loads(text)

    def error(self, tool: str, /, **arguments) -> str:
        failed, text = self.call(tool, **arguments)
        assert failed, text
        return text


@pytest.fixture(scope="session")
def running_app():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def mcp_public(running_app) -> McpClient:
    return McpClient(running_app, "/mcp/public")


CLAUDE_CALLBACK = "https://claude.ai/api/mcp/auth_callback"


class OAuthFlow:
    def __init__(self, client: TestClient, redirect_uri: str = CLAUDE_CALLBACK):
        self.client = client
        self.redirect_uri = redirect_uri
        self.verifier = secrets.token_urlsafe(48)
        self.registration = client.post("/mcp/register", json={
            "client_name": "Test Assistant", "redirect_uris": [redirect_uri],
            "token_endpoint_auth_method": "none",
        })
        self.client_id = self.registration.json().get("client_id")

    def request_id(self) -> str:
        digest = hashlib.sha256(self.verifier.encode()).digest()
        r = self.client.get("/mcp/authorize", follow_redirects=False, params={
            "client_id": self.client_id, "redirect_uri": self.redirect_uri,
            "response_type": "code", "state": "xyz", "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
            "resource": "http://localhost:5173/mcp",
        })
        assert r.status_code == 302, r.text
        return urlsplit(r.headers["location"]).path.rsplit("/", 1)[1]

    def code(self, api: Api) -> str:
        r = api.post(f"/api/oauth/requests/{self.request_id()}/approve")
        assert r.status_code == 200, r.text
        return parse_qs(urlsplit(r.json()["redirect_to"]).query)["code"][0]

    def exchange(self, **form):
        return self.client.post("/mcp/token", data={"client_id": self.client_id, **form})

    def refresh(self, tokens: dict):
        return self.exchange(grant_type="refresh_token", refresh_token=tokens["refresh_token"])

    def tokens(self, api: Api) -> dict:
        r = self.exchange(grant_type="authorization_code", code=self.code(api),
                          redirect_uri=self.redirect_uri, code_verifier=self.verifier)
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture
def oauth_flow(running_app) -> OAuthFlow:
    return OAuthFlow(running_app)


def mcp_as(running_app: TestClient, access_token: str) -> McpClient:
    return McpClient(running_app, "/mcp", {"Authorization": f"Bearer {access_token}"})


@pytest.fixture
def mcp_account(running_app, oauth_flow, api) -> McpClient:
    return mcp_as(running_app, oauth_flow.tokens(api)["access_token"])


PELADA_DAY = {
    "date": "2026-09-16",
    "venue": "Campo do Ze",
    "teams": [
        {"name": "branco", "players": ["tico", "bento", "duda", "nando", "juca", "tonho", "caco"]},
        {
            "name": "vermelho",
            "players": ["lelo", "biel", "beto", "dinho", "paulo souza", "jonas", "lipe"],
        },
        {"name": "azul", "players": ["tuca", "paulo", "guto", "teco", "miro", "rafa", "chico"]},
    ],
    "matches": [
        {"home": "vermelho", "away": "azul", "home_score": 0, "away_score": 0},
        {"home": "branco", "away": "azul", "home_score": 0, "away_score": 0},
        {
            "home": "branco",
            "away": "vermelho",
            "home_score": 1,
            "away_score": 0,
            "goals": [{"player": "tico"}],
        },
        {
            "home": "branco",
            "away": "azul",
            "home_score": 2,
            "away_score": 0,
            "goals": [{"player": "tico"}, {"player": "duda"}],
        },
        {"home": "branco", "away": "vermelho", "home_score": 0, "away_score": 0},
        {"home": "vermelho", "away": "azul", "home_score": 0, "away_score": 0},
        {
            "home": "azul",
            "away": "branco",
            "home_score": 0,
            "away_score": 1,
            "goals": [{"player": "tonho"}],
        },
        {
            "home": "branco",
            "away": "vermelho",
            "home_score": 1,
            "away_score": 1,
            "goals": [{"player": "tico"}, {"player": "lelo"}],
        },
    ],
    "mvp": "tico",
}
