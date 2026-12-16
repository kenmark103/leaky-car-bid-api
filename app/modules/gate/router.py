from fastapi import APIRouter, Depends

from app.api_contracts.bidder import (
    GatePassListResponse,
    GatePassResponse,
    GateQrResponse,
    GateScanResponse,
)
from app.core.deps import (
    TxHandle,
    assert_yard_access,
    current_bidder,
    require_permission,
)
from app.core.http import ME_ERROR_RESPONSES, wrap

from . import schemas, service

router = APIRouter(tags=["gate"])

@router.post("/admin/gate-passes", response_model=GatePassResponse)
async def issue(payload: schemas.GatePassCreate, handle: TxHandle = Depends(require_permission("gate.issue"))):
    await assert_yard_access(handle, payload.yard_id)
    return wrap(await service.issue(handle, payload))
@router.get("/me/gate-passes", response_model=GatePassListResponse, responses=ME_ERROR_RESPONSES)
async def mine(handle: TxHandle = Depends(current_bidder)): return wrap(await service.passes(handle, str(handle.bidder["id"])))
@router.post("/gate/scans", response_model=GateScanResponse)
async def scan(payload: schemas.GateScan, handle: TxHandle = Depends(require_permission("gate.scan"))):
    await assert_yard_access(handle, payload.yard_id)
    return wrap(await service.scan(handle, payload))
@router.get("/admin/gate-passes", response_model=GatePassListResponse)
async def admin(handle: TxHandle = Depends(require_permission("gate.issue"))): return wrap(await service.passes(handle))
@router.post("/admin/gate-passes/{pass_id}/reissue", response_model=GatePassResponse)
async def reissue(pass_id: str, payload: schemas.GatePassReissue, handle: TxHandle = Depends(require_permission("gate.issue"))):
    await assert_yard_access(handle, payload.yard_id)
    handle.ctx.approval_id = payload.approval_id
    return wrap(await service.reissue(handle, pass_id, payload))
@router.post("/admin/gate-passes/{pass_id}/cancel", response_model=GatePassResponse)
async def cancel(pass_id: str, payload: schemas.GatePassCancel, handle: TxHandle = Depends(require_permission("gate.issue"))): return wrap(await service.cancel(handle, pass_id, payload))
@router.get("/admin/gate-passes/{pass_id}/qr", response_model=GateQrResponse)
async def qr(pass_id: str, handle: TxHandle = Depends(require_permission("gate.issue"))): return wrap(await service.qr(handle, pass_id))

