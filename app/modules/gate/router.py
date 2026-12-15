from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, assert_yard_access, current_bidder, require_permission
from app.core.http import ok
from . import schemas, service

router = APIRouter(tags=["gate"])

@router.post("/admin/gate-passes", status_code=201)
async def issue(payload: schemas.GatePassCreate, handle: TxHandle = Depends(require_permission("gate.issue"))):
    await assert_yard_access(handle, payload.yard_id)
    return ok(await service.issue(handle, payload), 201)
@router.get("/me/gate-passes")
async def mine(handle: TxHandle = Depends(current_bidder)): return ok(await service.passes(handle, str(handle.bidder["id"])))
@router.post("/gate/scans")
async def scan(payload: schemas.GateScan, handle: TxHandle = Depends(require_permission("gate.scan"))):
    await assert_yard_access(handle, payload.yard_id)
    return ok(await service.scan(handle, payload))
@router.get("/admin/gate-passes")
async def admin(handle: TxHandle = Depends(require_permission("gate.issue"))): return ok(await service.passes(handle))
@router.post("/admin/gate-passes/{pass_id}/reissue", status_code=201)
async def reissue(pass_id: str, payload: schemas.GatePassReissue, handle: TxHandle = Depends(require_permission("gate.issue"))):
    await assert_yard_access(handle, payload.yard_id)
    handle.ctx.approval_id = payload.approval_id
    return ok(await service.reissue(handle, pass_id, payload), 201)
@router.post("/admin/gate-passes/{pass_id}/cancel")
async def cancel(pass_id: str, payload: schemas.GatePassCancel, handle: TxHandle = Depends(require_permission("gate.issue"))): return ok(await service.cancel(handle, pass_id, payload))
@router.get("/admin/gate-passes/{pass_id}/qr")
async def qr(pass_id: str, handle: TxHandle = Depends(require_permission("gate.issue"))): return ok(await service.qr(handle, pass_id))

