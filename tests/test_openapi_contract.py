import json
from pathlib import Path

from app.core.http import json_default
from app.core.openapi import REPLAY_SENSITIVE, build_route_inventory
from app.main import app

from .contract_fixtures import REPRESENTATIVE_SUCCESS_PAYLOADS, SENSITIVE_FIELD_MARKERS


def _operations():
    schema = app.openapi()
    return schema, [
        (path, method.upper(), operation)
        for path, path_item in schema["paths"].items()
        for method, operation in path_item.items()
        if method in {"get", "post", "put", "patch", "delete"}
        and path.startswith("/api/v1/")
    ]


def test_route_inventory_covers_all_api_operations():
    schema, operations = _operations()
    inventory = build_route_inventory(app)
    assert len(inventory) == len(operations)
    assert {(item["method"], item["path"]) for item in inventory} == {
        (method, path) for path, method, _ in operations
    }
    assert all(item["endpoint"] and item["status_code"] for item in inventory)
    assert all(item["tags"] for item in inventory)


def test_success_responses_are_non_empty_and_currently_enveloped():
    _, operations = _operations()
    for path, method, operation in operations:
        responses = operation["responses"]
        assert responses, (method, path)
        assert any(response.get("content") for response in responses.values()), (method, path)
        success = responses.get("201") or responses.get("200")
        assert success is not None, (method, path)
        assert success.get("content"), (method, path)


def test_public_json_reads_use_operation_specific_response_models():
    _, operations = _operations()
    public_reads = [
        (path, operation)
        for path, method, operation in operations
        if method == "GET"
        and path.startswith("/api/v1/public/")
        and not path.endswith("/stream")
        and "application/json" in operation["responses"].get("200", {}).get("content", {})
    ]
    assert public_reads
    for path, operation in public_reads:
        success = operation["responses"].get("200")
        schema = success["content"]["application/json"]["schema"]
        assert schema.get("$ref", "").startswith("#/components/schemas/ApiResponse_"), path
        assert "SuccessEnvelope" not in schema.get("$ref", ""), path


def test_bidder_and_financial_json_operations_use_operation_specific_models():
    _, operations = _operations()
    selected = [
        (path, method, operation)
        for path, method, operation in operations
        if (path.startswith("/api/v1/me/") or path.startswith("/api/v1/auth/bidder/"))
        and not path.endswith("/stream")
        and "application/json" in operation.get("responses", {}).get("200", operation.get("responses", {}).get("201", {})).get("content", {})
    ]
    assert selected
    for path, method, operation in selected:
        responses = operation["responses"]
        success = responses.get("200") or responses.get("201")
        schema = success["content"]["application/json"]["schema"]
        assert schema.get("$ref") and "SuccessEnvelope" not in schema["$ref"], (method, path)
        assert "SuccessEnvelope" not in schema.get("$ref", ""), (method, path)


def test_staff_admin_and_yard_json_operations_use_operation_specific_models():
    _, operations = _operations()
    selected = [
        (path, method, operation)
        for path, method, operation in operations
        if (path.startswith("/api/v1/admin/") or path.startswith("/api/v1/yard/"))
        and not path.endswith(".csv")
        and not path.endswith("/stream")
        and "application/json" in operation.get("responses", {}).get("200", operation.get("responses", {}).get("201", {})).get("content", {})
    ]
    assert selected
    for path, method, operation in selected:
        responses = operation["responses"]
        success = responses.get("200") or responses.get("201")
        schema = success["content"]["application/json"]["schema"]
        assert schema.get("$ref") and "SuccessEnvelope" not in schema["$ref"], (method, path)


def test_system_and_streaming_operations_have_final_media_types():
    schema, _ = _operations()
    health = schema["paths"]["/health"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    hook = schema["paths"]["/api/v1/hooks/mpesa"]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert health.get("$ref") == "#/components/schemas/HealthResponse"
    assert hook.get("$ref") == "#/components/schemas/HookResponse"
    for path in (
        "/api/v1/public/lots/{lot_id}/stream",
        "/api/v1/public/auctions/{auction_id}/stream",
        "/api/v1/me/stream",
    ):
        content = schema["paths"][path]["get"]["responses"]["200"]["content"]
        assert set(content) == {"text/event-stream"}


def test_cross_cutting_contract_is_present():
    schema, operations = _operations()
    assert {"BearerBidder", "BearerStaff"} <= set(schema["components"]["securitySchemes"])
    paths = {(method, path) for path, method, _ in operations}
    assert REPLAY_SENSITIVE <= paths
    for path, method, operation in operations:
        assert "security" in operation, (method, path)
        if path.startswith("/api/v1/me/"):
            assert operation["security"] == [{"BearerBidder": []}]
        if path.startswith("/api/v1/admin/"):
            assert operation["security"] == [{"BearerStaff": []}]


def test_representative_fixtures_are_runtime_envelopes():
    for name, payload in REPRESENTATIVE_SUCCESS_PAYLOADS.items():
        assert set(payload) == {"data"}, name
        assert payload["data"] is not None, name


def test_openapi_does_not_contain_sensitive_field_markers():
    document = json.dumps(app.openapi()).lower()
    for marker in SENSITIVE_FIELD_MARKERS:
        assert f'"{marker}' not in document


def test_bidder_contract_operations_have_typed_success_and_error_sets():
    schema, operations = _operations()
    for path, method, operation in operations:
        if not (path.startswith("/api/v1/me/") or path.startswith("/api/v1/auth/bidder/")):
            continue
        if path.endswith("/stream"):
            continue
        success = operation["responses"].get("201") or operation["responses"].get("200")
        assert success["content"]["application/json"]["schema"].get("$ref"), (method, path)
        assert "HTTPValidationError" not in json.dumps(operation)
        assert "SuccessEnvelope" not in json.dumps(operation)
        if path.startswith("/api/v1/auth/bidder/"):
            assert {code for code in operation["responses"] if code in {"401", "403"}} == set(), (method, path)
        else:
            assert operation["security"] == [{"BearerBidder": []}], (method, path)


def test_checked_in_openapi_artifact_is_present():
    artifact = Path(__file__).parents[1] / "docs" / "openapi.json"
    assert artifact.exists()
    assert json.loads(artifact.read_text(encoding="utf-8"))["openapi"].startswith("3.")


def test_checked_in_openapi_artifact_matches_fresh_export():
    artifact = Path(__file__).parents[1] / "docs" / "openapi.json"
    expected = json.dumps(app.openapi(), indent=2, default=json_default)
    assert artifact.read_text(encoding="utf-8") == expected
