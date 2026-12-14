from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlmodel import Session as DBSession
from starlette.applications import Starlette

from .. import models, ratelimit
from ..config import settings
from . import reads
from .mount import http_app
from .tools import INSTRUCTIONS, SERVER_VERSION, register_reads

PATH = "/mcp/public"
RATE_LIMITED = "Too many requests. Wait a minute and try again."
GROUP_DOC = "The group: its share link (https://…/g/<slug>, with ?t=… when private) or its slug."


def open_group(db: DBSession, ref: str) -> models.Group:
    if not ratelimit.allow(settings.rate_limit_mcp_public_total, "mcp-public"):
        raise ToolError(RATE_LIMITED)
    group = reads.visible_group(db, ref)
    if not ratelimit.allow(settings.rate_limit_mcp_public_group, "mcp-public", str(group.id)):
        raise ToolError(RATE_LIMITED)
    return group


def build_app() -> Starlette:
    server = MCPServer(
        "peladex-public",
        title="Peladex",
        version=SERVER_VERSION,
        instructions=INSTRUCTIONS,
    )
    register_reads(server, open_group, GROUP_DOC)
    return http_app(server, PATH)
