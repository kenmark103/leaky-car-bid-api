import logging
import re
from typing import Any

logger = logging.getLogger("leakeybid.errors")


class DomainError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details if details is not None else {}


def not_found(message: str = "Not found") -> DomainError:
    return DomainError(404, "not_found", message)


def forbidden(message: str = "Forbidden") -> DomainError:
    return DomainError(403, "forbidden", message)


def unauthorized(message: str = "Authentication required") -> DomainError:
    return DomainError(401, "unauthorized", message)


def conflict(code: str, message: str, details: Any = None) -> DomainError:
    return DomainError(409, code, message, details)


def unprocessable(code: str, message: str, details: Any = None) -> DomainError:
    return DomainError(422, code, message, details)


_DB_RULES: list[tuple[str, str, int]] = [
    (r"no gate pass", "gate_pass_refused", 409),
    (r"still owed", "gate_pass_refused", 409),
    (r"deposit refunds wait", "refund_not_allowed", 409),
    (r"still backs a leading bid", "deposit_held", 409),
    (r"still owes on a lot", "refund_not_allowed", 409),
    (r"nothing left on deposit", "nothing_to_refund", 409),
    (r"already in progress", "refund_in_progress", 409),
    (r"retry only after", "refund_retry_not_confirmed", 409),
    (r"payment .* is already reversed", "already_reversed", 409),
    (r"allocation .* is already reversed", "already_reversed", 409),
    (r"idempotency key .* was already used", "idempotency_conflict", 409),
    (r"approval .* was already used|approval already used|code already used|already used", "approval_used", 409),
    (r"nobody can approve their own request", "self_approval_forbidden", 403),
    (r"approval .* expired|request expired", "approval_expired", 409),
    (r"approval .* was given for different values", "approval_values_mismatch", 409),
    (r"approval .* was given for something else", "approval_subject_mismatch", 409),
    (r"approval .* is not a .* request", "approval_invalid", 409),
    (r"approval .* is .*, not approved", "approval_not_approved", 409),
    (r"needs .* approvals", "approval_incomplete", 409),
    (r"this needs an approved", "approval_required", 409),
    (r"approver is not allowed", "approver_not_allowed", 403),
    (r"approval request is already", "approval_closed", 409),
    (r"approval request cannot be changed", "approval_locked", 409),
    (r"must say what is being approved|must include", "approval_payload_invalid", 422),
    (r"reviewed by someone other", "reviewer_not_creator", 409),
    (r"only a draft auction can be published|an auction needs at least one scheduled lot|lots can only be|only a scheduled lot can be edited|only an active lot can be withdrawn", "invalid_state", 409),
    (r"lot was changed by someone else", "stale_version", 409),
    (r"auction is already|auction is .* and cannot open", "invalid_state", 409),
    (r"lot_ids (must|need)", "invalid_state", 409),
    (r"^deposit not found$|^payment intent not found$|^bidder not found$", "not_found", 404),
    (r"^deposit tier not found$", "invalid_reference", 422),
    (r"deposit deadline has passed", "deposit_deadline_passed", 409),
    (r"^auction is .* and cannot take deposits$|^this deposit is not an M-Pesa deposit$|^deposit is .* and cannot be paid again$|^deposit amount is not set$", "invalid_state", 409),
    (r"^payment method .* is not accepted|^invalid payment method$|^deposit tier does not apply to this auction$", "invalid_value", 422),
    (r"^an M-Pesa mobile number is required$|^mobile number must be in international E.164 format$", "validation_failed", 422),
    (r"lot number is required|sequence must be|opening bid must be|scheduled close time is required|a reason is required to withdraw", "validation_failed", 422),
    (r"auction not found|lot not found", "not_found", 404),
    (r"allocation of .* is more than", "insufficient_funds", 409),
    (r"M-Pesa paid .* but .* was requested", "amount_mismatch", 422),
    (r"lot .* is not ready to close", "lot_not_ready", 409),
    (r"auction .* is .*, not live", "auction_not_live", 409),
    (r"transfer is already", "invalid_state", 409),
    (r"only money in on the statement", "invalid_value", 422),
    (r"statement line is already matched", "already_matched", 409),
    (r"match this transfer", "match_required", 409),
    (r"this yard takes no bookings", "yard_not_bookable", 422),
    (r"deposits are not available for onsite auctions|online bidding is disabled for onsite auction", "online_bidding_disabled", 409),
    (r"capture revision is older than the latest approved capture", "stale_capture", 409),
    (r"a sign-in code cannot be changed|attempts only go up", "rule_violation", 409),
    (r"rows are never deleted", "delete_forbidden", 409),
    (r"append-only", "append_only", 409),
    (r"is already set", "already_set", 409),
    (r"change only while their settings version is a draft", "settings_locked", 409),
    (r"journal .* is already posted", "journal_posted", 409),
    (r"does not balance", "journal_unbalanced", 409),
    (r"still holds money or owes money", "bidder_has_balance", 409),
    (r"^no lot ", "not_found", 404),
    (r"^no transfer ", "not_found", 404),
    (r"is not ready|not eligible", "invalid_state", 409),
]


def map_db_error(exc: Exception) -> DomainError:
    orig = getattr(exc, "orig", exc)
    name = orig.__class__.__name__
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    message = getattr(orig, "message", None) or str(orig)
    if "UniqueViolation" in name or sqlstate == "23505":
        return DomainError(409, "already_exists", "That record already exists", {"constraint": getattr(orig, "constraint_name", None)})
    if "ForeignKeyViolation" in name or sqlstate == "23503":
        return DomainError(422, "invalid_reference", "A referenced record does not exist", {"constraint": getattr(orig, "constraint_name", None)})
    if "CheckViolation" in name or "NotNullViolation" in name or sqlstate in ("23502", "23514", "23513"):
        return DomainError(422, "invalid_value", message, {"constraint": getattr(orig, "constraint_name", None)})
    if "InsufficientPrivilege" in name or sqlstate == "42501":
        logger.error("database privilege denied: %s", message)
        return DomainError(403, "forbidden", "This operation is not permitted")
    if "RaiseError" in name or sqlstate == "P0001":
        for pattern, code, status in _DB_RULES:
            if re.search(pattern, message, re.IGNORECASE):
                return DomainError(status, code, message)
        return DomainError(409, "rule_violation", message)
    if sqlstate and str(sqlstate).startswith("22"):
        return DomainError(422, "invalid_value", message)
    if sqlstate == "40001":
        return DomainError(409, "conflict", "Please retry")
    if "InvalidTextRepresentation" in name or "DataError" in name:
        return DomainError(422, "invalid_value", message)
    return DomainError(500, "internal_error", "Internal server error")
