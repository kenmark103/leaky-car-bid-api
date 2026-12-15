import base64
import json
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from uuid import UUID

from fastapi.responses import Response


def json_default(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (UUID,)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "[binary]"
    if isinstance(value, BaseException):
        return str(value)
    return str(value)


class LBJSONResponse(Response):
    media_type = "application/json"

    def render(self, content) -> bytes:
        return json.dumps(
            content, default=json_default, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf-8")


def ok(data=None, status_code: int = 200, headers: dict | None = None) -> LBJSONResponse:
    return LBJSONResponse(content=data, status_code=status_code, headers=headers)


def error_body(code: str, message: str, details=None, request_id: str | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
            "request_id": request_id,
        }
    }


def error_response(status_code: int, code: str, message: str, details=None, request_id: str | None = None) -> LBJSONResponse:
    return LBJSONResponse(content=error_body(code, message, details, request_id), status_code=status_code)
