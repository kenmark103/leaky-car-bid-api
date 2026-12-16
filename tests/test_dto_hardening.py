from app.api_contracts.admin import (
    AdminConditionItem,
    AdminDamagePoint,
    AdminIncident,
    AdminLiveAuctionSnapshot,
    AdminLiveLotSnapshot,
    AdminMedia,
    ApprovalRequest,
    ApprovalType,
    AuctionChange,
    AuctionChangeAction,
    ConsignorStatement,
    ImportBatch,
    ImportRow,
    LiveAction,
    NotificationTemplate,
    ReconciliationPage,
    ReportOverview,
    ReserveDecision,
    YardClosure,
    response_model_for,
)
from app.main import app


def _data_schema(path: str, method: str = "GET") -> dict:
    schema = response_model_for(path, method).model_json_schema()
    return schema["properties"]["data"]


def test_sensitive_admin_families_use_field_level_dtos():
    assert "Page_AdminBidder_" in _data_schema("/api/v1/admin/bidders")["$ref"]
    assert "Page_AdminDocument_" in _data_schema("/api/v1/admin/documents")["$ref"]
    assert "AdminConsignor" in _data_schema("/api/v1/admin/consignors/{consignor_id}")["$ref"]
    assert "Page_AdminFinancialResource_" in _data_schema("/api/v1/admin/payments")["$ref"]
    assert "AdminAuction" in _data_schema("/api/v1/admin/auctions")["$ref"]
    assert "AdminLot" in _data_schema("/api/v1/admin/lots/{lot_id}")["$ref"]
    assert "AdminListing" in _data_schema("/api/v1/admin/listings/{listing_id}")["$ref"]


def test_sensitive_dto_schemas_do_not_declare_secret_storage_fields():
    for path in (
        "/api/v1/admin/bidders",
        "/api/v1/admin/documents",
        "/api/v1/admin/consignors/{consignor_id}",
        "/api/v1/admin/payments",
    ):
        schema_text = str(response_model_for(path, "GET").model_json_schema())
        for forbidden in ("account_number_enc", "storage_key", "sha256", "id_number_enc", "id_number_hash"):
            assert forbidden not in schema_text


def test_admin_yard_contract_has_no_transition_models():
    schema = app.openapi()
    component_names = set(schema["components"]["schemas"])
    assert not any(name == "AdminResource" or name.startswith("Page_AdminResource") for name in component_names)
    assert "SuccessEnvelope" not in component_names
    for path, path_item in schema["paths"].items():
        if not (path.startswith("/api/v1/admin/") or path.startswith("/api/v1/yard/")):
            continue
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"} or path.endswith(".csv"):
                continue
            success = operation["responses"].get("201") or operation["responses"].get("200")
            ref = success["content"]["application/json"]["schema"].get("$ref", "")
            assert ref.startswith("#/components/schemas/")
            assert "AdminResource" not in ref
            assert "SuccessEnvelope" not in ref


def test_new_admin_dtos_validate_repository_payload_families():
    payloads = [
        (ApprovalType, {"code": "reserve_change", "required_approvals": 2, "bound_columns": {"reserve": "reserve_amount"}}),
        (ApprovalRequest, {"id": "00000000-0000-0000-0000-000000000001", "type": "reserve_change", "payload_before": {}, "payload_after": {}, "steps": []}),
        (YardClosure, {"id": "00000000-0000-0000-0000-000000000002", "yard_id": "00000000-0000-0000-0000-000000000003", "date": "2026-01-01", "bookings_moved": 0}),
        (AdminMedia, {"id": "00000000-0000-0000-0000-000000000004", "listing_id": "00000000-0000-0000-0000-000000000005", "kind": "photo", "mime_type": "image/jpeg"}),
        (AdminDamagePoint, {"id": "00000000-0000-0000-0000-000000000006", "listing_id": "00000000-0000-0000-0000-000000000005", "number": 1, "view": "front", "x_pct": "10.00", "y_pct": "20.00"}),
        (AdminConditionItem, {"id": "00000000-0000-0000-0000-000000000007", "listing_id": "00000000-0000-0000-0000-000000000005", "kind": "missing", "text": "Spare wheel"}),
        (ImportBatch, {"id": "00000000-0000-0000-0000-000000000008", "rows_total": 1, "rows_ready": 1, "status": "checked", "column_mapping": {}}),
        (ImportRow, {"id": "00000000-0000-0000-0000-000000000009", "batch_id": "00000000-0000-0000-0000-000000000008", "row_number": 1, "status": "ready"}),
        (AuctionChange, {"id": "00000000-0000-0000-0000-000000000010", "auction_id": "00000000-0000-0000-0000-000000000011", "kind": "reschedule", "status": "pending"}),
        (AdminIncident, {"id": "00000000-0000-0000-0000-000000000012", "auction_id": "00000000-0000-0000-0000-000000000011", "status": "paused", "lots": []}),
        (ReserveDecision, {"id": "00000000-0000-0000-0000-000000000013", "lot_id": "00000000-0000-0000-0000-000000000014", "decision": "accepted"}),
        (AuctionChangeAction, {"auction_change": {}, "approval_request": {}}),
        (AdminLiveAuctionSnapshot, {"type": "auction", "auction": {"id": "00000000-0000-0000-0000-000000000011", "lots": []}, "incidents": []}),
        (AdminLiveLotSnapshot, {"type": "lot", "lot": {"id": "00000000-0000-0000-0000-000000000014"}, "auction": {"id": "00000000-0000-0000-0000-000000000011"}}),
        (LiveAction, {"status": "opened", "auction": {"type": "auction", "auction": {"id": "00000000-0000-0000-0000-000000000011"}}}),
        (ReconciliationPage, {"items": [], "next_cursor": None, "summary": {"unmatched_statement_lines": 0}}),
        (ReportOverview, {"auctions": 1, "lots": 2, "sales": 1, "deposits_held": "100.00", "refunds_due": 0}),
        (NotificationTemplate, {"code": "booking.confirmed", "channel": "sms", "body": "Confirmed"}),
        (ConsignorStatement, {"id": "00000000-0000-0000-0000-000000000015", "status": "draft", "lines": []}),
    ]
    for model, payload in payloads:
        validated = model.model_validate(payload)
        assert validated.model_dump() is not None
        assert "storage_key" not in validated.model_dump_json()
