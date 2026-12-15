import json
import ast
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI

from app.api_contracts.public import MakeListResponse
from app.core.http import wrap
from app.main import app


MIGRATED_PUBLIC_PATHS = {
    "/api/v1/public/makes",
    "/api/v1/public/models",
    "/api/v1/public/vehicles",
    "/api/v1/public/vehicles/{vehicle_id}",
    "/api/v1/public/auctions",
    "/api/v1/public/auctions/{auction_id}",
    "/api/v1/public/lots",
    "/api/v1/public/lots/{lot_id}",
    "/api/v1/public/terms",
    "/api/v1/public/terms/current",
    "/api/v1/public/terms/{version_id}",
    "/api/v1/public/faqs",
    "/api/v1/public/settings",
    "/api/v1/public/settings/versions",
    "/api/v1/public/yards",
    "/api/v1/public/yards/{yard_id}",
    "/api/v1/public/lots/{lot_id}/deposit-quote",
    "/api/v1/public/lots/{lot_id}/live",
    "/api/v1/public/auctions/{auction_id}/live",
}


def _success_schema(operation):
    return operation["responses"].get("200", operation["responses"].get("201"))["content"]["application/json"]["schema"]


def test_every_r1_public_operation_has_typed_success_and_error_contracts():
    schema = app.openapi()
    for path in MIGRATED_PUBLIC_PATHS:
        operation = schema["paths"][path]["get"]
        success = _success_schema(operation)
        assert success["$ref"].startswith("#/components/schemas/ApiResponse_")
        assert "SuccessEnvelope" not in success["$ref"]
        for status in ("401", "403", "404", "409", "422"):
            response = operation["responses"][status]
            ref = response["content"]["application/json"]["schema"]["$ref"]
            assert ref == "#/components/schemas/ErrorEnvelope"
        operation_text = json.dumps(operation)
        assert "HTTPValidationError" not in operation_text
        assert "AdminResource" not in operation_text


def test_migrated_public_handlers_use_wrap_not_ok():
    for module_name in ("catalogue", "auctions", "lots", "content", "settings", "yards", "deposits", "live"):
        tree = ast.parse(__import__("pathlib").Path(f"app/modules/{module_name}/router.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            route_paths = [
                ast.literal_eval(dec.args[0])
                for dec in node.decorator_list
                if isinstance(dec, ast.Call)
                and isinstance(dec.func, ast.Attribute)
                and isinstance(dec.func.value, ast.Name)
                and dec.func.value.id == "router"
                and dec.args
            ]
            if route_paths and any(path.startswith("/public/") for path in route_paths):
                assert not any(isinstance(call, ast.Name) and call.id == "ok" for call in ast.walk(node)), node.name


@pytest.mark.asyncio
async def test_fastapi_validates_and_filters_a_migrated_envelope():
    local = FastAPI()

    @local.get("/makes", response_model=MakeListResponse)
    async def makes():
        return wrap({
            "items": [{
                "id": 1,
                "name": "Toyota",
                "created_at": None,
                "updated_at": None,
                "row_version": 1,
                "secret_internal": "must-not-leak",
            }],
            "next_cursor": None,
        })

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=local), base_url="http://test") as client:
        response = await client.get("/makes")

    assert response.status_code == 200
    assert set(response.json()) == {"data"}
    assert response.json()["data"]["items"][0]["name"] == "Toyota"
    assert "secret_internal" not in response.text


def test_decimal_wire_policy_is_string_for_modelled_response():
    from app.api_contracts.public import DepositQuote

    payload = DepositQuote.model_validate({
        "lot_id": "00000000-0000-0000-0000-000000000001",
        "lot_number": "L1",
        "lot_status": "scheduled",
        "listing_id": "00000000-0000-0000-0000-000000000002",
        "auction_id": "00000000-0000-0000-0000-000000000003",
        "auction_name": "A",
        "auction_date": "2026-01-01",
        "auction_status": "published",
        "auction": {"id": "00000000-0000-0000-0000-000000000003", "name": "A", "auction_date": "2026-01-01", "status": "published"},
        "vehicle": {"id": "00000000-0000-0000-0000-000000000004"},
        "tier": {"id": "00000000-0000-0000-0000-000000000005", "tier_no": 1, "deposit_amount": Decimal("12.30")},
        "tier_id": "00000000-0000-0000-0000-000000000005",
        "deposit_amount": Decimal("12.30"),
        "methods": ["mpesa"],
        "lots_covered": 1,
        "mpesa_open": True,
        "bank_open": True,
        "server_time": "2026-01-01T00:00:00Z",
    })
    assert '"deposit_amount":"12.30"' in payload.model_dump_json()


@pytest.mark.asyncio
async def test_public_settings_versions_is_runtime_enveloped(client):
    response = await client.get("/api/v1/public/settings/versions")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"data"}
    assert set(body["data"]) == {"items", "next_cursor"}
