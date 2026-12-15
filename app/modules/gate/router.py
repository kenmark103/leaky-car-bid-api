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

