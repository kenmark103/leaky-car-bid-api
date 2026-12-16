from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from .common import ApiModel, ApiResponse, IdVersioned, Page


class Make(ApiModel):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    name: str


class Model(ApiModel):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None
    make_id: int
    make_name: str | None = None
    name: str
    body_type: str | None = None


class Vehicle(IdVersioned):
    chassis_number: str | None = None
    registration_number: str | None = None
    make_id: int
    make_name: str | None = None
    model_id: int
    model_name: str | None = None
    year_of_manufacture: int | None = None
    first_registration_year: int | None = None
    body_type: str | None = None
    doors: int | None = None
    seats: int | None = None
    engine_cc: int | None = None
    fuel: str | None = None
    transmission: str | None = None
    drive: str | None = None
    steering: str | None = None
    colour: str | None = None


class AuctionYard(ApiModel):
    id: UUID
    code: str
    name: str


class PublicLot(ApiModel):
    id: UUID
    auction_id: UUID
    lot_number: str
    sequence: int
    opening_bid: Decimal
    scheduled_close_at: datetime | None = None
    current_close_at: datetime | None = None
    extensions_count: int | None = None
    status: str
    bid_count: int | None = None
    result: str | None = None
    closed_at: datetime | None = None
    high_amount: Decimal | None = None
    auction_name: str | None = None
    auction_date: date | None = None
    auction_status: str | None = None
    bidding_opens_at: datetime | None = None
    first_lot_closes_at: datetime | None = None
    listing_id: UUID
    yard_id: UUID
    yard_name: str | None = None
    yard_code: str | None = None
    vehicle_id: UUID
    make_id: int
    make_name: str | None = None
    model_id: int
    model_name: str | None = None
    year_of_manufacture: int | None = None
    colour: str | None = None
    body_type: str | None = None
    fuel: str | None = None
    transmission: str | None = None
    drive: str | None = None
    mileage_km: int | None = None
    runs: str | None = None
    sale_reason: str | None = None
    notes_public: str | None = None
    price_guide_min: Decimal | None = None
    price_guide_max: Decimal | None = None
    open_for_viewings: bool | None = None
    watcher_count: int | None = None
    media: list["PublicMedia"] = []
    public_documents: list["PublicDocumentLink"] = []
    condition_items: list["PublicConditionItem"] = []
    damage_points: list["PublicDamagePoint"] = []


class PublicMedia(ApiModel):
    id: UUID
    kind: str
    shot_type_code: str | None = None
    damage_point_id: UUID | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    width: int | None = None
    height: int | None = None
    duration_s: int | None = None
    sort_order: int | None = None
    url: str | None = None


class PublicDocumentLink(ApiModel):
    id: UUID
    kind: str
    filename: str
    mime_type: str
    url: str | None = None


class CatalogueFacet(ApiModel):
    id: str | int | UUID | None = None
    name: str | None = None
    value: str | date | None = None
    count: int


class CatalogueFacets(ApiModel):
    makes: list[CatalogueFacet] = []
    models: list[CatalogueFacet] = []
    yards: list[CatalogueFacet] = []
    conditions: list[CatalogueFacet] = []
    categories: list[CatalogueFacet] = []
    auction_dates: list[CatalogueFacet] = []


class PublicLotPage(ApiModel):
    items: list[PublicLot]
    next_cursor: str | None = None
    facets: CatalogueFacets = CatalogueFacets()


class PublicConditionItem(ApiModel):
    id: UUID
    kind: str
    text: str
    sort_order: int | None = None


class PublicDamagePoint(ApiModel):
    id: UUID
    number: int
    view: str
    x_pct: Decimal
    y_pct: Decimal
    label: str | None = None
    note: str | None = None


class PublicAuction(ApiModel):
    id: UUID
    name: str
    mode: str
    auction_date: date
    status: str
    bidding_opens_at: datetime | None = None
    first_lot_closes_at: datetime | None = None
    lot_gap_seconds: int | None = None
    anti_snipe_window_s: int | None = None
    anti_snipe_extension_s: int | None = None
    viewing_from: datetime | None = None
    viewing_to: datetime | None = None
    lots_per_deposit: int | None = None
    description_public: str | None = None
    published_at: datetime | None = None
    lot_count: int | None = None
    yards: list[AuctionYard] = []
    lots: list[PublicLot] | None = None


class YardHours(ApiModel):
    yard_id: UUID
    weekday: int
    open: bool
    opens_at: time | None = None
    closes_at: time | None = None


class BookingRules(ApiModel):
    yard_id: UUID
    visit_minutes: int
    people_per_visit: int
    video_minutes: int
    video_clerks: int
    cutoff_hours: int
    no_show_limit: int


class YardClosure(ApiModel):
    id: UUID
    yard_id: UUID | None = None
    date: date
    reason: str
    bookings_moved: int | None = None


class Yard(IdVersioned):
    code: str
    name: str
    address: str | None = None
    gate_pass_address: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    phone: str | None = None
    status: str
    hours: list[YardHours] | None = None
    booking_rules: BookingRules | None = None
    closures: list[YardClosure] | None = None


class TermsVersion(IdVersioned):
    version_no: int
    status: str
    body_md: str
    summary_for_bidders: str | None = None
    effective_from: date | None = None
    must_accept_before_bid: bool
    document_id: UUID | None = None
    published_at: datetime | None = None


