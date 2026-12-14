from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.routing import Route

from .config import settings
from .db import init_db
from .errors import error_body
from .hardening import HardeningMiddleware
from .mcp_server import account as mcp_account
from .mcp_server import public as mcp_public
from .mcp_server.mount import McpApp
from .ratelimit import limiter, rate_limit_handler
from .routers import auth, catalog, groups, imports, matchdays, oauth, public, stats
from .schemas import BLANK_NAME


HTTP_ERROR_CODES = {
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
}

public_mcp = McpApp(mcp_public.build_app)
account_mcp = McpApp(mcp_account.build_app)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    async with public_mcp.running(), account_mcp.running():
        yield


app = FastAPI(title="Peladex API", lifespan=lifespan)

app.add_middleware(HardeningMiddleware)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_handler)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content=error_body("integrity_conflict", "The operation conflicts with existing data."),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    locations = (".".join(str(part) for part in error["loc"]) for error in errors)
    blank = next((error for error in errors if error["type"] == BLANK_NAME), None)
    code = BLANK_NAME if blank else "validation_error"
    message = blank["msg"] if blank else "The request has invalid fields."
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=error_body(code, message, fields=list(dict.fromkeys(locations))),
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    if not isinstance(detail, dict):
        detail = {"code": HTTP_ERROR_CODES.get(exc.status_code, "http_error"), "message": detail}
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": detail},
        headers=exc.headers,
    )


app.include_router(auth.router)
app.include_router(groups.router)
app.include_router(catalog.router)
app.include_router(matchdays.router)
app.include_router(imports.router)
app.include_router(stats.router)
app.include_router(public.router)
app.include_router(oauth.router)


def browser_reachable(mcp: McpApp) -> CORSMiddleware:
    return CORSMiddleware(
        app=mcp,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id", "WWW-Authenticate"],
    )


app.router.routes.append(Route(mcp_public.PATH, endpoint=browser_reachable(public_mcp)))
app.router.routes.append(Route(mcp_account.PATH, endpoint=browser_reachable(account_mcp)))
for path in (mcp_account.PATH + "/{rest:path}", "/.well-known/{rest:path}"):
    app.router.routes.append(Route(path, endpoint=account_mcp))


@app.get("/api/health")
def health():
    return {"status": "ok"}
