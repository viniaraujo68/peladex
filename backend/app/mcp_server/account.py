import hashlib
import hmac
import re
import time
from typing import Annotated, Any, Literal

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlmodel import Session as DBSession
from sqlmodel import select
from starlette.applications import Starlette

from .. import importer, models, oauth, parser, player_stats, players, ratelimit, schemas
from ..config import settings
from ..db import engine
from ..routers.groups import group_counts
from . import reads
from .mount import http_app
from .tools import INSTRUCTIONS, READ_ONLY, SERVER_VERSION, dumps, register_reads

PATH = oauth.MCP_PATH
PREVIEW_TTL_SECONDS = 15 * 60
PREVIEW_REQUIRED = (
    "Call preview_matchday with this exact text first, show the user the result and pass its "
    "preview_token here. A preview_token is good for 15 minutes and only for the text and group "
    "it was issued for."
)
RATE_LIMITED = "Too many requests. Wait a minute and try again."
PositionCode = Literal[
    "goalkeeper",
    "left_back",
    "center_back",
    "right_back",
    "left_midfielder",
    "midfielder",
    "right_midfielder",
    "defensive_midfielder",
    "left_winger",
    "forward",
    "right_winger",
]
GROUP_DOC = ("The group: the name or slug of one of this account's groups (see my_groups), "
             "or the share link of any group (https://…/g/<slug>, with ?t=… when private).")
ACCOUNT_INSTRUCTIONS = INSTRUCTIONS + """
This connection is signed in to a Peladex account. It reads any group the public server \
reads, plus the account's own groups by name, and it records new matchdays on the groups the \
account owns. It never deletes anything and never replaces a day that already exists: fixing a \
recorded day is done in the app. Always show the user the preview_matchday result and wait for a \
clear yes before calling commit_matchday. commit_matchday only takes the preview_token of a \
preview of the same text and group, issued in the last 15 minutes: any change to the text needs a \
new preview, shown to the user again.
"""
NOTES_FORMAT = """\
Notes format, one thing per line:
16/09/2026 @ Campo do Ze    <- the date opens a day; "@ venue" is optional
BRANCO: tico, bento, duda   <- TEAM: its players
BRANCO 2x1 AZUL: tico, tico (bento), lelo   <- a match, scorers after the colon
Complete: lelo              <- under a match: lelo played it for the team a player short
Complete: lelo no lugar de duda   <- lelo played it in place of duda, on duda's team
Complete azul: lelo         <- names the team when both or neither are a player short
Fora: duda                  <- duda is lined up but did not play this match
MVP: tico
Obs: anything else about the day   <- the day's notes
---                         <- separates one day from the next
A completer plays only the matches listed under: write their goals as any other scorer's. \
In the scorers, "tico (bento)" is a goal by tico assisted by bento, "tico (gc)" is an own goal \
by tico (it counts for the other team) and "tico x2" is two goals. Scores use "2x1", "2-1" or \
"2:1", and "MVP tico" works without the colon. Scorers may be missing: the score is what counts."""
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False,
                        open_world_hint=False)
COMMIT_REFUSALS = {
    "import_invalid": ("The text has errors. Call preview_matchday, fix what it reports and show "
                       "the user the result before committing."),
    "unknown_players": ("These players do not exist in the group yet: {details}. Ask the user "
                        "whether they are new people or misspelled names, then pass "
                        "create_missing_players=true to create them."),
    "matchday_exists": ("A matchday already exists on {details}. Days are never replaced "
                        "here: the user has to edit that day in the app."),
}


def _preview_signature(user: models.User, group_id: int, text: str, issued_at: int) -> str:
    digest = hashlib.sha256(text.encode()).hexdigest()
    message = f"{user.id}:{group_id}:{digest}:{issued_at}".encode()
    return hmac.new(user.password_hash.encode(), message, hashlib.sha256).hexdigest()


def issue_preview_token(user: models.User, group_id: int, text: str, now: int) -> str:
    return f"{now}.{_preview_signature(user, group_id, text, now)}"


def check_preview_token(
    user: models.User,
    group_id: int,
    text: str,
    token: str,
    now: int,
) -> None:
    issued, _, signature = token.partition(".")
    if not re.fullmatch(r"[0-9]{1,12}", issued):
        raise ToolError(PREVIEW_REQUIRED)
    if not 0 <= now - int(issued) <= PREVIEW_TTL_SECONDS:
        raise ToolError(PREVIEW_REQUIRED)
    expected = _preview_signature(user, group_id, text, int(issued))
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise ToolError(PREVIEW_REQUIRED)


def current_user(db: DBSession) -> models.User:
    user = db.get(models.User, current_user_id())
    if user is None:
        raise ToolError("Not signed in.")
    return user


def current_user_id() -> int:
    token = get_access_token()
    if token is None or token.subject is None:
        raise ToolError("Not signed in.")
    return int(token.subject)


