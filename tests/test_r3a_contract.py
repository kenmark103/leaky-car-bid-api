import json
import re
from pathlib import Path

from app.main import app
from app.core.openapi import build_route_inventory


STAFF_AUTH = {
    "/api/v1/auth/staff/login",
    "/api/v1/auth/staff/login/verify",
    "/api/v1/auth/staff/activate",
    "/api/v1/auth/staff/refresh",
    "/api/v1/auth/staff/logout",
    "/api/v1/auth/staff/me",
    "/api/v1/auth/staff/mfa/enroll",
    "/api/v1/auth/staff/mfa/verify",
    "/api/v1/auth/staff/sessions",
    "/api/v1/auth/staff/sessions/{session_id}/revoke",
}

ADMIN = {
    "/api/v1/admin/roles",
    "/api/v1/admin/staff",
    "/api/v1/admin/staff/{staff_id}",
    "/api/v1/admin/staff/{staff_id}/roles",
    "/api/v1/admin/staff/{staff_id}/roles/{role_code}/revoke",
    "/api/v1/admin/staff/{staff_id}/yards",
    "/api/v1/admin/staff/{staff_id}/deactivate",
    "/api/v1/admin/audit",
    "/api/v1/admin/audit/verify",
}


def _operations():
    return {
        (item["method"], item["path"]): item
        for item in build_route_inventory(app)
        if item["path"] in STAFF_AUTH | ADMIN
    }


def test_r3a_operations_have_explicit_typed_success_models():
    operations = _operations()
    assert {path for _, path in operations} == STAFF_AUTH | ADMIN
    for key, item in operations.items():
        assert item["response_model"], key
        assert item["response_model"] != "AdminResource", key


def test_r3a_openapi_security_and_error_envelopes():
    schema = app.openapi()
    for path in STAFF_AUTH | ADMIN:
        for operation in (value for method, value in schema["paths"][path].items() if method in {"get", "post", "put"}):
            if path in {
            "/api/v1/auth/staff/login",
            "/api/v1/auth/staff/login/verify",
            "/api/v1/auth/staff/activate",
            "/api/v1/auth/staff/refresh",
            }:
                assert operation["security"] == []
                assert {"401", "422"} <= set(operation["responses"])
            elif path.startswith("/api/v1/auth/staff/"):
                assert operation["security"] == [{"BearerStaff": []}]
                assert {"401", "403", "422"} <= set(operation["responses"])
            else:
                assert operation["security"] == [{"BearerStaff": []}]
                assert {"401", "403", "422"} <= set(operation["responses"])
            success = operation["responses"].get("201", operation["responses"].get("200"))
            assert success["content"]["application/json"]["schema"]["$ref"].startswith("#/components/schemas/")
            assert "HTTPValidationError" not in json.dumps(operation)


def test_r3a_openapi_has_no_sensitive_staff_fields():
    schemas = app.openapi()["components"]["schemas"]
    for schema_name in ("StaffOtpChallenge", "StaffInvite", "StaffSession", "StaffMfaEnrollment"):
        fields = json.dumps(schemas[schema_name]).lower()
        assert "invite_token_hash" not in fields
        assert "mfa_secret_enc" not in fields
        assert "refresh_token_hash" not in fields
        assert "raw_provider_payload" not in fields
    assert "dev_code" not in json.dumps(schemas["StaffOtpChallenge"]).lower()


def test_r3a_security_schemes_are_bearer_jwt():
    schemes = app.openapi()["components"]["securitySchemes"]
    assert schemes["BearerStaff"] == {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": "JWT issued for an active staff session. Permissions are enforced server-side.",
    }


def test_r3a_staff_status_literals_match_database_check():
    sql = Path(__file__).parents[1].joinpath("db", "LeakeyBid_schema.sql").read_text(encoding="utf-8")
    match = re.search(r"status\s+text\s+NOT NULL CHECK \(status IN \(([^)]*)\)\)", sql)
    assert match
    assert set(re.findall(r"'([^']+)'", match.group(1))) == {"invited", "active", "deactivated"}


def test_r3a_audit_verify_shape_matches_sql_function():
    sql = Path(__file__).parents[1].joinpath("db", "LeakeyBid_schema.sql").read_text(encoding="utf-8")
    assert "audit.verify() RETURNS TABLE (problem text, ref bigint)" in sql
    schema = app.openapi()["components"]["schemas"]["AuditVerificationProblem"]
    assert set(schema["properties"]) == {"problem", "ref"}


def test_r3a_inventory_has_nineteen_paths_and_twenty_operations():
    operations = _operations()
    assert len({path for _, path in operations}) == 19
    assert len(operations) == 20
