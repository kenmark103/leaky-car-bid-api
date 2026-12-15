import base64
from dataclasses import dataclass

from fastapi import Query

from app.core.errors import DomainError


@dataclass
class PageParams:
    limit: int
    offset: int
    cursor: str | None = None


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = int(base64.urlsafe_b64decode(padded.encode()).decode())
        if value < 0:
            raise ValueError
        return value
    except Exception:
        raise DomainError(422, "invalid_cursor", "Invalid cursor")


def page_params(
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
) -> PageParams:
    return PageParams(limit=limit, offset=decode_cursor(cursor), cursor=cursor)


def paginate(rows: list[dict], page: PageParams) -> dict:
    has_more = len(rows) > page.limit
    items = rows[: page.limit]
    return {
        "items": items,
        "next_cursor": encode_cursor(page.offset + page.limit) if has_more else None,
    }
