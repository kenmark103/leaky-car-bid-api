"""Shared public-safe DTOs for staff/admin operation results.

Admin endpoints span many workflows but share a small set of envelope shapes.
The route adapter gives each operation a distinct response-model name in
OpenAPI while keeping the model fields limited to safe, reviewable values.
Individual resource modules can replace these with richer DTOs incrementally.
"""

from datetime import date, datetime
from datetime import date as Date
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, create_model

from .bidder import (
    BankTransfer,
    BidderDataRequest,
    Booking,
    Deposit,
    Document,
    Payment,
    PaymentIntent,
    Refund,
    Sale,
)
from .common import ApiModel, ApiResponse, Page
from .public import (
    FAQ,
    Make,
    Model,
    PublicAuction,
    PublicLot,
    PublicMedia,
    PublicSettings,
    TermsVersion,
    Vehicle,
    Yard,
)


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


class AdminBidder(ApiModel):
    id: UUID | None = None
    bidder_number: int | None = None
    kind: str | None = None
    full_name: str | None = None
    email: str | None = None
    mobile_e164: str | None = None
    mobile_verified_at: datetime | None = None
    id_type: str | None = None
    id_last4: str | None = None
    id_country: str | None = None
    status: str | None = None
    company_name: str | None = None
    kra_pin: str | None = None
    registration_no: str | None = None
    authorised_person_role: str | None = None
    suspended_at: datetime | None = None
    suspension_reason: str | None = None
    closed_at: datetime | None = None
    close_reason: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminAuction(PublicAuction):
    bank_deposit_deadline: datetime | None = None
    mpesa_deposit_deadline: datetime | None = None
    settings_version_id: UUID | None = None
    settings_version_no: int | None = None
    published_by: UUID | None = None
    cancelled_at: datetime | None = None
    cancelled_by: UUID | None = None
    cancel_reason: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminLot(PublicLot):
    paused_remaining_ms: int | None = None
    reserve_snapshot: Decimal | None = None
    high_bid_id: int | None = None
    high_bidder_id: UUID | None = None
    listing_status: str | None = None
    withdrawn_at: datetime | None = None
    withdrawn_by: UUID | None = None
    withdraw_reason: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    chassis_number: str | None = None
    sale_reason: str | None = None
    runs: str | None = None


class AdminListing(ApiModel):
    id: UUID | None = None
    vehicle_id: UUID | None = None
    consignor_id: UUID | None = None
    consignor_reference: str | None = None
    yard_id: UUID | None = None
    status: str | None = None
    planned_auction_id: UUID | None = None
    sale_reason: str | None = None
    runs: str | None = None
    keys_count: int | None = None
    logbook_status: str | None = None
    mileage_km: int | None = None
    mileage_verified: bool | None = None
    notes_public: str | None = None
    valuation_amount: Decimal | None = None
    reserve_amount: Decimal | None = None
    price_guide_min: Decimal | None = None
    price_guide_max: Decimal | None = None
    deposit_tier_id: UUID | None = None
    open_for_viewings: bool | None = None
    import_row_id: UUID | None = None
    submitted_at: datetime | None = None
    submitted_by: UUID | None = None
    reviewed_at: datetime | None = None
    reviewed_by: UUID | None = None
    review_outcome: str | None = None
    review_note: str | None = None
    missing_shots_approval_id: UUID | None = None
    published_at: datetime | None = None
    published_by: UUID | None = None
    withdrawn_at: datetime | None = None
    withdrawn_by: UUID | None = None
    withdraw_reason: str | None = None
    withdraw_note: str | None = None
    withdraw_document_id: UUID | None = None
    discarded_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    chassis_number: str | None = None
    registration_number: str | None = None
    make_id: int | None = None
    make_name: str | None = None
    model_id: int | None = None
    model_name: str | None = None
    year_of_manufacture: int | None = None
    colour: str | None = None
    body_type: str | None = None
    consignor_name: str | None = None
    yard_name: str | None = None
    media: list[PublicMedia] | None = None
    documents: list["AdminDocument"] | None = None
    reserve_changes: list[dict[str, Any]] | None = None
    blockers: list[dict[str, Any]] | None = None
    permitted_actions: list[str] | None = None


class AdminDocument(ApiModel):
    id: UUID | None = None
    owner_type: str | None = None
    owner_id: UUID | None = None
    kind: str | None = None
    visibility: str | None = None
    filename: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    signed: bool | None = None
    signed_at: datetime | None = None
    supersedes_id: UUID | None = None
    url: str | None = None
    previous_versions: list[dict[str, Any]] | None = None
    newer_versions: list[dict[str, Any]] | None = None
    created_at: datetime | None = None


