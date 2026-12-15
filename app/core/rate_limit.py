from collections import defaultdict, deque
from time import monotonic

from app.core.config import get_settings
from app.core.errors import DomainError

_hits: dict[str, deque[float]] = defaultdict(deque)
_WINDOW = 60.0
_IP_LIMIT = 300
_IDENTITY_LIMIT = 300

def check(key: str, limit: int) -> None:
    if not get_settings().RATE_LIMIT_ENABLED:
        return
    now = monotonic()
    bucket = _hits[key]
    while bucket and now - bucket[0] >= _WINDOW:
        bucket.popleft()
    if len(bucket) >= limit:
        raise DomainError(429, "rate_limited", "Too many authentication requests; try again later", {"retry_after_seconds": 60})
    bucket.append(now)

def auth(request, identity: str | None = None) -> None:
    ip = getattr(request.state, "client_ip", None) or (request.client.host if request.client else "unknown")
    check(f"auth:ip:{ip}", _IP_LIMIT)
    if identity:
        check(f"auth:identity:{identity.strip().lower()}", _IDENTITY_LIMIT)

def clear() -> None:
    _hits.clear()

