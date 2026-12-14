from fastapi import Request, status
from fastapi.responses import JSONResponse
from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from .config import settings
from .errors import error_body

limiter = Limiter(
    key_func=get_remote_address,
    enabled=settings.rate_limit_enabled,
    key_style="endpoint",
)

RATE_LIMITED_MESSAGE = "Too many requests. Wait a moment and try again."

_keyed_storage = MemoryStorage()
_keyed = MovingWindowRateLimiter(_keyed_storage)


def allow(limit: str, *key: str) -> bool:
    return not limiter.enabled or _keyed.hit(parse(limit), *key)


async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content=error_body("rate_limited", RATE_LIMITED_MESSAGE),
        headers={"Retry-After": "60"},
    )


def reset() -> None:
    limiter.reset()
    _keyed_storage.reset()
