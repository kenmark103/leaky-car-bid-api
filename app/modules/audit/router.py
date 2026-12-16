from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.api_contracts.admin import AuditListResponse, AuditVerificationResponse
from app.core.deps import TxHandle, require_auditor_permission
from app.core.http import ADMIN_ERROR_RESPONSES, wrap

router = APIRouter(tags=["audit"])
@router.get("/admin/audit", response_model=AuditListResponse, responses=ADMIN_ERROR_RESPONSES)
async def audit(handle: TxHandle = Depends(require_auditor_permission("audit.view"))):
    rows = (await handle.conn.execute(text("SELECT id, occurred_at, actor_type, actor_id, action, entity_type, entity_id, request_id, changed FROM audit.audit_log ORDER BY occurred_at DESC, id DESC LIMIT 100"))).mappings().all()
    return wrap({"items": [dict(x) for x in rows], "next_cursor": None})
@router.post("/admin/audit/verify", response_model=AuditVerificationResponse, responses=ADMIN_ERROR_RESPONSES)
async def verify(handle: TxHandle = Depends(require_auditor_permission("audit.view"))):
    result = (await handle.conn.execute(text("SELECT * FROM audit.verify()"))).mappings().all()
    return wrap({"problems": [dict(x) for x in result]})

