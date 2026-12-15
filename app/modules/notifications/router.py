from fastapi import APIRouter, Depends
from sqlalchemy import text
from app.core.deps import TxHandle, current_bidder, require_permission
from app.core.http import ok
router = APIRouter(tags=["notifications"])
@router.get("/me/notifications")
async def mine(handle: TxHandle = Depends(current_bidder)):
    rows = (await handle.conn.execute(text("SELECT id, template_code, channel, title, body, status, created_at, read_at FROM lb.notifications WHERE bidder_id = CAST(:bidder AS uuid) ORDER BY created_at DESC"), {"bidder": str(handle.bidder["id"])})).mappings().all()
    return ok({"items": [dict(x) for x in rows], "next_cursor": None})
@router.get("/admin/notification-templates")
async def templates(handle: TxHandle = Depends(require_permission("notifications.manage"))):
    rows = (await handle.conn.execute(text("SELECT id, code, channel, subject, body, active, created_at, updated_at FROM lb.notification_templates ORDER BY code"))).mappings().all()
    return ok({"items": [dict(x) for x in rows], "next_cursor": None})

