from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, current_bidder, idempotency_key, require_permission
from app.core.http import ME_ERROR_RESPONSES, wrap, ok
from . import schemas, service
from app.api_contracts.bidder import RefundResponse
router = APIRouter(tags=["refunds"])
@router.post("/me/refunds", status_code=201, response_model=RefundResponse, responses=ME_ERROR_RESPONSES)
async def create(payload: schemas.RefundCreate, key: str = Depends(idempotency_key), handle: TxHandle = Depends(current_bidder)): return wrap(await service.create(handle, payload, key))
@router.get("/admin/refunds/{refund_id}")
async def get(refund_id: str, handle: TxHandle = Depends(require_permission("refunds.manage"))): return ok(await service.get(handle, refund_id))
@router.post("/admin/refunds/{refund_id}/payout")
async def start(refund_id: str, key: str = Depends(idempotency_key), handle: TxHandle = Depends(require_permission("refunds.manage"))): return ok(await service.start(handle, refund_id, key))
@router.post("/admin/refund-attempts/{attempt_id}/result")
async def result(attempt_id: str, payload: schemas.PayoutResult, handle: TxHandle = Depends(require_permission("refunds.manage"))): return ok(await service.record(handle, attempt_id, payload))

