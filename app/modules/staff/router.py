from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, require_permission
from app.core.http import ok
from app.core.pagination import PageParams, page_params
from app.modules.staff import schemas, service

router = APIRouter(tags=["staff"])


@router.get("/admin/roles", summary="List roles and their permissions")
async def list_roles(handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok({"items": await service.list_roles(handle), "next_cursor": None})


@router.post("/admin/staff", summary="Invite a staff member", status_code=201)
async def invite(payload: schemas.InviteStaffRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok(await service.invite(handle, payload), status_code=201)


@router.get("/admin/staff", summary="List staff")
async def list_staff(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("staff.manage")),
):
    return ok(await service.list_staff(handle, page, q, status))


@router.get("/admin/staff/{staff_id}", summary="View a staff member")
async def get_staff(staff_id: str, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok(await service.get_staff(handle, staff_id))


@router.post("/admin/staff/{staff_id}/roles", summary="Grant a role (second-person approval for finance/admin)")
async def change_role(staff_id: str, payload: schemas.ChangeRoleRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok(await service.change_role(handle, staff_id, payload), status_code=201)


@router.post("/admin/staff/{staff_id}/roles/{role_code}/revoke", summary="Revoke a role")
async def revoke_role(staff_id: str, role_code: str, payload: schemas.RevokeRoleRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok(await service.revoke_role(handle, staff_id, role_code, payload.reason))


@router.put("/admin/staff/{staff_id}/yards", summary="Assign yards to a staff member")
async def assign_yards(staff_id: str, payload: schemas.AssignYardsRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok(await service.assign_yards(handle, staff_id, payload.yard_ids))


@router.post("/admin/staff/{staff_id}/deactivate", summary="Deactivate a staff member")
async def deactivate(staff_id: str, payload: schemas.DeactivateRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return ok(await service.deactivate(handle, staff_id, payload.reason))