def _owned(db: DBSession, user_id: int, ref: str) -> models.Group | None:
    parsed = reads.parse_group_ref(ref)
    written_as_slug = ref.strip().islower() or "/" in ref or "?" in ref
    slug = parsed[0] if parsed and written_as_slug else None
    name = parser.normalize(ref)
    groups = db.exec(select(models.Group).where(models.Group.owner_id == user_id)).all()
    by_slug = next((group for group in groups if group.slug == slug), None)
    if by_slug:
        return by_slug
    named = [group for group in groups if parser.normalize(group.name) == name]
    if len(named) > 1:
        slugs = ", ".join(sorted(group.slug for group in named))
        raise ToolError(f"This account has more than one group named “{ref}”. "
                        f"Pass the slug instead: {slugs}.")
    return named[0] if named else None


def _refuse_slug_of_another_group(db: DBSession, ref: str, owned: models.Group) -> None:
    slug = ref.strip().lower()
    if owned.slug == slug:
        return
    other = db.exec(select(models.Group).where(models.Group.slug == slug)).first()
    if other and other.readable_with(None):
        raise ToolError(
            f"“{ref}” is the name of this account's group {owned.slug} and the slug of another "
            f"public group, {other.slug}. Pass {owned.slug} for this account's group, or the "
            f"share link …/g/{other.slug} for the other one."
        )


def open_group(db: DBSession, ref: str) -> models.Group:
    user_id = current_user_id()
    if not ratelimit.allow(settings.rate_limit_mcp_account, "mcp-account", str(user_id)):
        raise ToolError(RATE_LIMITED)
    group = _owned(db, user_id, ref)
    if group:
        _refuse_slug_of_another_group(db, ref, group)
        return group
    if reads.parse_group_ref(ref) is None:
        raise ToolError(f"This account has no group named “{ref}”. Call my_groups to list "
                        "them, or pass a share link.")
    return reads.visible_group(db, ref)


def open_owned_group(db: DBSession, ref: str) -> models.Group:
    user_id = current_user_id()
    if not ratelimit.allow(settings.rate_limit_import, "mcp-write", str(user_id)):
        raise ToolError(RATE_LIMITED)
    group = _owned(db, user_id, ref)
    if not group:
        raise ToolError("Only the owner changes a group, and this account does not own that "
                        "one. Call my_groups to list the groups it owns.")
    return group


def list_owned_groups(db: DBSession, user_id: int) -> dict[str, Any]:
    if not ratelimit.allow(settings.rate_limit_mcp_account, "mcp-account", str(user_id)):
        raise ToolError(RATE_LIMITED)
    groups = db.exec(
        select(models.Group).where(models.Group.owner_id == user_id).order_by(models.Group.name)
    ).all()
    matchdays, roster = group_counts(db, [group.id for group in groups])
    return {"groups": [
        {
            "name": group.name,
            "slug": group.slug,
            "visibility": group.visibility,
            "matchdays": matchdays.get(group.id, 0),
            "players": roster.get(group.id, 0),
        }
        for group in groups
    ]}


def _issue_lines(issues: list[schemas.ImportIssueOut]) -> list[dict[str, Any]]:
    return [
        {"line": issue.line, "severity": issue.severity, "message": issue.message,
         **({"text": issue.text} if issue.text else {})}
        for issue in issues
    ]


def preview_text(db: DBSession, group: models.Group, text: str) -> dict[str, Any]:
    out = importer.preview(db, group, importer.parse(db, group, text))
    token = issue_preview_token(current_user(db), group.id, text, int(time.time()))
    return {
        "ok": out.ok,
        **({"preview_token": token} if out.ok else {}),
        "issues": _issue_lines(out.issues),
        "new_players": out.new_players,
        "matchdays": [
            {
                "date": day.date,
                "venue": day.venue,
                "mvp": day.mvp,
                **({"notes": day.notes} if day.notes else {}),
                "already_exists": day.already_exists,
                "teams": [{"name": team.name, "players": team.players} for team in day.teams],
                "matches": [
                    {
                        "home": match.home_team,
                        "home_score": match.home_score,
                        "away_score": match.away_score,
                        "away": match.away_team,
                        "goals": [
                            {"player": goal.player,
                             **({"assist": goal.assist} if goal.assist else {}),
                             **({"own_goal": True} if goal.own_goal else {})}
                            for goal in match.goals
                        ],
                        **({"lineup_changes": [
                            {"team": change.team, "player": change.player, "kind": change.kind}
                            for change in match.lineup_changes
                        ]} if match.lineup_changes else {}),
                    }
                    for match in day.matches
                ],
                "table": [
                    {key: row[key] for key in ("name", "points", "played", "wins", "draws",
                                               "losses")}
                    for row in day.standings
                ],
            }
            for day in out.matchdays
        ],
    }