class AdminCommissionTerm(ApiModel):
    id: UUID | None = None
    consignor_id: UUID | None = None
    rate_pct: Decimal | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    agreement_document_id: UUID | None = None
    status: str | None = None
    approval_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminBankAccount(ApiModel):
    id: UUID | None = None
    consignor_id: UUID | None = None
    bank_name: str | None = None
    branch: str | None = None
    account_name: str | None = None
    account_last4: str | None = None
    letter_document_id: UUID | None = None
    effective_from: date | None = None
    status: str | None = None
    approval_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminConsignor(ApiModel):
    id: UUID | None = None
    name: str | None = None
    contact_name: str | None = None
    email: str | None = None
    phone: str | None = None
    status: str | None = None
    row_version: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    commission_terms: list[AdminCommissionTerm] | None = None
    bank_accounts: list[AdminBankAccount] | None = None


class AdminApprovalRequest(ApiModel):
    id: UUID | None = None
    type: str | None = None
    subject_type: str | None = None
    subject_id: UUID | None = None
    status: str | None = None
    reason: str | None = None
    evidence_document_id: UUID | None = None
    requested_by: UUID | None = None
    decided_by: UUID | None = None
    decision_reason: str | None = None
    created_at: datetime | None = None
    decided_at: datetime | None = None
    row_version: int | None = None


class AdminPaymentIntent(ApiModel):
    id: UUID | None = None
    bidder_id: UUID | None = None
    purpose: str | None = None
    deposit_id: UUID | None = None
    sale_id: UUID | None = None
    amount: Decimal | None = None
    method: str | None = None
    msisdn_e164: str | None = None
    reference: str | None = None
    status: str | None = None
    expires_at: datetime | None = None
    failure_reason: str | None = None
    screen: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminPayment(ApiModel):
    id: UUID | None = None
    bidder_id: UUID | None = None
    payment_intent_id: UUID | None = None
    method: str | None = None
    amount: Decimal | None = None
    source_msisdn_e164: str | None = None
    source_account_masked: str | None = None
    mpesa_transaction_id: UUID | None = None
    bank_transfer_id: UUID | None = None
    confirmed_at: datetime | None = None
    ledger_transaction_id: UUID | None = None
    created_at: datetime | None = None


class AdminBankTransfer(ApiModel):
    id: UUID | None = None
    payment_intent_id: UUID | None = None
    bidder_id: UUID | None = None
    reference_quoted: str | None = None
    amount: Decimal | None = None
    payer_name: str | None = None
    payer_account_masked: str | None = None
    value_date: date | None = None
    slip_document_id: UUID | None = None
    status: str | None = None
    query_note: str | None = None
    approval_id: UUID | None = None
    confirmed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminMatch(ApiModel):
    id: UUID | None = None
    statement_line_id: UUID | None = None
    bank_transfer_id: UUID | None = None
    matched_amount: Decimal | None = None
    difference: Decimal | None = None
    status: str | None = None
    resolution_note: str | None = None
    matched_by: UUID | None = None
    matched_at: datetime | None = None
    approval_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminStatementLine(ApiModel):
    id: UUID | None = None
    statement_file_id: UUID | None = None
    account_last4: str | None = None
    value_date: date | None = None
    amount: Decimal | None = None
    reference: str | None = None
    narrative: str | None = None
    bank_txn_id: str | None = None
    imported_at: datetime | None = None
    imported_by: UUID | None = None
    match: AdminMatch | None = None
    bank_transfer: AdminBankTransfer | None = None
    created_at: datetime | None = None


class AdminFinancialResource(ApiModel):
    id: UUID | None = None
    bidder_id: UUID | None = None
    deposit_id: UUID | None = None
    payment_intent_id: UUID | None = None
    sale_id: UUID | None = None
    amount: Decimal | None = None
    status: str | None = None
    method: str | None = None
    purpose: str | None = None
    reference: str | None = None
    destination_masked: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    initiated_at: datetime | None = None
    completed_at: datetime | None = None
    confirmed_at: datetime | None = None
    due_by: date | None = None
    replayed: bool | None = None
    items: list[AdminPayment] | None = None
    payment: AdminPayment | None = None
    payment_intent: AdminPaymentIntent | None = None
    approval_request: AdminApprovalRequest | None = None
    bank_transfer: AdminBankTransfer | None = None
    match: AdminMatch | None = None
    statement_line: AdminStatementLine | None = None
    approvals: list[AdminApprovalRequest] | None = None


