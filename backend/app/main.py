from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError
from starlette.routing import Route

from .config import settings
from .db import init_db
from .errors import error_body
from .mcp_server import account as mcp_account
from .mcp_server import public as mcp_public
from .mcp_server.mount import McpApp
from .ratelimit import limiter, rate_limit_handler
from .routers import auth, catalog, groups, imports, matchdays, oauth, public, stats


public_mcp = McpApp(mcp_public.build_app)
account_mcp = McpApp(mcp_account.build_app)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    async with public_mcp.running(), account_mcp.running():
        yield


app = FastAPI(title="Peladex API", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_handler)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content=error_body("integrity_conflict", "Operação conflita com dados existentes."),
    )


app.include_router(auth.router)
app.include_router(groups.router)
app.include_router(catalog.router)
app.include_router(matchdays.router)
app.include_router(imports.router)
app.include_router(stats.router)
app.include_router(public.router)
app.include_router(oauth.router)
app.router.routes.append(Route(mcp_public.PATH, endpoint=public_mcp))
for path in (mcp_account.PATH, mcp_account.PATH + "/{rest:path}", "/.well-known/{rest:path}"):
    app.router.routes.append(Route(path, endpoint=account_mcp))


@app.get("/api/health")
def health():
    return {"status": "ok"}