def commit_text(
    db: DBSession,
    group: models.Group,
    text: str,
    preview_token: str,
    create_missing_players: bool,
) -> dict[str, Any]:
    check_preview_token(current_user(db), group.id, text, preview_token, int(time.time()))
    result = importer.parse(db, group, text)
    refused = importer.refusal(db, group, result, create_missing_players)
    if refused:
        code, details = refused
        raise ToolError(COMMIT_REFUSALS[code].format(details=", ".join(details)))
    out = importer.write(db, group, result)
    db.commit()
    return {
        "saved_days": [day.date for day in result.matchdays],
        "created_players": out.created_players,
        "warnings": _issue_lines(out.issues),
    }


def save_positions(
    db: DBSession,
    group: models.Group,
    name: str,
    positions: list[str],
) -> dict[str, Any]:
    names = player_stats.player_names(db, group.id)
    player_id = reads.resolve_player(names, name, exact=True)
    known = [position.code for position in players.positions(db)]
    if len(set(positions)) != len(positions) or any(code not in known for code in positions):
        raise ToolError(f"Positions must not repeat and must be among: {', '.join(known)}.")
    players.set_positions(db, player_id, positions)
    db.commit()
    return {"name": names[player_id], "positions": positions}


def register_account_tools(server: MCPServer) -> None:
    GroupArg = Annotated[str, Field(
        description="A group this account owns: its name or slug, as listed by my_groups.")]
    TextArg = Annotated[str, Field(max_length=200_000, description="The day's notes.")]

    @server.tool(
        structured_output=False,
        annotations=READ_ONLY,
        description="The groups this account owns, with how many matchdays and players each has.",
    )
    def my_groups() -> str:
        with DBSession(engine) as db:
            return dumps(list_owned_groups(db, current_user_id()))

    @server.tool(
        structured_output=False,
        annotations=READ_ONLY,
        description=(
            "Check a matchday's notes without saving anything. Returns the matchdays as they were "
            "understood, each day's table, the players that would be created and every error or "
            "warning with its line. Errors block saving; warnings do not. When there are no errors "
            "it returns a preview_token, which commit_matchday requires. Call it before "
            "commit_matchday, rewriting the user's raw notes into the format below first.\n\n"
            + NOTES_FORMAT
        ),
    )
    def preview_matchday(group: GroupArg, text: TextArg) -> str:
        with DBSession(engine) as db:
            return dumps(preview_text(db, open_owned_group(db, group), text))

    @server.tool(
        structured_output=False,
        annotations=WRITE,
        description=(
            "Save the matchdays of a text already checked with preview_matchday. Call it only "
            "after the user has seen the preview and confirmed, with the preview_token of that "
            "preview. It refuses a missing, expired or mismatched preview_token, a text with "
            "errors, a date that already has a day, and players that do not exist yet unless "
            "create_missing_players is true."
        ),
    )
    def commit_matchday(
        group: GroupArg,
        text: TextArg,
        preview_token: Annotated[str, Field(
            max_length=200,
            description="The preview_token from preview_matchday for this text, under 15 minutes old.",
        )],
        create_missing_players: Annotated[bool, Field(description=(
            "Create the players preview_matchday listed in new_players. Only after "
            "the user confirmed they are new people."))] = False,
    ) -> str:
        with DBSession(engine) as db:
            return dumps(commit_text(
                db,
                open_owned_group(db, group),
                text,
                preview_token,
                create_missing_players,
            ))

    @server.tool(
        structured_output=False,
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            idempotent_hint=True,
            open_world_hint=False,
        ),
        description=(
            "Set the positions a player prefers, most preferred first. It replaces the positions "
            "the player had. Codes: goalkeeper, left_back, center_back, right_back, "
            "left_midfielder, midfielder, right_midfielder, defensive_midfielder, left_winger, "
            "forward, right_winger."
        ),
    )
    def set_player_positions(
            group: GroupArg,
            name: Annotated[str, Field(description="The player's full name, as in the roster.")],
            positions: Annotated[list[PositionCode], Field(
                max_length=schemas.MAX_PLAYER_POSITIONS,
                description="Position codes, most preferred first, without repeating any.",
            )]) -> str:
        with DBSession(engine) as db:
            return dumps(save_positions(db, open_owned_group(db, group), name, positions))


def build_app() -> Starlette:
    server = MCPServer(
        "peladex",
        title="Peladex",
        version=SERVER_VERSION,
        instructions=ACCOUNT_INSTRUCTIONS,
        token_verifier=oauth.Provider(),
        auth=AuthSettings(issuer_url=oauth.issuer_url(), resource_server_url=oauth.resource_url(),
                          validate_token_resource=True),
    )
    register_reads(server, open_group, GROUP_DOC)
    register_account_tools(server)
    app = http_app(server, PATH)
    app.router.routes.extend(oauth.routes())
    return app
