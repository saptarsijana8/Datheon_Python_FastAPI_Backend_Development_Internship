"""Rate limiting with SlowAPI (all rate-limit settings live here)."""
from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from .config import NOTIFY_RATE_LIMIT

# Clients are identified by their IP address.
limiter = Limiter(key_func=get_remote_address)

# Limit applied to POST /notify. Other endpoints are not limited.
NOTIFY_LIMIT = NOTIFY_RATE_LIMIT


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Return a clear HTTP 429 response."""
    retry_after = exc.limit.limit.get_expiry()
    return JSONResponse(
        status_code=429,
        content={
            "detail": f"Too many requests. The limit is {exc.detail}. Please wait and try again.",
            "limit": exc.detail,
            "retry_after_seconds": retry_after,
        },
        headers={"Retry-After": str(retry_after)},
    )
