from typing import Any

MPESA_METHODS = {"mpesa_stk", "paybill"}


def screen_for(method: str, status: str) -> str:
    if method in MPESA_METHODS:
        if status in ("created", "dispatching", "pending"):
            return "waiting_pin"
        if status == "unknown":
            return "checking"
        if status == "succeeded":
            return "cleared"
        return "not_paid"
    if status == "succeeded":
        return "cleared"
    if status in ("failed", "expired", "cancelled"):
        return "not_paid"
    return "awaiting_finance"


def _clean(row: dict[str, Any] | None) -> dict[str, Any]:
    if row is None:
        return {}
    out = dict(row)
    for key in list(out):
        if (
            key in ("raw", "idempotency_key", "callback_token", "source_account_enc")
            or key.endswith("_enc")
            or key.endswith("_hash")
        ):
            out.pop(key, None)
    return out


def intent_view(row: dict[str, Any]) -> dict[str, Any]:
    out = _clean(row)
    out["screen"] = screen_for(str(out.get("method") or ""), str(out.get("status") or ""))
    return out


def payment_view(row: dict[str, Any]) -> dict[str, Any]:
    return _clean(row)


def mpesa_transaction_view(row: dict[str, Any]) -> dict[str, Any]:
    return _clean(row)


def transfer_view(row: dict[str, Any]) -> dict[str, Any]:
    return _clean(row)


def statement_line_view(row: dict[str, Any]) -> dict[str, Any]:
    return _clean(row)


def match_view(row: dict[str, Any]) -> dict[str, Any]:
    return _clean(row)


def sanitize_statement_file(doc: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "owner_type", "owner_id", "kind", "visibility", "filename", "mime_type", "size_bytes", "created_at")
    return {k: doc.get(k) for k in keys}
