from fastapi import APIRouter, Depends
from app.core.deps import TxHandle, require_reporting_permission
from app.core.http import ok
from . import repo
router = APIRouter(tags=["reports"])
@router.get("/admin/reports/overview")
async def overview(handle: TxHandle = Depends(require_reporting_permission("reports.view"))): return ok(await repo.overview(handle.conn))

