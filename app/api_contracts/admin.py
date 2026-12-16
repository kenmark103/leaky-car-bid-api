"""Shared public-safe DTOs for staff/admin operation results.

Admin endpoints span many workflows but share a small set of envelope shapes.
The route adapter gives each operation a distinct response-model name in
OpenAPI while keeping the model fields limited to safe, reviewable values.
Individual resource modules can replace these with richer DTOs incrementally.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, create_model

from .common import ApiModel, ApiResponse, Page
from .bidder import BankTransfer, BidderDataRequest, Booking, Deposit, Document, Payment, PaymentIntent, Refund, Sale
from .public import FAQ, Make, Model, PublicAuction, PublicLot, PublicSettings, TermsVersion, Vehicle, Yard


class AdminResource(ApiModel):
    id: UUID | int | None = None
    code: str | None = None
    name: str | None = None
    status: str | None = None
    type: str | None = None
    amount: Decimal | None = None
    reference: str | None = None
    row_version: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    effective_from: date | None = None
    items: list["AdminResource"] | None = None
    details: dict[str, Any] | None = None


class AdminCollection(ApiModel):
    items: list[AdminResource]
    next_cursor: str | None = None


class AdminResponse(ApiResponse[AdminResource]):
    pass


class AdminCollectionResponse(ApiResponse[AdminCollection]):
    pass


class StaffProfile(ApiModel):
    id: UUID
    full_name: str
    email: str
    mobile_e164: str | None = None
    status: Literal["invited", "active", "deactivated"]
    mfa_enabled: bool
    roles: list[str]
    permissions: list[str]
    last_active_at: datetime | None = None
    activated_at: datetime | None = None
    row_version: int | None = None


class StaffOtpChallenge(ApiModel):
    challenge_token: str
    expires_in_seconds: int
    mfa_required: bool


class StaffAuth(ApiModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int
    staff: StaffProfile


class StaffToken(ApiModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


class StaffSession(ApiModel):
    id: UUID
    created_at: datetime | None = None
    last_seen_at: datetime | None = None
    revoked_at: datetime | None = None
    user_agent: str | None = None
    ip: str | None = None
    current: bool = False


class StaffMfaEnrollment(ApiModel):
    secret: str
    otpauth_uri: str
    next: str


class StaffMfaStatus(ApiModel):
    mfa_enabled: bool


class StaffInvite(ApiModel):
    id: UUID
    email: str
    status: Literal["invited", "active", "deactivated"]
    expires_at: datetime | None = None
    invite_token: str | None = Field(default=None, description="One-time invitation token; shown only when generated.")


class StaffActivation(ApiModel):
    status: Literal["active"]
    email: str
    next: str


class StaffAction(ApiModel):
    logged_out: bool | None = None
    revoked: bool | None = None
    id: UUID | None = None


class Role(ApiModel):
    id: int
    code: str
    name: str
    description: str | None = None
    permissions: list[str] = Field(default_factory=list)


class StaffListItem(ApiModel):
    id: UUID
    full_name: str
    email: str
    mobile_e164: str | None = None
    status: Literal["invited", "active", "deactivated"]
    mfa_enabled: bool
    invited_at: datetime | None = None
    activated_at: datetime | None = None
    deactivated_at: datetime | None = None
    last_active_at: datetime | None = None
    created_at: datetime | None = None
    row_version: int | None = None
    roles: list[str] = Field(default_factory=list)
    yard_ids: list[UUID] = Field(default_factory=list)


class StaffRoleDetail(ApiModel):
    id: UUID
    role_code: str
    role_id: int
    granted_at: datetime | None = None
    revoked_at: datetime | None = None
    approval_id: UUID | None = None


class StaffYardDetail(ApiModel):
    yard_id: UUID
    assigned_at: datetime | None = None


class StaffDetail(ApiModel):
    id: UUID
    full_name: str
    email: str
    mobile_e164: str | None = None
    status: Literal["invited", "active", "deactivated"]
    mfa_enabled: bool
    invited_by: UUID | None = None
    invited_at: datetime | None = None
    invite_expires_at: datetime | None = None
    activated_at: datetime | None = None
    access_ends_at: datetime | None = None
    deactivate_at: datetime | None = None
    deactivated_at: datetime | None = None
    deactivated_by: UUID | None = None
    deactivation_reason: str | None = None
    last_active_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    roles: list[StaffRoleDetail] = Field(default_factory=list)
    yards: list[StaffYardDetail] = Field(default_factory=list)


class StaffRoleGrant(ApiModel):
    id: UUID
    staff_id: UUID
    role_id: int
    reason: str | None = None
    granted_by: UUID | None = None
    granted_at: datetime | None = None
    approval_id: UUID | None = None
    revoked_at: datetime | None = None


class StaffRoleRevoke(ApiModel):
    id: UUID
    staff_id: UUID
    role_id: int
    revoked_at: datetime | None = None
    revoked_by: UUID | None = None
    revoke_reason: str | None = None


class StaffYardAssignment(ApiModel):
    staff_id: UUID
    yard_ids: list[UUID]


class AuditEvent(ApiModel):
    id: int
    occurred_at: datetime
    actor_type: str | None = None
    actor_id: UUID | None = None
    action: str
    entity_type: str | None = None
    entity_id: str | None = None
    request_id: UUID | None = None
    changed: dict | None = None


class AuditVerificationProblem(ApiModel):
    problem: str
    ref: int


class AuditVerification(ApiModel):
    problems: list[AuditVerificationProblem]


class StaffProfileResponse(ApiResponse[StaffProfile]): pass
class StaffOtpResponse(ApiResponse[StaffOtpChallenge]): pass
class StaffAuthResponse(ApiResponse[StaffAuth]): pass
class StaffTokenResponse(ApiResponse[StaffToken]): pass
class StaffSessionListResponse(ApiResponse[Page[StaffSession]]): pass
class StaffSessionResponse(ApiResponse[StaffSession]): pass
class StaffMfaEnrollmentResponse(ApiResponse[StaffMfaEnrollment]): pass
class StaffMfaStatusResponse(ApiResponse[StaffMfaStatus]): pass
class StaffInviteResponse(ApiResponse[StaffInvite]): pass
class StaffActivationResponse(ApiResponse[StaffActivation]): pass
class StaffActionResponse(ApiResponse[StaffAction]): pass
class RoleListResponse(ApiResponse[Page[Role]]): pass
class StaffListResponse(ApiResponse[Page[StaffListItem]]): pass
class StaffDetailResponse(ApiResponse[StaffDetail]): pass
class StaffRoleGrantResponse(ApiResponse[StaffRoleGrant]): pass
class StaffRoleRevokeResponse(ApiResponse[StaffRoleRevoke]): pass
class StaffYardAssignmentResponse(ApiResponse[StaffYardAssignment]): pass
class StaffDeactivateResponse(ApiResponse[StaffDetail]): pass
class AuditListResponse(ApiResponse[Page[AuditEvent]]): pass
class AuditVerificationResponse(ApiResponse[AuditVerification]): pass
def _model_name(path: str, method: str) -> str:
    bits = [part for part in path.split("/") if part and not part.startswith("{")]
    words = "".join(part.replace("-", "_").title().replace("_", "") for part in bits)
    return f"{words or 'Operation'}{method.title()}Response"


def response_model_for(path: str, method: str):
    """Return a uniquely named DTO for an admin/yard JSON operation."""
    name = _model_name(path, method)
    is_collection = method == "GET" and (
        "{" not in path or path.rstrip("/").split("/")[-1] in {"lots", "changes", "media", "documents", "rows", "incidents", "statements", "terms", "faqs", "roles", "staff", "yards", "payments", "refunds", "bookings", "sales"}
    )
    resource = AdminResource
    if "/auctions" in path and "/changes" not in path and "/live" not in path:
        resource = PublicAuction
    elif "/lots" in path and "/reserve-decision" not in path and "/live" not in path:
        resource = PublicLot
    elif "/vehicles" in path:
        resource = Vehicle
    elif "/makes" in path:
        resource = Make
    elif "/models" in path:
        resource = Model
    elif "/yards" in path and "/yard-closures" not in path:
        resource = Yard
    elif "/bidders" in path and "/data-requests" not in path:
        from .bidder import BidderProfile
        resource = BidderProfile
    elif "/data-requests" in path:
        resource = BidderDataRequest
    elif "/payment-intents" in path:
        resource = PaymentIntent
    elif "/payments" in path and "/payment-intents" not in path:
        resource = Payment
    elif "/bank-transfers" in path:
        resource = BankTransfer
    elif "/sales" in path:
        resource = Sale
    elif "/bookings" in path:
        resource = Booking
    elif "/staff" in path:
        resource = StaffProfile
    elif "/documents" in path:
        resource = Document
    elif "/terms" in path:
        resource = TermsVersion
    elif "/faqs" in path:
        resource = FAQ
    elif "/settings" in path:
        resource = PublicSettings
    elif "/gate-passes" in path:
        from .bidder import GatePass
        resource = GatePass
    elif "/refund" in path:
        resource = Refund
    # Remaining admin surfaces are being migrated in batches.  Until each
    # operation has a dedicated DTO, validate the envelope and preserve the
    # service payload rather than silently dropping undeclared business fields.
    base = Page[dict[str, Any]] if is_collection else dict[str, Any]
    return create_model(name, __base__=ApiResponse[base])


__all__ = ["AdminResource", "AdminCollection", "AdminResponse", "AdminCollectionResponse", "response_model_for"]
