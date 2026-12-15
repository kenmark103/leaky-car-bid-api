from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, assert_yard_access, current_bidder, require_permission
from app.core.http import ok
from . import schemas, service
from app.api_contracts.bidder import BookingListResponse, BookingResponse
router = APIRouter(tags=["bookings"])
@router.post("/me/bookings", status_code=201, response_model=BookingResponse)
async def create(payload: schemas.BookingCreate, handle: TxHandle = Depends(current_bidder)): return ok(await service.create(handle, str(handle.bidder["id"]), payload), 201)
@router.get("/me/bookings", response_model=BookingListResponse)
async def mine(handle: TxHandle = Depends(current_bidder)): return ok(await service.mine(handle, str(handle.bidder["id"])))
@router.get("/admin/bookings")
async def admin(handle: TxHandle = Depends(require_permission("bookings.manage"))): return ok({"items": [], "next_cursor": None})
@router.post("/admin/bookings", status_code=201)
async def staff_create(payload: schemas.StaffBookingCreate, handle: TxHandle = Depends(require_permission("bookings.manage"))):
    await assert_yard_access(handle, payload.yard_id)
    return ok(await service.create(handle, payload.bidder_id, payload, "phone_staff"), 201)
@router.post("/admin/bookings/{booking_id}/cancel")
async def cancel(booking_id: str, payload: schemas.BookingCancel, handle: TxHandle = Depends(require_permission("bookings.manage"))): return ok(await service.cancel(handle, booking_id, payload))
@router.post("/admin/bookings/{booking_id}/reminder")
async def reminder(booking_id: str, handle: TxHandle = Depends(require_permission("bookings.manage"))): return ok(await service.remind(handle, booking_id))

