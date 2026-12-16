"""Runtime evidence for the Task 02 HTTP contract.

These tests exercise the application middleware and exception handlers over
real HTTP responses.  They intentionally do not use the shape-only fixtures
in ``contract_fixtures.py``.
"""

import httpx
import pytest
from fastapi import Body
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import DomainError
from app.core.http import wrap
from app.main import create_app


@pytest.mark.asyncio
async def test_required_error_statuses_have_real_error_payloads():
    api = create_app()

    @api.post("/__task02/validation")
    async def validation(value: int = Body(..., embed=True)):
        return {"value": value}

    @api.get("/__task02/unauthorized")
    async def unauthorized():
        raise StarletteHTTPException(401, "Authentication required")

    @api.get("/__task02/forbidden")
    async def forbidden():
        raise StarletteHTTPException(403, "Forbidden")

    @api.get("/__task02/conflict")
    async def conflict():
        raise DomainError(409, "conflict", "Conflict")

    @api.get("/__task02/rate-limited")
    async def rate_limited():
        raise DomainError(429, "rate_limited", "Too many requests", {"retry_after_seconds": 60})

    @api.get("/__task02/server-error")
    async def server_error():
        raise RuntimeError("deliberate contract probe")

    cases = [
        ("GET", "/__task02/ok", 200),
        ("POST", "/__task02/created", 201),
        ("GET", "/__task02/unauthorized", 401),
        ("GET", "/__task02/forbidden", 403),
        ("GET", "/__task02/missing", 404),
        ("GET", "/__task02/conflict", 409),
        ("POST", "/__task02/validation", 422),
        ("GET", "/__task02/rate-limited", 429),
        ("GET", "/__task02/server-error", 500),
    ]

    @api.get("/__task02/ok")
    async def ok():
        return wrap({"status": "ok"})

    @api.post("/__task02/created", status_code=201)
    async def created():
        return wrap({"status": "created"})

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        for method, path, expected_status in cases:
            response = await client.request(
                method,
                path,
                json={"value": "not-an-int"} if expected_status == 422 else None,
            )
            assert response.status_code == expected_status, (path, response.text)
            body = response.json()
            if expected_status in {200, 201}:
                assert set(body) == {"data"}, (path, body)
            else:
                assert set(body) == {"error"}, (path, body)
                assert set(body["error"]) == {"code", "message", "details", "request_id"}, (path, body)
                assert body["error"]["request_id"]
                assert response.headers["X-Request-ID"] == body["error"]["request_id"]

        retry = await client.get("/__task02/rate-limited")
        assert retry.json()["error"]["details"] == {"retry_after_seconds": 60}


def test_openapi_declares_the_shared_error_envelope_for_all_error_responses():
    from app.main import app

    schema = app.openapi()
    error_statuses = {"401", "403", "404", "409", "422", "429", "500"}
    for path, path_item in schema["paths"].items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            for status in error_statuses & set(operation["responses"]):
                response = operation["responses"][status]
                assert response["content"]["application/json"]["schema"] == {
                    "$ref": "#/components/schemas/ErrorEnvelope"
                }, (method, path, status)


def test_openapi_contains_every_required_status_family():
    from app.main import app

    schema = app.openapi()
    statuses = {
        status
        for path_item in schema["paths"].values()
        for method, operation in path_item.items()
        if method in {"get", "post", "put", "patch", "delete"}
        for status in operation["responses"]
    }
    assert {"200", "201", "401", "403", "404", "409", "422", "429", "500"} <= statuses
