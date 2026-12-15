from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.main import app


class DecimalBody(BaseModel):
    amount: Decimal


def _all_routes(routes):
    for route in routes:
        original_router = getattr(route, "original_router", None)
        if original_router is not None:
            yield from _all_routes(original_router.routes)
        else:
            yield route


@pytest.mark.asyncio
async def test_admin_fallback_is_a_real_route_response_model_but_response_objects_bypass_it():
    route = next(route for route in _all_routes(app.routes) if getattr(route, "path", None) == "/admin/roles")
    assert route.response_model is not None
    assert route.response_model.__name__ == "ApiV1AdminRolesGetResponse"

    local = FastAPI()

    @local.get("/fallback", response_model=DecimalBody)
    async def fallback():
        return JSONResponse({"amount": "not-a-decimal"})

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=local), base_url="http://test") as client:
        response = await client.get("/fallback")

    assert response.status_code == 200
    assert response.json() == {"amount": "not-a-decimal"}


@pytest.mark.asyncio
async def test_fastapi_decimal_serialization_with_and_without_response_model():
    local = FastAPI()

    @local.get("/model", response_model=DecimalBody)
    async def model():
        return {"amount": Decimal("12.30")}

    @local.get("/bare")
    async def bare():
        return {"amount": Decimal("12.30")}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=local), base_url="http://test") as client:
        model_response = await client.get("/model")
        bare_response = await client.get("/bare")

    assert model_response.text == '{"amount":"12.30"}'
    assert bare_response.text == '{"amount":12.3}'
