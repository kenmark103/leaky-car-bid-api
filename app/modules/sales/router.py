from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, current_bidder, idempotency_key, require_permission
from app.core.http import ok
from . import repo, schemas, service

router = APIRouter(tags=["sales"])

@router.get("/me/sales")
async def my_sales(handle: TxHandle = Depends(current_bidder)):
    return ok(await service.mine(handle, str(handle.bidder["id"])))

@router.get("/me/sales/{sale_id}")
async def my_sale(sale_id: str, handle: TxHandle = Depends(current_bidder)):
    return ok(await service.one(handle, sale_id, str(handle.bidder["id"])))

@router.post("/me/sales/{sale_id}/payment-intents", status_code=201)
async def sale_payment_intent(sale_id: str, payload: schemas.SalePaymentRequest, handle: TxHandle = Depends(current_bidder), key: str = Depends(idempotency_key)):
    body = await service.create_payment_intent(handle, sale_id, str(handle.bidder["id"]), payload, key)
    return ok(body, status_code=200 if body["replayed"] else 201)

@router.get("/admin/sales")
async def admin_sales(handle: TxHandle = Depends(require_permission("sales.view"))):
    return ok({"items": await repo.list_all_sales(handle), "next_cursor": None})

