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

    from fastapi.routing import APIRoute
    from app.api_contracts.admin import response_model_for

    def apply(route_group, prefix: str = ""):
        for route in route_group:
            original = getattr(route, "original_router", None)
            if original is not None:
                context = getattr(route, "include_context", None)
                apply(original.routes, prefix + (getattr(context, "prefix", "") if context else ""))
                continue
            if not isinstance(route, APIRoute) or route.response_model is not None:
                continue
            path = prefix + route.path
            if not (path.startswith("/api/v1/admin/") or path.startswith("/api/v1/yard/")):
                continue
            if path.endswith(".csv") or path.endswith("/stream"):
                continue
            route.response_model = response_model_for(path, next(iter(route.methods or {"GET"})))

    apply(app.routes)
