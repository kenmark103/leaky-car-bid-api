"""OpenAPI contract extensions shared by the application.

The API deliberately uses a small JSON response helper instead of returning
Pydantic objects directly.  This module gives that runtime envelope an
explicit, reusable OpenAPI representation and adds the cross-cutting
authentication, error, and replay-safety contract in one place.
"""

from __future__ import annotations

from typing import Any

from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute

REPLAY_SENSITIVE = {
    ("POST", "/api/v1/me/lots/{lot_id}/bids"),
    ("POST", "/api/v1/me/deposits"),
    ("POST", "/api/v1/me/deposits/{deposit_id}/mpesa"),
    ("POST", "/api/v1/me/payments/bank-transfers"),
    ("POST", "/api/v1/me/sales/{sale_id}/payment-intents"),
    ("POST", "/api/v1/me/refunds"),
    ("POST", "/api/v1/admin/bank-transfers/{transfer_id}/match"),
    ("POST", "/api/v1/admin/bank-transfers/{transfer_id}/confirm"),
    ("POST", "/api/v1/admin/refunds/{refund_id}/payout"),
}


def build_route_inventory(app) -> list[dict[str, Any]]:
    """Return a stable, reviewable inventory of application operations.

    This is deliberately metadata-only. It does not execute handlers or
    query the database, which makes it useful for contract tests and later
    response-model migrations.
    """
    inventory: list[dict[str, Any]] = []

    def walk(routes, prefix: str = "") -> None:
        for route in routes:
            included_router = getattr(route, "original_router", None)
            if included_router is not None:
                include_context = getattr(route, "include_context", None)
                walk(included_router.routes, prefix + (getattr(include_context, "prefix", "") if include_context else ""))
                continue
            if not isinstance(route, APIRoute) or not (prefix + route.path).startswith("/api/v1/"):
                continue
            path = prefix + route.path
            for method in sorted(route.methods or []):
                body_type = getattr(getattr(route, "body_field", None), "type_", None)
                inventory.append(
                    {
                        "method": method,
                        "path": path,
                        "tags": list(route.tags or []),
                        "endpoint": f"{route.endpoint.__module__}.{route.endpoint.__qualname__}",
                        "request_model": getattr(body_type, "__name__", None),
                        "response_model": getattr(route.response_model, "__name__", None),
                        "status_code": route.status_code or 200,
                    }
                )

    walk(app.routes)
    return sorted(inventory, key=lambda item: (item["path"], item["method"]))


def _error_response(description: str, schema_ref: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": {"$ref": schema_ref},
                "examples": {
                    "error": {
                        "summary": "Stable error envelope",
                        "value": {
                            "error": {
                                "code": "request_error",
                                "message": description,
                                "details": {},
                                "request_id": "00000000-0000-0000-0000-000000000000",
                            }
                        },
                    }
                },
            }
        },
    }


