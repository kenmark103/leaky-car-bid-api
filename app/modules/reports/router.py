import csv
import io

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from app.core.deps import TxHandle, require_reporting_permission
from app.core.http import wrap

from . import repo

router = APIRouter(tags=["reports"])
@router.get("/admin/reports/overview")
async def overview(handle: TxHandle = Depends(require_reporting_permission("reports.view"))): return wrap(await repo.overview(handle.conn))

@router.get("/admin/reports/ledger-reconciliation")
async def ledger_reconciliation(handle: TxHandle = Depends(require_reporting_permission("reports.view"))): return wrap(await repo.ledger_reconciliation(handle.conn))

@router.get("/admin/reports/sales.csv", response_class=PlainTextResponse)
async def sales_csv(handle: TxHandle = Depends(require_reporting_permission("reports.view"))):
    rows = await repo.export_sales(handle.conn)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=["id", "lot_id", "bidder_id", "hammer_price", "total_due", "status", "created_at"])
    writer.writeheader()
    for row in rows: writer.writerow(row)
    return PlainTextResponse(stream.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=sales.csv"})