class AdminAction(ApiModel):
    id: UUID | None = None
    status: str | None = None
    reason: str | None = None
    row_version: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    approval_request: AdminApprovalRequest | None = None
    commission_term: AdminCommissionTerm | None = None
    bank_account: AdminBankAccount | None = None


class ApprovalType(ApiModel):
    code: str
    required_approvals: int
    approver_permission_id: int | None = None
    approver_permission: str | None = None
    max_age_hours: int | None = None
    description: str | None = None
    subject_table: str | None = None
    bound_columns: dict[str, Any] | list[Any] | None = None


class ApprovalStep(ApiModel):
    id: UUID | None = None
    request_id: UUID | None = None
    step_no: int | None = None
    approver_id: UUID | None = None
    approver_name: str | None = None
    decision: str | None = None
    note: str | None = None
    decided_at: datetime | None = None


class ApprovalRequest(AdminApprovalRequest):
    payload_before: dict[str, Any] | None = None
    payload_after: dict[str, Any] | None = None
    requested_at: datetime | None = None
    required_approvals: int | None = None
    expires_at: datetime | None = None
    consumed_at: datetime | None = None
    updated_at: datetime | None = None
    steps: list[ApprovalStep] = []
    approval_type: ApprovalType | None = None


class YardClosure(ApiModel):
    id: UUID | None = None
    yard_id: UUID | None = None
    date: Date | None = None
    reason: str | None = None
    bookings_moved: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminViewing(ApiModel):
    id: UUID | None = None
    bidder_id: UUID | None = None
    yard_id: UUID | None = None
    kind: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    status: str | None = None
    channel: str | None = None
    booked_by_staff_id: UUID | None = None
    created_at: datetime | None = None


class AdminMedia(ApiModel):
    id: UUID | None = None
    listing_id: UUID | None = None
    capture_id: UUID | None = None
    capture_revision: int | None = None
    kind: str | None = None
    shot_type_code: str | None = None
    damage_point_id: UUID | None = None
    original_filename: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    width: int | None = None
    height: int | None = None
    duration_s: int | None = None
    exif_stripped: bool | None = None
    watermarked: bool | None = None
    sort_order: int | None = None
    captured_by: UUID | None = None
    captured_at: datetime | None = None
    uploaded_at: datetime | None = None
    status: str | None = None
    rejected_reason: str | None = None
    url: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminDamagePoint(ApiModel):
    id: UUID | None = None
    listing_id: UUID | None = None
    number: int | None = None
    view: str | None = None
    x_pct: Decimal | None = None
    y_pct: Decimal | None = None
    label: str | None = None
    note: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AdminConditionItem(ApiModel):
    id: UUID | None = None
    listing_id: UUID | None = None
    kind: str | None = None
    text: str | None = None
    sort_order: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class ImportBatch(ApiModel):
    id: UUID | None = None
    consignor_id: UUID | None = None
    file_document_id: UUID | None = None
    planned_auction_id: UUID | None = None
    column_mapping: dict[str, Any] | None = None
    defaults: dict[str, Any] | None = None
    rows_total: int | None = None
    rows_ready: int | None = None
    rows_error: int | None = None
    rows_duplicate: int | None = None
    status: str | None = None
    imported_at: datetime | None = None
    imported_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    rows: list["ImportRow"] = []
    imported_listings: list[dict[str, Any]] = []
    new_duplicates: int | None = None


class ImportRow(ApiModel):
    id: UUID | None = None
    batch_id: UUID | None = None
    row_number: int | None = None
    status: str | None = None
    errors: list[Any] | None = None
    duplicate_of_listing_id: UUID | None = None
    listing_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class AuctionChange(ApiModel):
    id: UUID | None = None
    auction_id: UUID | None = None
    kind: str | None = None
    old_auction_date: Date | None = None
    new_auction_date: Date | None = None
    new_bidding_opens_at: datetime | None = None
    new_viewing_from: datetime | None = None
    new_viewing_to: datetime | None = None
    reason: str | None = None
    sms_text: str | None = None
    approval_id: UUID | None = None
    status: str | None = None
    approval_status: str | None = None
    applied_at: datetime | None = None
    created_at: datetime | None = None
    created_by: UUID | None = None
    updated_at: datetime | None = None
    updated_by: UUID | None = None
    row_version: int | None = None


class AuctionChangeAction(ApiModel):
    auction_change: AuctionChange | None = None
    approval_request: ApprovalRequest | None = None


