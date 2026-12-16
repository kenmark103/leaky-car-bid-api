from app.api_contracts.admin import response_model_for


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
