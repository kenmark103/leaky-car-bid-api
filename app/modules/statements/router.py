from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, require_permission
from app.core.http import ok
from . import schemas, service

router = APIRouter(tags=["statements"])

@router.get("/admin/consignors/{consignor_id}/statements")
async def list_statements(consignor_id: str, handle: TxHandle = Depends(require_permission("statements.manage"))): return ok(await service.list_for_consignor(handle, consignor_id))
@router.post("/admin/consignors/{consignor_id}/statements/preview", status_code=201)
async def preview(consignor_id: str, payload: schemas.StatementCreate, handle: TxHandle = Depends(require_permission("statements.manage"))): return ok(await service.preview(handle, consignor_id, payload), 201)
@router.get("/admin/statements/{statement_id}")
async def get(statement_id: str, handle: TxHandle = Depends(require_permission("statements.manage"))): return ok(await service.get(handle, statement_id))
@router.post("/admin/statements/{statement_id}/check")
async def check(statement_id: str, handle: TxHandle = Depends(require_permission("statements.manage"))): return ok(await service.check(handle, statement_id))
@router.post("/admin/statements/{statement_id}/send")
async def send(statement_id: str, payload: schemas.StatementSend, handle: TxHandle = Depends(require_permission("statements.manage"))): return ok(await service.send(handle, statement_id, payload))
