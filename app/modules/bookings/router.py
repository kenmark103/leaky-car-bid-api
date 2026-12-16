from datetime import datetime

from fastapi import APIRouter, Depends

from app.api_contracts.bidder import (
    BookingListResponse,
    BookingResponse,
    BookingResultResponse,
)
from app.api_contracts.public import ViewingAvailabilityResponse
from app.core.deps import (
    TxHandle,
    app_tx,
    assert_yard_access,
    current_bidder,
    idempotency_key,
    require_permission,
)
from app.core.http import ME_ERROR_RESPONSES, wrap

from . import schemas, service

router = APIRouter(tags=["bookings"])
@router.post("/me/bookings", status_code=201, response_model=BookingResultResponse, responses=ME_ERROR_RESPONSES)
async def create(payload: schemas.BookingCreate, handle: TxHandle = Depends(current_bidder), key: str = Depends(idempotency_key)): return wrap(await service.create(handle, str(handle.bidder["id"]), payload, key=key))
@router.get("/me/bookings", response_model=BookingListResponse, responses=ME_ERROR_RESPONSES)
async def mine(handle: TxHandle = Depends(current_bidder)): return wrap(await service.mine(handle, str(handle.bidder["id"])))
@router.post("/me/bookings/{booking_id}/cancel", response_model=BookingResponse, responses=ME_ERROR_RESPONSES)
async def bidder_cancel(booking_id: str, payload: schemas.BookingCancel, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.bidder_cancel(handle, str(handle.bidder["id"]), booking_id, payload))
@router.get("/admin/bookings")
async def admin(handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.admin_list(handle))
@router.post("/admin/bookings", status_code=201)
async def staff_create(payload: schemas.StaffBookingCreate, handle: TxHandle = Depends(require_permission("bookings.manage")), key: str = Depends(idempotency_key)):
    await assert_yard_access(handle, payload.yard_id)
    return wrap(await service.create(handle, payload.bidder_id, payload, "phone_staff", key))
@router.get("/public/yards/{yard_id}/viewings/availability", response_model=ViewingAvailabilityResponse)
async def availability(yard_id: str, from_at: datetime, to_at: datetime, kind: str = "yard_visit", handle: TxHandle = Depends(app_tx)):
    return wrap(await service.availability(handle, yard_id, from_at, to_at, kind))
@router.post("/admin/bookings/{booking_id}/cancel")
async def cancel(booking_id: str, payload: schemas.BookingCancel, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.cancel(handle, booking_id, payload))
@router.post("/me/bookings/{booking_id}/move", response_model=BookingResponse, responses=ME_ERROR_RESPONSES)
async def move(booking_id: str, payload: schemas.BookingMove, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.move(handle, booking_id, payload))
@router.post("/admin/bookings/{booking_id}/assign")
async def assign(booking_id: str, payload: schemas.BookingAssign, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.assign(handle, booking_id, payload))
@router.post("/admin/bookings/{booking_id}/check-in")
async def check_in(booking_id: str, payload: schemas.BookingAction, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.clerk_action(handle, booking_id, "check_in", payload))
@router.post("/admin/bookings/{booking_id}/complete")
async def complete(booking_id: str, payload: schemas.BookingAction, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.clerk_action(handle, booking_id, "complete", payload))
@router.post("/admin/bookings/{booking_id}/no-show")
async def no_show(booking_id: str, payload: schemas.BookingAction, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.clerk_action(handle, booking_id, "no_show", payload))
@router.post("/admin/bookings/{booking_id}/undo-no-show")
async def undo_no_show(booking_id: str, payload: schemas.BookingUndoNoShow, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.undo_no_show(handle, booking_id, payload))
@router.post("/admin/bookings/{booking_id}/reminder")
async def reminder(booking_id: str, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.remind(handle, booking_id))

