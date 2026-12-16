from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from .common import ApiModel, ApiResponse, Page


class TokenPair(ApiModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"]
    expires_in: int | None = None


class BidderProfile(ApiModel):
    id: UUID
    bidder_number: int
    kind: str
    full_name: str | None = None
    email: str | None = None
    mobile_e164: str
    mobile_verified_at: datetime | None = None
    id_type: str | None = None
    id_last4: str | None = None
    id_country: str | None = None
    status: str
    last_sign_in_at: datetime | None = None
    created_at: datetime | None = None
    row_version: int | None = None
    company_name: str | None = None
    kra_pin: str | None = None
    registration_no: str | None = None
    authorised_person_role: str | None = None
    suspended_at: datetime | None = None
    suspension_reason: str | None = None
    closed_at: datetime | None = None
    close_reason: str | None = None
    onboarding_step: str | None = None


class RegistrationResult(ApiModel):
    bidder_id: UUID
    bidder_number: int
    mobile_e164: str
    otp_challenge_id: UUID
    expires_in_seconds: int
    next: Literal["verify_otp"]
    dev_code: str | None = None


class OtpChallenge(ApiModel):
    otp_challenge_id: UUID | None = None
    mobile_e164: str
    expires_in_seconds: int
    dev_code: str | None = None


class AuthResult(TokenPair):
    bidder: BidderProfile


class BooleanAction(ApiModel):
    status: str | None = None
    logged_out: bool | None = None
    revoked: bool | None = None
    removed: bool | None = None
    id: UUID | None = None


class Device(ApiModel):
    id: UUID
    device_name: str | None = None
    user_agent: str | None = None
    last_seen_at: datetime | None = None
    created_at: datetime | None = None
    revoked_at: datetime | None = None


class BidderDataRequest(ApiModel):
    id: UUID
    request_type: str | None = None
    status: str | None = None
    created_at: datetime | None = None
    resolved_at: datetime | None = None


class BidContext(ApiModel):
    lot_id: UUID
    auction_id: UUID
    auction_name: str | None = None
    auction_mode: Literal["onsite", "online"] | None = None
    auction_status: Literal["draft", "published", "live", "paused", "closed", "cancelled"] | None = None
    bidding_opens_at: datetime | None = None
    lot_number: str
    lot_status: Literal["scheduled", "open", "paused", "closed", "withdrawn", "cancelled"]
    opening_bid: Decimal
    high_amount: Decimal | None = None
    high_bidder_id: UUID | None = None
    bid_count: int | None = None
    current_close_at: datetime | None = None
    server_time: datetime | None = None
    increment: Decimal | None = None
    minimum_next_bid: Decimal | None = None
    anti_snipe_window_s: int | None = None
    anti_snipe_extension_s: int | None = None


class BidLotSummary(ApiModel):
    id: UUID
    auction_id: UUID
    lot_number: str
    status: str


class BidResult(ApiModel):
    accepted: Literal[True]
    bid_id: int
    seq_no: int | None = None
    amount: Decimal
    status: Literal["accepted"]
    reason: str | None = None
    reason_code: Literal[
        "price_changed",
        "below_increment",
        "already_leading",
        "lot_closed",
        "auction_not_live",
        "onsite_auction",
        "auction_paused",
        "lot_withdrawn",
        "bidding_not_open",
        "lot_not_open",
        "not_eligible",
        "deposit_missing",
        "deposit_full",
        "deposit_insufficient",
        "phone_not_verified",
        "suspended",
        "terms_not_accepted",
    ] | None = None
    message: str | None = None
    high_amount: Decimal | None = None
    close_at: datetime | None = None
    lot: "BidLotSummary"
    server_time: datetime | None = None


class Eligibility(BidContext):
    can_bid: bool
    reason: str | None = None
    message: str | None = None
    has_cleared_deposit: bool
    terms_accepted: bool


class MyBid(ApiModel):
    lot_id: UUID
    auction_id: UUID
    auction_name: str | None = None
    auction_status: Literal["draft", "published", "live", "paused", "closed", "cancelled"] | None = None
    lot_number: str
    lot_status: Literal["scheduled", "open", "paused", "closed", "withdrawn", "cancelled"]
    lot_result: Literal["sold", "unsold", "below_reserve", "withdrawn", "cancelled"] | None = None
    opening_bid: Decimal
    current_close_at: datetime | None = None
    closed_at: datetime | None = None
    high_amount: Decimal | None = None
    high_bidder_number: int | None = None
    my_amount: Decimal | None = None
    my_seq_no: int | None = None
    my_bid_id: int | None = None
    my_bid_attempts: int | None = None
    last_bid_at: datetime | None = None
    sale_id: UUID | None = None
    sale_status: str | None = None
    reserve_decision: str | None = None
    outcome: str
    is_high_bidder: bool


class Deposit(ApiModel):
    id: UUID
    auction_id: UUID | None = None
    bidder_id: UUID | None = None
    bidder_number: int | None = None
    bidder_name: str | None = None
    auction_name: str | None = None
    auction_date: date | None = None
    auction_status: Literal["draft", "published", "live", "paused", "closed", "cancelled"] | None = None
    tier_id: UUID | None = None
    tier_no: int | None = None
    valuation_max: Decimal | None = None
    tier_deposit_amount: Decimal | None = None
    status: Literal["pending", "awaiting_finance", "cleared", "applied", "refund_due", "refunded", "forfeited", "carried_over"]
    amount: Decimal | None = None
    deposit_amount: Decimal | None = None
    lots_covered: int | None = None
    lots_held: int | None = None
    lots_remaining: int | None = None
    funded: Decimal | None = None
    available: Decimal | None = None
    usage_label: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    holds: list["DepositHold"] | None = None
    payment_intents: list["DepositPaymentIntent"] | None = None
    payments: list["DepositPayment"] | None = None


class DepositHold(ApiModel):
    id: UUID
    deposit_id: UUID
    lot_id: UUID
    state: Literal["leading", "won", "released"]
    held_at: datetime | None = None
    released_at: datetime | None = None
    release_reason: Literal["outbid", "lost", "declined", "withdrawn"] | None = None
    created_at: datetime | None = None
    created_by: UUID | None = None
    updated_at: datetime | None = None
    updated_by: UUID | None = None
    row_version: int | None = None
    lot_number: str | None = None
    lot_status: str | None = None


class DepositCreation(ApiModel):
    replayed: bool
    deposit: Deposit
    payment_intent: "PaymentIntent"
    stk_push: dict[str, Any] | None = None


class MpesaIntentCreation(ApiModel):
    replayed: bool
    deposit_id: UUID
    payment_intent: "PaymentIntent"
    stk_push: dict[str, Any] | None = None


class PaymentIntent(ApiModel):
    id: UUID
    reference: str | None = None
    amount: Decimal | None = None
    status: Literal["created", "dispatching", "pending", "succeeded", "failed", "unknown", "expired", "cancelled"]
    method: Literal["mpesa_stk", "paybill", "bank"] | None = None
    purpose: Literal["deposit", "first_payment", "balance"] | None = None
    msisdn_e164: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Payment(ApiModel):
    id: UUID
    amount: Decimal
    method: Literal["mpesa", "bank"]
    status: Literal["confirmed"] | None = None
    reference: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime | None = None


class DepositPaymentIntent(PaymentIntent):
    bidder_id: UUID | None = None
    purpose: str | None = None
    deposit_id: UUID | None = None
    sale_id: UUID | None = None
    msisdn_e164: str | None = None
    expires_at: datetime | None = None
    failure_reason: str | None = None
    row_version: int | None = None


class DepositPayment(Payment):
    bidder_id: UUID | None = None
    payment_intent_id: UUID | None = None
    source_msisdn_e164: str | None = None
    source_account_masked: str | None = None
    mpesa_transaction_id: UUID | None = None
    bank_transfer_id: UUID | None = None
    ledger_transaction_id: UUID | None = None


class BankTransfer(ApiModel):
    id: UUID
    payment_intent_id: UUID | None = None
    amount: Decimal | None = None
    status: Literal["reported", "matched", "queried", "confirmed", "rejected"]
    reference: str | None = None
    transfer_date: date | None = None
    created_at: datetime | None = None


class BankTransferClaim(ApiModel):
    replayed: bool
    bank_transfer: BankTransfer | None = None
    payment_intent: PaymentIntent | None = None


class Refund(ApiModel):
    id: UUID
    deposit_id: UUID | None = None
    amount: Decimal | None = None
    method: Literal["mpesa_b2c", "bank"] | None = None
    destination_masked: str | None = None
    status: Literal["initiated", "sent", "received", "failed", "exception", "completed", "cancelled"]
    initiated_at: datetime | None = None
    # Refund deadlines are an exact instant (the database stores timestamptz),
    # not a calendar date.  Returning a date would lose the 24-hour deadline.
    due_by: datetime | None = None
    completed_at: datetime | None = None


class SaleInstalment(ApiModel):
    id: UUID
    sale_id: UUID
    kind: Literal["first", "balance"]
    amount_due: Decimal
    due_at: datetime
    status: Literal["open", "paid", "overdue", "forfeited", "cancelled"]
    paid_at: datetime | None = None


class Sale(ApiModel):
    id: UUID
    lot_id: UUID | None = None
    bidder_id: UUID | None = None
    status: str
    hammer_price: Decimal | None = None
    total_due: Decimal | None = None
    amount_paid: Decimal | None = None
    amount_outstanding: Decimal | None = None
    paid_in_full_at: datetime | None = None
    collector_name: str | None = None
    collector_id_last4: str | None = None
    instalments: list[SaleInstalment] = []
    created_at: datetime | None = None


class Booking(ApiModel):
    id: UUID
    yard_id: UUID
    kind: Literal["yard_visit", "video_tour"]
    starts_at: datetime
    ends_at: datetime
    status: Literal["booked", "checked_in", "attended", "no_show", "cancelled", "moved"]
    channel: Literal["web", "phone_staff"] | None = None
    created_at: datetime | None = None


class WatchlistItem(ApiModel):
    id: UUID | None = None
    listing_id: UUID | None = None
    lot_id: UUID | None = None
    watcher_count: int | None = None
    created_at: datetime | None = None


class Notification(ApiModel):
    id: UUID
    template_code: str
    channel: Literal["sms", "email", "in_app"]
    payload: dict[str, Any] | None = None
    to_address: str | None = None
    status: Literal["queued", "sent", "delivered", "failed"]
    queued_at: datetime | None = None
    sent_at: datetime | None = None
    delivered_at: datetime | None = None
    related_type: str | None = None
    related_id: UUID | None = None
    created_at: datetime | None = None


class TermsAcceptance(ApiModel):
    id: UUID
    bidder_id: UUID
    terms_version_id: UUID
    version_no: int | None = None
    accepted_at: datetime | None = None
    created_at: datetime | None = None


class Document(ApiModel):
    id: UUID
    owner_type: str
    owner_id: UUID
    kind: Literal[
        "valuation_report", "inspection_report", "instruction_letter", "bank_slip", "agreement",
        "sale_confirmation", "bill_of_sale", "release_letter", "statement", "terms", "spreadsheet",
        "data_export", "other",
    ]
    visibility: Literal["public", "staff", "owner"]
    filename: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    signed: bool | None = None
    signed_at: datetime | None = None
    supersedes_id: UUID | None = None
    url: str | None = None
    created_at: datetime | None = None


class GatePass(ApiModel):
    id: UUID
    sale_id: UUID | None = None
    code: str
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    yard_id: UUID
    status: Literal["active", "used", "expired", "revoked", "replaced"]
    issued_at: datetime | None = None
    sale_status: str | None = None
    amount_outstanding: Decimal | None = None
    collector_name: str | None = None
    collector_id_last4: str | None = None
    token: str | None = None


class GateScanResult(ApiModel):
    result: str
    released: bool


class GateQr(ApiModel):
    id: UUID
    code: str
    payload: str


class SalePaymentIntent(ApiModel):
    replayed: bool
    payment_intent: PaymentIntent
    stk_push: dict[str, Any] | None = None


class RegisterResponse(ApiResponse[RegistrationResult]): pass
class OtpResponse(ApiResponse[OtpChallenge]): pass
class AuthResponse(ApiResponse[AuthResult]): pass
class TokenResponse(ApiResponse[TokenPair]): pass
class ActionResponse(ApiResponse[BooleanAction]): pass
class ProfileResponse(ApiResponse[BidderProfile]): pass
class DeviceListResponse(ApiResponse[Page[Device]]): pass
class DataRequestResponse(ApiResponse[BidderDataRequest]): pass
class DataRequestListResponse(ApiResponse[Page[BidderDataRequest]]): pass
class BidResponse(ApiResponse[BidResult]): pass
class EligibilityResponse(ApiResponse[Eligibility]): pass
class BidListResponse(ApiResponse[Page[MyBid]]): pass
class DepositResponse(ApiResponse[Deposit]): pass
class DepositListResponse(ApiResponse[Page[Deposit]]): pass
class DepositCreationResponse(ApiResponse[DepositCreation]): pass
class MpesaIntentResponse(ApiResponse[MpesaIntentCreation]): pass
class PaymentIntentResponse(ApiResponse[PaymentIntent]): pass
class PaymentIntentListResponse(ApiResponse[Page[PaymentIntent]]): pass
class PaymentResponse(ApiResponse[Payment]): pass
class PaymentListResponse(ApiResponse[Page[Payment]]): pass
class BankTransferResponse(ApiResponse[BankTransfer]): pass
class BankTransferClaimResponse(ApiResponse[BankTransferClaim]): pass
class BankTransferListResponse(ApiResponse[Page[BankTransfer]]): pass
class RefundResponse(ApiResponse[Refund]): pass
class SaleResponse(ApiResponse[Sale]): pass
class SaleListResponse(ApiResponse[Page[Sale]]): pass
class SalePaymentIntentResponse(ApiResponse[SalePaymentIntent]): pass
class BookingResponse(ApiResponse[Booking]): pass
class BookingListResponse(ApiResponse[Page[Booking]]): pass
class BookingResult(ApiModel):
    booking_id: UUID | None = None
    booked: bool
    reason: str | None = None
    replayed: bool | None = None
class BookingResultResponse(ApiResponse[BookingResult]): pass
class WatchlistResponse(ApiResponse[WatchlistItem]): pass
class WatchlistListResponse(ApiResponse[Page[WatchlistItem]]): pass
class NotificationListResponse(ApiResponse[Page[Notification]]): pass
class GatePassResponse(ApiResponse[GatePass]): pass
class GatePassListResponse(ApiResponse[Page[GatePass]]): pass
class GateScanResponse(ApiResponse[GateScanResult]): pass
class GateQrResponse(ApiResponse[GateQr]): pass
class TermsAcceptanceResponse(ApiResponse[TermsAcceptance]): pass
class TermsAcceptanceListResponse(ApiResponse[Page[TermsAcceptance]]): pass
class DocumentListResponse(ApiResponse[Page[Document]]): pass
class DocumentResponse(ApiResponse[Document]): pass

for _model in (Deposit, DepositCreation, MpesaIntentCreation):
    _model.model_rebuild(_types_namespace=globals())
