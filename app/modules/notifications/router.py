from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from app.core.deps import TxHandle, current_bidder, require_permission
from app.core.http import ME_ERROR_RESPONSES, ok, wrap
from app.api_contracts.bidder import NotificationListResponse
router = APIRouter(tags=["notifications"])

class TemplateIn(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    channel: str
    subject: str | None = None
    body: str = Field(min_length=1)
    row_version: int | None = Field(default=None, ge=1)
@router.get("/me/notifications", response_model=NotificationListResponse, responses=ME_ERROR_RESPONSES)
async def mine(handle: TxHandle = Depends(current_bidder)):
    rows = (await handle.conn.execute(text("SELECT id, template_code, channel, payload, to_address, status, queued_at, sent_at, delivered_at, related_type, related_id, created_at FROM lb.notifications WHERE recipient_type = 'bidder' AND recipient_id = CAST(:bidder AS uuid) ORDER BY queued_at DESC, id DESC"), {"bidder": str(handle.bidder["id"])})).mappings().all()
    return wrap({"items": [dict(x) for x in rows], "next_cursor": None})
@router.get("/admin/notification-templates")
async def templates(handle: TxHandle = Depends(require_permission("notifications.manage"))):
    rows = (await handle.conn.execute(text("SELECT code, channel, subject, body, created_at, updated_at, row_version FROM lb.notification_templates ORDER BY code"))).mappings().all()
    return wrap({"items": [dict(x) for x in rows], "next_cursor": None})
@router.post("/admin/notification-templates", status_code=201)
async def create_template(payload: TemplateIn, handle: TxHandle = Depends(require_permission("notifications.manage"))):
    data = payload.model_dump(exclude={"row_version"})
    row = (await handle.conn.execute(text("INSERT INTO lb.notification_templates (code, channel, subject, body) VALUES (:code, :channel, :subject, :body) RETURNING code, channel, subject, body, created_at, updated_at, row_version"), data)).mappings().one()
    return wrap(dict(row))
@router.patch("/admin/notification-templates/{code}")
async def update_template(code: str, payload: TemplateIn, handle: TxHandle = Depends(require_permission("notifications.manage"))):
    data = payload.model_dump(exclude={"code", "row_version"})
    expected = payload.row_version if payload.row_version is not None else 1
    row = (await handle.conn.execute(text("UPDATE lb.notification_templates SET channel = :channel, subject = :subject, body = :body WHERE code = :code AND row_version = :row_version RETURNING code, channel, subject, body, created_at, updated_at, row_version"), {**data, "code": code, "row_version": expected})).mappings().first()
    return wrap(dict(row) if row else {})

