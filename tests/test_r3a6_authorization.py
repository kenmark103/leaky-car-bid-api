import re
from uuid import uuid4

import pytest

from app.core.openapi import build_route_inventory
from app.main import app


def _url(path: str) -> str:
    return re.sub(r"\{[^}]+\}", str(uuid4()), path)


def _secured_operations():
    schema = app.openapi()
    return [
        (item["method"], item["path"], schema["paths"][item["path"]][item["method"].lower()])
        for item in build_route_inventory(app)
        if not item["path"].startswith("/api/v1/hooks/")
        and item["path"].startswith("/api/v1/")
        and schema["paths"][item["path"]][item["method"].lower()].get("security")
    ]


@pytest.mark.asyncio
async def test_generated_protected_operations_reject_missing_bearer(client):
    failures = []
    exercised = 0
    for method, path, operation in _secured_operations():
        request = getattr(client, method.lower())
        kwargs = {"headers": {}}
        if any(parameter.get("name") == "Idempotency-Key" for parameter in operation.get("parameters", [])):
            kwargs["headers"]["Idempotency-Key"] = "r3a6-authz"
        if method in {"POST", "PUT", "PATCH"}:
            kwargs["json"] = {}
        response = await request(_url(path), **kwargs)
        exercised += 1
        if response.status_code != 401 or set(response.json()) != {"error"}:
            failures.append((method, path, 401, response.status_code, response.text[:300]))
    assert not failures, failures
    assert exercised > 0


def test_generated_security_categories_and_exclusions():
    schema = app.openapi()
    inventory = build_route_inventory(app)
    hooks = [item for item in inventory if item["path"].startswith("/api/v1/hooks/")]
    assert hooks
    assert all("security" in schema["paths"][item["path"]][item["method"].lower()] for item in hooks)
    for item in inventory:
        if item["path"].startswith("/api/v1/hooks/"):
            continue
        operation = schema["paths"][item["path"]][item["method"].lower()]
        assert "security" in operation, (item["method"], item["path"])
