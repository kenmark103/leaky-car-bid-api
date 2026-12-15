from fastapi import FastAPI

MODULES = [
    "auth_bidder",
    "auth_staff",
    "staff",
    "bidders",
    "catalogue",
    "settings",
    "content",
    "yards",
    "approvals",
    "listings",
    "media",
    "documents",
    "imports",
    "consignors",
    "auctions",
    "lots",
    "watchlist",
    "deposits",
    "payments",
    "bidding",
    "live",
    "sales",
    "gate",
    "refunds",
    "bookings",
    "reports",
    "notifications",
    "audit",
    "statements",
]


def register_routers(app: FastAPI) -> None:
    import importlib

    for name in MODULES:
        try:
            module = importlib.import_module(f"app.modules.{name}.router")
        except ModuleNotFoundError:
            continue
        app.include_router(module.router, prefix="/api/v1")