class FAQ(IdVersioned):
    topic: str | None = None
    question: str
    answer: str
    sort_order: int | None = None
    status: str


class DepositTier(IdVersioned):
    settings_version_id: UUID
    tier_no: int
    valuation_max: Decimal | None = None
    deposit_amount: Decimal
    methods: list[str]


class IncrementBand(IdVersioned):
    settings_version_id: UUID
    from_amount: Decimal
    to_amount: Decimal | None = None
    increment: Decimal


class PublicSettings(IdVersioned):
    version_no: int
    status: str
    effective_from: date | None = None
    lots_per_deposit: int | None = None
    mpesa_limit: Decimal | None = None
    premium_rate: Decimal | None = None
    vat_rate: Decimal | None = None
    first_payment_pct: Decimal | None = None
    first_payment_hours: int | None = None
    balance_days: int | None = None
    reminder_offsets_h: list[int] | None = None
    bank_deposit_lead_days: int | None = None
    bidder_retention_years: int | None = None
    deposit_tiers: list[DepositTier] = []
    increment_bands: list[IncrementBand] = []


class DepositQuoteVehicle(ApiModel):
    id: UUID
    make_name: str | None = None
    model_name: str | None = None
    year_of_manufacture: int | None = None
    colour: str | None = None


class DepositQuoteAuction(ApiModel):
    id: UUID
    name: str
    mode: str
    auction_date: date
    status: str


class DepositQuoteTier(ApiModel):
    id: UUID
    tier_no: int
    valuation_max: Decimal | None = None
    deposit_amount: Decimal


class DepositQuote(ApiModel):
    lot_id: UUID
    lot_number: str
    lot_status: str
    listing_id: UUID
    auction_id: UUID
    auction_name: str
    auction_date: date
    auction_status: str
    auction: DepositQuoteAuction
    vehicle: DepositQuoteVehicle
    tier: DepositQuoteTier
    tier_id: UUID
    deposit_amount: Decimal
    methods: list[str]
    lots_covered: int
    mpesa_deposit_deadline: datetime | None = None
    bank_deposit_deadline: datetime | None = None
    mpesa_open: bool
    bank_open: bool
    server_time: datetime


MakeListResponse = ApiResponse[Page[Make]]
ModelListResponse = ApiResponse[Page[Model]]
VehicleListResponse = ApiResponse[Page[Vehicle]]
VehicleResponse = ApiResponse[Vehicle]
AuctionListResponse = ApiResponse[Page[PublicAuction]]
AuctionResponse = ApiResponse[PublicAuction]
LotListResponse = ApiResponse[PublicLotPage]
LotResponse = ApiResponse[PublicLot]
YardListResponse = ApiResponse[Page[Yard]]
YardResponse = ApiResponse[Yard]
TermsListResponse = ApiResponse[Page[TermsVersion]]
TermsResponse = ApiResponse[TermsVersion]
FAQListResponse = ApiResponse[Page[FAQ]]
SettingsListResponse = ApiResponse[Page[PublicSettings]]
SettingsResponse = ApiResponse[PublicSettings]
DepositQuoteResponse = ApiResponse[DepositQuote]

class ViewingAvailabilitySlot(ApiModel):
    starts_at: datetime
    ends_at: datetime
    available: bool
    booked: int
    capacity: int

ViewingAvailabilityResponse = ApiResponse[Page[ViewingAvailabilitySlot]]


class LiveLot(ApiModel):
    id: UUID
    auction_id: UUID
    lot_number: str
    sequence: int
    status: str
    opening_bid: Decimal
    high_amount: Decimal | None = None
    high_bidder_number: int | None = None
    bid_count: int | None = None
    increment: Decimal
    minimum_next_bid: Decimal
    current_close_at: datetime | None = None
    scheduled_close_at: datetime | None = None
    extensions_count: int | None = None
    result: str | None = None
    closed_at: datetime | None = None


class LiveLotAuction(ApiModel):
    id: UUID
    name: str
    status: str
    bidding_opens_at: datetime | None = None
    first_lot_closes_at: datetime | None = None


class LiveAuction(ApiModel):
    id: UUID
    name: str
    status: str
    auction_date: date
    bidding_opens_at: datetime | None = None
    first_lot_closes_at: datetime | None = None
    lots: list["LiveLotSummary"]


class LiveLotSummary(ApiModel):
    id: UUID
    lot_number: str
    sequence: int
    status: str
    result: str | None = None
    opening_bid: Decimal
    bid_count: int | None = None
    current_close_at: datetime | None = None
    high_amount: Decimal | None = None
    high_bidder_number: int | None = None


LiveAuction.model_rebuild()


class LiveLotSnapshot(ApiModel):
    type: str
    lot: LiveLot
    auction: LiveLotAuction
    server_time: datetime


class LiveAuctionSnapshot(ApiModel):
    type: str
    auction: LiveAuction
    server_time: datetime


LiveLotSnapshotResponse = ApiResponse[LiveLotSnapshot]
LiveAuctionSnapshotResponse = ApiResponse[LiveAuctionSnapshot]

# Resolve forward references before FastAPI asks Pydantic for the generated
# OpenAPI schema.  This is a no-op for already-complete models and keeps the
# checked-in artifact reproducible on newer Pydantic releases.
PublicLot.model_rebuild(_types_namespace=globals())