class AdminLiveLot(ApiModel):
    id: UUID | None = None
    lot_number: str | None = None
    sequence: int | None = None
    status: str | None = None
    result: str | None = None
    opening_bid: Decimal | None = None
    bid_count: int | None = None
    current_close_at: datetime | None = None
    high_amount: Decimal | None = None
    high_bidder_number: int | None = None


class AdminLiveAuction(ApiModel):
    id: UUID | None = None
    name: str | None = None
    status: str | None = None
    auction_date: Date | None = None
    bidding_opens_at: datetime | None = None
    first_lot_closes_at: datetime | None = None
    lots: list[AdminLiveLot] = []
    incidents: list["AdminIncident"] = []
    server_time: datetime | None = None


class AdminIncidentLot(ApiModel):
    incident_id: UUID | None = None
    lot_id: UUID | None = None
    remaining_ms_at_pause: int | None = None
    outcome: str | None = None
    outcome_at: datetime | None = None
    outcome_by: UUID | None = None
    lot_number: str | None = None
    lot_status: str | None = None


class AdminIncident(ApiModel):
    id: UUID | None = None
    auction_id: UUID | None = None
    declared_at: datetime | None = None
    declared_by: UUID | None = None
    reason: str | None = None
    status: str | None = None
    planned_restart_at: datetime | None = None
    resumed_at: datetime | None = None
    resume_approval_id: UUID | None = None
    resolved_at: datetime | None = None
    notes: str | None = None
    lots: list[AdminIncidentLot] = []
    created_at: datetime | None = None
    row_version: int | None = None


class AdminLiveAuctionSnapshot(ApiModel):
    type: str
    auction: AdminLiveAuction
    server_time: datetime | None = None
    incidents: list[AdminIncident] = []


class AdminLiveLotSnapshot(ApiModel):
    type: str
    lot: AdminLiveLot
    auction: AdminLiveAuction
    server_time: datetime | None = None


class LiveAction(ApiModel):
    status: str | None = None
    auction: AdminLiveAuctionSnapshot | None = None
    incident: AdminIncident | None = None
    sale_id: UUID | None = None
    lot: AdminLiveLotSnapshot | None = None
    decision: "ReserveDecision | None" = None


class ReserveDecision(ApiModel):
    id: UUID | None = None
    lot_id: UUID | None = None
    high_bid_id: int | None = None
    deadline_at: datetime | None = None
    decision: str | None = None
    accepted_amount: Decimal | None = None
    consignor_contact: str | None = None
    evidence_document_id: UUID | None = None
    recorded_by: UUID | None = None
    recorded_at: datetime | None = None
    next_auction_id: UUID | None = None
    lot_number: str | None = None
    lot_status: str | None = None
    result: str | None = None
    created_at: datetime | None = None
    row_version: int | None = None


class ReconciliationSummary(ApiModel):
    unmatched_statement_lines: int | None = None
    unmatched_transfers: int | None = None
    discrepancies: int | None = None
    open_transfers: int | None = None
    matched_awaiting_confirmation: int | None = None
    total_statement_lines: int | None = None
    total_transfers: int | None = None
    confirmed_transfers: int | None = None


class ReconciliationItem(AdminMatch):
    statement_line: AdminStatementLine | None = None
    bank_transfer: AdminBankTransfer | None = None


class ReconciliationPage(ApiModel):
    items: list[ReconciliationItem]
    next_cursor: str | None = None
    summary: ReconciliationSummary


class ReportOverview(ApiModel):
    auctions: int | None = None
    lots: int | None = None
    sales: int | None = None
    deposits_held: Decimal | None = None
    refunds_due: int | None = None


class LedgerReconciliation(ApiModel):
    ledger_debits: Decimal | None = None
    ledger_credits: Decimal | None = None
    payment_received: Decimal | None = None
    payment_reversed: Decimal | None = None
    sale_total_due: Decimal | None = None
    sale_outstanding: Decimal | None = None


class NotificationTemplate(ApiModel):
    code: str | None = None
    channel: str | None = None
    subject: str | None = None
    body: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class StatementLine(ApiModel):
    id: UUID | None = None
    statement_id: UUID | None = None
    lot_id: UUID | None = None
    sale_id: UUID | None = None
    outcome: str | None = None
    hammer: Decimal | None = None
    commission_rate: Decimal | None = None
    commission: Decimal | None = None
    deductions: Decimal | None = None
    net: Decimal | None = None
    buyer_paid_in_full: bool | None = None
    note: str | None = None


