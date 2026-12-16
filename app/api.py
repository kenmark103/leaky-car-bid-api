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
    from fastapi.utils import create_model_field
    try:
        from fastapi.utils import create_cloned_field
    except ImportError:  # FastAPI 0.115+ no longer exposes the v1 helper.
        create_cloned_field = None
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
            model = response_model_for(path, next(iter(route.methods or {"GET"})))
            route.response_model = model
            route.response_field = create_model_field(
                name=f"Response_{route.unique_id}",
                type_=model,
                mode="serialization",
            )
            if create_cloned_field is not None:
                route.secure_cloned_response_field = create_cloned_field(route.response_field)

    apply(app.routes)
