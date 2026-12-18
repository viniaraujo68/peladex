import hashlib
import hmac
import re
import time
from typing import Annotated, Any, Literal

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlmodel import Session as DBSession
from sqlmodel import select
from starlette.applications import Starlette

from .. import models, named_matchday, oauth, player_stats, players, ratelimit, schemas
from ..config import settings
from ..db import engine
from ..named_matchday import NamedMatchday, NamedMatchdayError
from ..names import normalize
from ..routers.groups import group_counts
from . import reads
from .mount import http_app
from .tools import INSTRUCTIONS, READ_ONLY, SERVER_VERSION, dumps, register_reads

PATH = oauth.MCP_PATH
PREVIEW_TTL_SECONDS = 15 * 60
PREVIEW_REQUIRED = (
    "Call preview_matchday with this exact matchday first, show the user the result and pass its "
    "preview_token here. A preview_token is good for 15 minutes and only for the matchday and "
    "group it was issued for."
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
recorded day is done in the app. To record a day, turn the user's notes into the matchday \
structure of preview_matchday: teams with their players and fixed goalkeeper, matches with \
score, goals and lineup changes, including the goalkeepers who rotate between the teams. \
Always show the user the preview_matchday result, laid out as that tool's description says, \
and wait for a clear yes before calling commit_matchday. commit_matchday only takes the \
preview_token of a preview of the same matchday and group, issued in the last 15 minutes: any \
change to the matchday needs a new preview, shown to the user again.
"""
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False,
                        open_world_hint=False)
COMMIT_REFUSALS = {
    "matchday_invalid": ("The matchday has errors: {details} Call preview_matchday, fix what it "
                         "reports and show the user the result before committing."),
    "unknown_players": ("These players do not exist in the group yet: {details}. Ask the user "
                        "whether they are new people or misspelled names, then pass "
                        "create_missing_players=true to create them."),
    "matchday_exists": ("A matchday already exists on {details}. Days are never replaced "
                        "here: the user has to edit that day in the app."),
}


def _preview_signature(
    user: models.User,
    group_id: int,
    day: NamedMatchday,
    issued_at: int,
) -> str:
    digest = hashlib.sha256(day.model_dump_json().encode()).hexdigest()
    message = f"{user.id}:{group_id}:{digest}:{issued_at}".encode()
    return hmac.new(user.password_hash.encode(), message, hashlib.sha256).hexdigest()


def issue_preview_token(user: models.User, group_id: int, day: NamedMatchday, now: int) -> str:
    return f"{now}.{_preview_signature(user, group_id, day, now)}"


def check_preview_token(
    user: models.User,
    group_id: int,
    day: NamedMatchday,
    token: str,
    now: int,
) -> None:
    issued, _, signature = token.partition(".")
    if not re.fullmatch(r"[0-9]{1,12}", issued):
        raise ToolError(PREVIEW_REQUIRED)
    if not 0 <= now - int(issued) <= PREVIEW_TTL_SECONDS:
        raise ToolError(PREVIEW_REQUIRED)
    expected = _preview_signature(user, group_id, day, int(issued))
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
    name = normalize(ref)
    groups = db.exec(select(models.Group).where(models.Group.owner_id == user_id)).all()
    by_slug = next((group for group in groups if group.slug == slug), None)
    if by_slug:
        return by_slug
    named = [group for group in groups if normalize(group.name) == name]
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


def _issues(issues: list[named_matchday.Issue]) -> list[dict[str, str]]:
    return [
        {"severity": issue.severity, "code": issue.code, "message": issue.message}
        for issue in issues
    ]


def _goalkeeper(
    match: named_matchday.NamedMatch,
    team: str,
    fixed: dict[str, str],
) -> str | None:
    changes = [change for change in match.lineup_changes if change.team == team]
    rotating = next((change.player for change in changes if change.kind == "goalkeeper"), None)
    left_out = {change.player for change in changes if change.kind == "out"}
    keeper = fixed.get(team)
    return rotating or (keeper if keeper not in left_out else None)


def _match_goalkeepers(
    match: named_matchday.NamedMatch,
    fixed: dict[str, str],
) -> dict[str, Any]:
    home = _goalkeeper(match, match.home, fixed)
    away = _goalkeeper(match, match.away, fixed)
    return {"goalkeepers": {"home": home, "away": away}} if home or away else {}


def _champion(out: named_matchday.Preview) -> dict[str, Any]:
    if out.card is None or out.card.champion_team_id is None:
        return {}
    names = {row.team_id: row.name for row in out.card.standings}
    return {"champion": names[out.card.champion_team_id]}


def _shown_matchday(out: named_matchday.Preview) -> dict[str, Any]:
    day = out.day
    fixed: dict[str, str] = {}
    for team in day.teams:
        if team.goalkeeper:
            fixed.setdefault(team.name, team.goalkeeper)
    return {
        "date": day.date,
        "venue": out.card.venue_name if out.card else day.venue,
        "mvp": day.mvp,
        **({"tracking_level": out.card.tracking_level} if out.card else {}),
        **_champion(out),
        **({"notes": day.notes} if day.notes else {}),
        **({"already_exists": True} if out.already_exists else {}),
        "teams": [
            {
                "name": team.name,
                "players": team.players,
                **({"goalkeeper": team.goalkeeper} if team.goalkeeper else {}),
            }
            for team in day.teams
        ],
        "matches": [
            {
                "home": match.home,
                "home_score": match.home_score,
                "away_score": match.away_score,
                "away": match.away,
                "goals": [
                    {
                        "player": goal.player,
                        **({"assist": goal.assist} if goal.assist else {}),
                        **({"own_goal": True} if goal.own_goal else {}),
                    }
                    for goal in match.goals
                ],
                **({"lineup_changes": [
                    {"team": change.team, "player": change.player, "kind": change.kind}
                    for change in match.lineup_changes
                ]} if match.lineup_changes else {}),
                **_match_goalkeepers(match, fixed),
            }
            for match in day.matches
        ],
        "table": [
            {
                "name": row.name,
                "points": row.points,
                "played": row.played,
                "wins": row.wins,
                "draws": row.draws,
                "losses": row.losses,
            }
            for row in (out.card.standings if out.card else [])
        ],
    }


def preview_day(db: DBSession, group: models.Group, day: NamedMatchday) -> dict[str, Any]:
    out = named_matchday.preview(db, group, day)
    token = issue_preview_token(current_user(db), group.id, day, int(time.time()))
    return {
        "ok": out.ok,
        **({"preview_token": token} if out.ok else {}),
        "issues": _issues(out.issues),
        "new_players": out.new_players,
        "matchday": _shown_matchday(out),
    }


def _refusal(code: str, details: str) -> ToolError:
    template = COMMIT_REFUSALS.get(code, COMMIT_REFUSALS["matchday_invalid"])
    return ToolError(template.format(details=details))


def commit_day(
    db: DBSession,
    group: models.Group,
    day: NamedMatchday,
    preview_token: str,
    create_missing_players: bool,
) -> dict[str, Any]:
    check_preview_token(current_user(db), group.id, day, preview_token, int(time.time()))
    try:
        recorded = named_matchday.record(db, group, day, create_missing_players)
    except NamedMatchdayError as error:
        raise _refusal(error.code, ", ".join(error.details) or error.message) from None
    except HTTPException as error:
        code = error.detail["code"]
        details = day.date.isoformat() if code == "matchday_exists" else error.detail["message"]
        raise _refusal(code, details) from None
    db.commit()
    return {
        "saved_date": day.date,
        "created_players": recorded.created_players,
        "warnings": _issues(recorded.warnings),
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
    MatchdayArg = Annotated[NamedMatchday, Field(
        description="One matchday: its teams and lineups, its matches in order, and who scored.",
    )]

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
            "Check a matchday without saving anything. Returns the matchday as it would be "
            "saved, with every name resolved to the group's players, the day's table, the players "
            "that would be created and every error or warning. Errors block saving; warnings do "
            "not. When there are no errors it returns a preview_token, which commit_matchday "
            "requires. Call it before commit_matchday, after turning the user's notes into the "
            "matchday structure.\n\n"
            "Show the user the whole result before asking anything, in the user's language and "
            "with the site's words, laid out in this order and leaving nothing out:\n"
            "1. A heading with the date (DD/MM/YYYY) and the venue, then one line with the "
            "champion, the MVP and the new players, marked as to be created. Without a champion "
            "and without errors, say the top of the table is level. Then say what the day will "
            "count for, from tracking_level: only results (score), results and goals (scorers), "
            "or results, goals and assists (assists).\n"
            "2. The notes, when there are any.\n"
            "3. A table of the teams: team | lineup, with 🧤 after a fixed goalkeeper.\n"
            "4. A table of the matches in order: # | the match with its score and the winner in "
            "bold | the goals, each scorer with the assist in parentheses and own goals marked | "
            "the lineup changes, +player for in and −player for out, each with its team | the "
            "goalkeepers, home × away, from goalkeepers, with — for a side without one. "
            "Goalkeeper changes go only in the goalkeepers column. Drop the lineup changes column "
            "on a day without in or out changes and the goalkeepers column on a day without "
            "goalkeepers.\n"
            "5. The day's table: team | points | played | wins | draws | losses.\n"
            "6. Every warning, each starting with ⚠️, and every error, each starting with ❌, "
            "said in plain words.\n"
            "When there are errors, put them right after the date and venue, say that the day "
            "cannot be saved yet, show the parts of the day the errors are about and how to fix "
            "them, and do not ask to save. Otherwise end by asking whether to save it and, when "
            "there are new players, whether they are new people or misspelled names."
        ),
    )
    def preview_matchday(group: GroupArg, matchday: MatchdayArg) -> str:
        with DBSession(engine) as db:
            return dumps(preview_day(db, open_owned_group(db, group), matchday))

    @server.tool(
        structured_output=False,
        annotations=WRITE,
        description=(
            "Save a matchday already checked with preview_matchday. Call it only after the user "
            "has seen the preview and confirmed, with the same matchday and the preview_token of "
            "that preview. It refuses a missing, expired or mismatched preview_token, a matchday "
            "with errors, a date that already has a day, and players that do not exist yet unless "
            "create_missing_players is true."
        ),
    )
    def commit_matchday(
        group: GroupArg,
        matchday: MatchdayArg,
        preview_token: Annotated[str, Field(
            max_length=200,
            description=(
                "The preview_token from preview_matchday for this matchday, under 15 minutes old."
            ),
        )],
        create_missing_players: Annotated[bool, Field(description=(
            "Create the players preview_matchday listed in new_players. Ask the user first "
            "whether they are new people or misspelled names, and pass true only after they "
            "confirm they are new."))] = False,
    ) -> str:
        with DBSession(engine) as db:
            return dumps(commit_day(
                db,
                open_owned_group(db, group),
                matchday,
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
