import base64
import json
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from uuid import UUID

from fastapi.responses import Response


PUBLIC_ERROR_RESPONSES = {
    404: {
        "description": "The resource does not exist or is not accessible.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
    422: {
        "description": "Request validation failed.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
}

ME_ERROR_RESPONSES = {
    401: {
        "description": "Missing, expired, or invalid authentication.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
    403: {
        "description": "Authenticated but not allowed to perform this operation.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
    404: {
        "description": "The resource does not exist or is not accessible.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
    409: {
        "description": "The request conflicts with current state or an earlier idempotent request.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
    422: {
        "description": "Request validation failed.",
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
    },
}

STAFF_AUTH_UNAUTHENTICATED_ERROR_RESPONSES = {
    401: ME_ERROR_RESPONSES[401],
    422: ME_ERROR_RESPONSES[422],
}
STAFF_AUTHENTICATED_ERROR_RESPONSES = ME_ERROR_RESPONSES
ADMIN_ERROR_RESPONSES = ME_ERROR_RESPONSES

COMMON_ERROR_RESPONSES = ME_ERROR_RESPONSES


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


def wrap(data=None) -> dict:
    def normalize(value):
        if isinstance(value, Decimal):
            return format(value, "f")
        if isinstance(value, dict):
            return {key: normalize(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [normalize(item) for item in value]
        return value

    return {"data": normalize(data)}


def error_body(code: str, message: str, details=None, request_id: str | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
            "request_id": request_id,
        }
    }


def error_response(
    status_code: int,
    code: str,
    message: str,
    details=None,
    request_id: str | None = None,
    headers: dict[str, str] | None = None,
) -> LBJSONResponse:
    return LBJSONResponse(
        content=error_body(code, message, details, request_id),
        status_code=status_code,
        headers=headers,
    )
