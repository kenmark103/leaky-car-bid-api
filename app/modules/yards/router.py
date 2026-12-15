from datetime import date as DateType

from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, app_tx, assert_yard_access, require_permission
from app.core.http import COMMON_ERROR_RESPONSES, ok, wrap
from app.core.pagination import PageParams, page_params
from app.modules.yards import schemas, service
from app.api_contracts.public import YardListResponse, YardResponse

router = APIRouter(tags=["yards"])


@router.get("/public/yards", summary="List active yards", response_model=YardListResponse, responses=COMMON_ERROR_RESPONSES)
async def public_yards(
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(app_tx),
):
    return wrap(await service.public_list(handle, page, q))


@router.get("/public/yards/{yard_id}", summary="View a yard with hours, booking rules and closures", response_model=YardResponse, responses=COMMON_ERROR_RESPONSES)
async def public_yard(yard_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_get(handle, yard_id))


@router.get("/admin/yards", summary="List all yards")
async def admin_yards(
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("yard.manage")),
):
    return ok(await service.admin_list(handle, page, q))


@router.post("/admin/yards", summary="Create a yard", status_code=201)
async def create_yard(payload: schemas.YardCreate, handle: TxHandle = Depends(require_permission("yard.manage"))):
    return ok(await service.admin_create(handle, payload), status_code=201)


@router.get("/admin/yards/{yard_id}", summary="View a yard")
async def admin_yard(yard_id: str, handle: TxHandle = Depends(require_permission("yard.manage"))):
    await assert_yard_access(handle, yard_id)
    return ok(await service.admin_get(handle, yard_id))


@router.patch("/admin/yards/{yard_id}", summary="Update a yard")
async def update_yard(yard_id: str, payload: schemas.YardUpdate, handle: TxHandle = Depends(require_permission("yard.manage"))):
    await assert_yard_access(handle, yard_id)
    return ok(await service.admin_update(handle, yard_id, payload))


@router.put("/admin/yards/{yard_id}/hours", summary="Set opening hours")
async def set_yard_hours(yard_id: str, payload: schemas.YardHoursUpdate, handle: TxHandle = Depends(require_permission("yard.manage"))):
    await assert_yard_access(handle, yard_id)
    return ok({"items": await service.set_hours(handle, yard_id, payload), "next_cursor": None})


@router.put("/admin/yards/{yard_id}/booking-rules", summary="Set booking rules")
async def set_booking_rules(yard_id: str, payload: schemas.BookingRulesUpsert, handle: TxHandle = Depends(require_permission("yard.manage"))):
    await assert_yard_access(handle, yard_id)
    return ok(await service.set_rules(handle, yard_id, payload))


@router.get("/admin/yard-closures", summary="List yard closures")
async def admin_closures(
    yard_id: str | None = Query(default=None),
    date_from: DateType | None = Query(default=None),
    date_to: DateType | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("yard.manage")),
):
    return ok(await service.list_closures(handle, page, yard_id, date_from, date_to))


@router.post("/admin/yard-closures", summary="Create a yard closure", status_code=201)
async def create_closure(payload: schemas.ClosureCreate, handle: TxHandle = Depends(require_permission("yard.manage"))):
    return ok(await service.create_closure(handle, payload), status_code=201)


@router.patch("/admin/yard-closures/{closure_id}", summary="Update a yard closure")
async def update_closure(closure_id: str, payload: schemas.ClosureUpdate, handle: TxHandle = Depends(require_permission("yard.manage"))):
    return ok(await service.update_closure(handle, closure_id, payload))

@router.get("/yard/{yard_id}/viewings/today")
async def todays_viewings(yard_id: str, handle: TxHandle = Depends(require_permission("bookings.manage"))):
    await assert_yard_access(handle, yard_id)
    return ok(await service.todays_bookings(handle, yard_id))
