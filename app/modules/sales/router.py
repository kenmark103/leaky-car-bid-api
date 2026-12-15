from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, current_bidder, require_permission
from app.core.http import ok
from . import service

router = APIRouter(tags=["sales"])

@router.get("/me/sales")
async def my_sales(handle: TxHandle = Depends(current_bidder)):
    return ok(await service.mine(handle, str(handle.bidder["id"])))

@router.get("/me/sales/{sale_id}")
async def my_sale(sale_id: str, handle: TxHandle = Depends(current_bidder)):
    return ok(await service.one(handle, sale_id, str(handle.bidder["id"])))

@router.get("/admin/sales")
async def admin_sales(handle: TxHandle = Depends(require_permission("sales.view"))):
    return ok({"items": await service.mine(handle, "00000000-0000-0000-0000-000000000000"), "next_cursor": None})