class ConsignorStatement(ApiModel):
    id: UUID | None = None
    consignor_id: UUID | None = None
    auction_id: UUID | None = None
    version: int | None = None
    status: str | None = None
    supersedes_id: UUID | None = None
    hammer_total: Decimal | None = None
    commission_total: Decimal | None = None
    deductions_total: Decimal | None = None
    net_due: Decimal | None = None
    payable_now: Decimal | None = None
    payable_later: Decimal | None = None
    terms_id: UUID | None = None
    prepared_by: UUID | None = None
    prepared_at: datetime | None = None
    checked_by: UUID | None = None
    checked_at: datetime | None = None
    sent_by: UUID | None = None
    sent_at: datetime | None = None
    sent_to: str | None = None
    sent_cc: str | None = None
    message: str | None = None
    lines: list[StatementLine] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


class ListingReserveChangeAction(ApiModel):
    reserve_change: dict[str, Any] | None = None
    approval_request: ApprovalRequest | None = None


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
        "{" not in path or path.rstrip("/").split("/")[-1] in {"lots", "changes", "media", "documents", "rows", "incidents", "statements", "terms", "faqs", "roles", "staff", "yards", "payments", "refunds", "bookings", "sales", "today"}
    )
    if path.endswith("/reports/overview") or path.endswith("/reconciliation"):
        is_collection = False
    resource = None
    if "/approval-types" in path:
        resource = ApprovalType
    elif "/approvals" in path:
        resource = ApprovalRequest
    elif "/yard-closures" in path:
        resource = YardClosure
    elif "/viewings/today" in path:
        resource = AdminViewing
    elif "/media" in path:
        resource = AdminMedia
    elif "/damage-points" in path:
        resource = AdminDamagePoint
    elif "/condition-items" in path:
        resource = AdminConditionItem
    elif "/imports" in path and "/rows" in path:
        resource = ImportRow
    elif "/imports" in path:
        resource = ImportBatch
    elif "/auctions" in path and "/changes" in path:
        resource = AuctionChangeAction if path.endswith("/changes") and method == "POST" else AuctionChange
    elif "/auctions" in path and "/live" in path:
        resource = AdminLiveAuctionSnapshot
    elif "/incidents" in path:
        resource = AdminIncident
    elif "/reserve-decision" in path:
        resource = LiveAction if method != "GET" else ReserveDecision
    elif "/statement-lines" in path:
        resource = AdminStatementLine
    elif "/reconciliation" in path:
        resource = ReconciliationPage
    elif "/reports/overview" in path:
        resource = ReportOverview
    elif "/reports/ledger-reconciliation" in path:
        resource = LedgerReconciliation
    elif "/notification-templates" in path:
        resource = NotificationTemplate
    elif "/statements" in path:
        resource = ConsignorStatement
    elif "/reserve-changes" in path and method == "POST":
        resource = ListingReserveChangeAction
    elif path.endswith("/open") or path.endswith("/pause") or path.endswith("/finish") or path.endswith("/close") or path.endswith("/resume"):
        resource = LiveAction
    elif "/auctions" in path and "/changes" not in path and "/live" not in path:
        resource = LiveAction if path.endswith(("/open", "/pause", "/finish")) else AdminAuction
    elif "/lots" in path and "/reserve-decision" not in path and "/live" not in path:
        resource = LiveAction if path.endswith("/close") else AdminLot
    elif "/listings" in path:
        resource = AdminListing
    elif "/vehicles" in path:
        resource = Vehicle
    elif "/makes" in path:
        resource = Make
    elif "/models" in path:
        resource = Model
    elif "/yards" in path and "/yard-closures" not in path:
        resource = Yard
    elif "/bidders" in path and "/data-requests" not in path:
        resource = AdminBidder
    elif "/data-requests" in path:
        resource = BidderDataRequest
    elif "/documents" in path:
        resource = AdminDocument
    elif "/consignors" in path:
        resource = AdminAction if any(part in path for part in ("commission-terms", "bank-accounts", "statements")) else AdminConsignor
    elif any(part in path for part in ("/deposits", "/payments", "/payment-intents", "/bank-transfers", "/refund", "/sales")):
        resource = AdminFinancialResource
    elif "/bookings" in path:
        resource = Booking
    elif "/staff" in path:
        resource = StaffProfile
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
    if resource is None:
        raise RuntimeError(f"No operation-specific admin DTO mapping for {method} {path}")
    base = Page[resource] if is_collection else resource
    return create_model(name, __base__=ApiResponse[base])


for _model in (AdminLot, AdminListing, ImportBatch, AdminLiveAuction, AdminLiveAuctionSnapshot, AdminLiveLotSnapshot, LiveAction):
    _model.model_rebuild(_types_namespace=globals())


__all__ = ["response_model_for"]
