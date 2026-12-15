from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, current_bidder, require_permission
from app.core.http import ok
from . import schemas, service
router = APIRouter(tags=["bookings"])
@router.post("/me/bookings", status_code=201)
async def create(payload: schemas.BookingCreate, handle: TxHandle = Depends(current_bidder)): return ok(await service.create(handle, str(handle.bidder["id"]), payload), 201)
@router.get("/me/bookings")
async def mine(handle: TxHandle = Depends(current_bidder)): return ok(await service.mine(handle, str(handle.bidder["id"])))
@router.get("/admin/bookings")
async def admin(handle: TxHandle = Depends(require_permission("bookings.manage"))): return ok({"items": [], "next_cursor": None})

