from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, current_staff, require_permission
from app.core.http import ok
from app.core.pagination import PageParams, page_params
from app.modules.approvals import schemas, service

router = APIRouter(tags=["approvals"])


@router.get("/admin/approval-types", summary="List approval types and bound values")
async def approval_types(handle: TxHandle = Depends(require_permission("approvals.view"))):
    return ok({"items": await service.list_types(handle), "next_cursor": None})


@router.get("/admin/approvals", summary="List approval requests (scope=mine|waiting|all)")
async def list_requests(
    scope: str = Query(default="waiting", pattern="^(mine|waiting|all)$"),
    status: str | None = Query(default=None),
    type: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("approvals.view")),
):
    return ok(await service.list_requests(handle, page, scope, status, type))


@router.post("/admin/approvals", summary="Create an approval request", status_code=201)
async def create_request(payload: schemas.ApprovalCreate, handle: TxHandle = Depends(require_permission("approvals.request"))):
    return ok(await service.create_request(handle, payload), status_code=201)


@router.get("/admin/approvals/{request_id}", summary="View an approval request with bound values and steps")
async def get_request(request_id: str, handle: TxHandle = Depends(require_permission("approvals.view"))):
    return ok(await service.get_request(handle, request_id))


@router.post("/admin/approvals/{request_id}/approve", summary="Approve an approval request")
async def approve(request_id: str, payload: schemas.ApprovalDecision, handle: TxHandle = Depends(current_staff)):
    return ok(await service.decide(handle, request_id, "approved", payload.note))


@router.post("/admin/approvals/{request_id}/reject", summary="Reject an approval request")
async def reject(request_id: str, payload: schemas.ApprovalDecision, handle: TxHandle = Depends(current_staff)):
    return ok(await service.decide(handle, request_id, "rejected", payload.note))


@router.post("/admin/approvals/{request_id}/withdraw", summary="Withdraw your own pending approval request")
async def withdraw(request_id: str, handle: TxHandle = Depends(require_permission("approvals.request"))):
    return ok(await service.withdraw(handle, request_id))
