from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, assert_yard_access, current_bidder, require_permission
from app.core.http import ME_ERROR_RESPONSES, wrap, ok
from . import schemas, service
from app.api_contracts.bidder import BookingListResponse, BookingResponse
router = APIRouter(tags=["bookings"])
@router.post("/me/bookings", status_code=201, response_model=BookingResponse, responses=ME_ERROR_RESPONSES)
async def create(payload: schemas.BookingCreate, handle: TxHandle = Depends(current_bidder)): return wrap(await service.create(handle, str(handle.bidder["id"]), payload))
@router.get("/me/bookings", response_model=BookingListResponse, responses=ME_ERROR_RESPONSES)
async def mine(handle: TxHandle = Depends(current_bidder)): return wrap(await service.mine(handle, str(handle.bidder["id"])))
@router.get("/admin/bookings")
async def admin(handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap({"items": [], "next_cursor": None})
@router.post("/admin/bookings", status_code=201)
async def staff_create(payload: schemas.StaffBookingCreate, handle: TxHandle = Depends(require_permission("bookings.manage"))):
    await assert_yard_access(handle, payload.yard_id)
    return wrap(await service.create(handle, payload.bidder_id, payload, "phone_staff"))
@router.post("/admin/bookings/{booking_id}/cancel")
async def cancel(booking_id: str, payload: schemas.BookingCancel, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.cancel(handle, booking_id, payload))
@router.post("/admin/bookings/{booking_id}/reminder")
async def reminder(booking_id: str, handle: TxHandle = Depends(require_permission("bookings.manage"))): return wrap(await service.remind(handle, booking_id))