def build_openapi(app) -> dict[str, Any]:
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    components = schema.setdefault("components", {})
    schemas = components.setdefault("schemas", {})
    schemas.update(
        {
            "SuccessEnvelope": {
                "type": "object",
                "description": "Successful API response.",
                "required": ["data"],
                "properties": {
                    "data": {
                        "description": "Operation result. Its shape is operation-specific.",
                        "oneOf": [
                            {"type": "object"},
                            {"type": "array", "items": {}},
                            {"type": "string"},
                            {"type": "number"},
                            {"type": "boolean"},
                            {"type": "null"},
                        ],
                    }
                },
            },
            "Pagination": {
                "type": "object",
                "required": ["next_cursor"],
                "properties": {
                    "next_cursor": {"type": "string", "nullable": True},
                },
            },
            "ErrorEnvelope": {
                "type": "object",
                "required": ["error"],
                "properties": {
                    "error": {
                        "type": "object",
                        "required": ["code", "message", "details", "request_id"],
                        "properties": {
                            "code": {"type": "string"},
                            "message": {"type": "string"},
                            "details": {},
                            "request_id": {"type": "string", "nullable": True},
                        },
                    }
                },
            },
        }
    )
    components["securitySchemes"] = {
        "BearerBidder": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "JWT access token issued by the configured bidder OIDC realm.",
        },
        "BearerStaff": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "JWT access token issued by the configured staff OIDC realm. Permissions are enforced server-side.",
        },
    }

    error_refs = {
        "401": _error_response("Missing, expired, or invalid authentication.", "#/components/schemas/ErrorEnvelope"),
        "403": _error_response("Authenticated but not allowed to perform this operation.", "#/components/schemas/ErrorEnvelope"),
        "404": _error_response("The resource does not exist or is not accessible.", "#/components/schemas/ErrorEnvelope"),
        "409": _error_response("The request conflicts with current state or an earlier idempotent request.", "#/components/schemas/ErrorEnvelope"),
        "422": _error_response("Request validation failed.", "#/components/schemas/ErrorEnvelope"),
        "429": _error_response("The request was rate limited.", "#/components/schemas/ErrorEnvelope"),
        "500": _error_response("The server could not complete the request.", "#/components/schemas/ErrorEnvelope"),
    }

    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            method_upper = method.upper()
            protected_bidder = path.startswith("/api/v1/me/")
            protected_staff = any(path.startswith(prefix) for prefix in ("/api/v1/admin/", "/api/v1/yard/", "/api/v1/gate/"))
            if path in {"/api/v1/auth/staff/me", "/api/v1/auth/staff/logout"} or path.startswith("/api/v1/auth/staff/sessions") or path.startswith("/api/v1/auth/staff/mfa/"):
                protected_staff = True
            if protected_bidder:
                operation["security"] = [{"BearerBidder": []}]
            elif protected_staff:
                operation["security"] = [{"BearerStaff": []}]
            else:
                operation["security"] = []
                if path.startswith("/api/v1/hooks/"):
                    operation["description"] = (operation.get("description", "") + " Hook authentication uses the provider signature; bearer authentication is not used.").strip()

            success_code = str(operation.get("responses", {}).get("201", {}) and 201 or 200)
            success = operation.setdefault("responses", {}).setdefault(success_code, {"description": "Successful response"})
            success.setdefault("description", "Successful response")
            success.setdefault("content", {})
            if path.endswith("/stream"):
                success["content"] = {
                    "text/event-stream": {
                        "schema": {"type": "string", "description": "Server-sent event stream."}
                    }
                }
            elif not success["content"]:
                # Ordinary JSON routes must already have an explicit
                # operation-specific response model at registration time.
                # Leave special responses untouched instead of inventing a
                # generic schema fallback.
                success["content"] = {}

            if protected_bidder or protected_staff:
                operation["responses"].setdefault("401", error_refs["401"])
                operation["responses"].setdefault("403", error_refs["403"])
            if "{" in path:
                operation["responses"].setdefault("404", error_refs["404"])
            # FastAPI adds its default HTTPValidationError for request/query
            # validation.  Replace it everywhere so the published contract
            # matches the runtime validation handler's stable envelope.
            operation["responses"]["422"] = error_refs["422"]
            if method_upper != "GET" and (protected_bidder or protected_staff):
                operation["responses"].setdefault("409", error_refs["409"])
            operation["responses"].setdefault("429", error_refs["429"])
            operation["responses"].setdefault("500", error_refs["500"])

            if (method_upper, path) in REPLAY_SENSITIVE:
                params = operation.setdefault("parameters", [])
                if not any(p.get("name") == "Idempotency-Key" for p in params):
                    params.append(
                        {
                            "name": "Idempotency-Key",
                            "in": "header",
                            "required": True,
                            "description": "Stable client key for safe retries. Reuse returns the original result; conflicting reuse is rejected with 409.",
                            "schema": {"type": "string", "maxLength": 200},
                        }
                    )
                operation["description"] = (operation.get("description", "") + " Retries with the same Idempotency-Key return the original result; conflicting reuse returns 409.").strip()
    # Every JSON business operation now has an operation-specific response
    # model.  Do not publish the historical generic envelope as a fallback
    # component for generated clients to consume.
    schemas.pop("SuccessEnvelope", None)
    return schema
