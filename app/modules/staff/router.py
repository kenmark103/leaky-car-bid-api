from fastapi import APIRouter, Depends, Query

from app.api_contracts.admin import (
    RoleListResponse,
    StaffDeactivateResponse,
    StaffDetailResponse,
    StaffInviteResponse,
    StaffListResponse,
    StaffRoleGrantResponse,
    StaffRoleRevokeResponse,
    StaffYardAssignmentResponse,
)
from app.core.deps import TxHandle, require_permission
from app.core.http import ADMIN_ERROR_RESPONSES, wrap
from app.core.pagination import PageParams, page_params
from app.modules.staff import schemas, service

router = APIRouter(tags=["staff"])


@router.get("/admin/roles", summary="List roles and their permissions", response_model=RoleListResponse, responses=ADMIN_ERROR_RESPONSES)
async def list_roles(handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap({"items": await service.list_roles(handle), "next_cursor": None})


@router.post("/admin/staff", summary="Invite a staff member", status_code=201, response_model=StaffInviteResponse, responses=ADMIN_ERROR_RESPONSES)
async def invite(payload: schemas.InviteStaffRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap(await service.invite(handle, payload))


@router.get("/admin/staff", summary="List staff", response_model=StaffListResponse, responses=ADMIN_ERROR_RESPONSES)
async def list_staff(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("staff.manage")),
):
    return wrap(await service.list_staff(handle, page, q, status))


@router.get("/admin/staff/{staff_id}", summary="View a staff member", response_model=StaffDetailResponse, responses=ADMIN_ERROR_RESPONSES)
async def get_staff(staff_id: str, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap(await service.get_staff(handle, staff_id))


@router.post("/admin/staff/{staff_id}/roles", summary="Grant a role (second-person approval for finance/admin)", status_code=201, response_model=StaffRoleGrantResponse, responses=ADMIN_ERROR_RESPONSES)
async def change_role(staff_id: str, payload: schemas.ChangeRoleRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap(await service.change_role(handle, staff_id, payload))


@router.post("/admin/staff/{staff_id}/roles/{role_code}/revoke", summary="Revoke a role", response_model=StaffRoleRevokeResponse, responses=ADMIN_ERROR_RESPONSES)
async def revoke_role(staff_id: str, role_code: str, payload: schemas.RevokeRoleRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap(await service.revoke_role(handle, staff_id, role_code, payload.reason))


@router.put("/admin/staff/{staff_id}/yards", summary="Assign yards to a staff member", response_model=StaffYardAssignmentResponse, responses=ADMIN_ERROR_RESPONSES)
async def assign_yards(staff_id: str, payload: schemas.AssignYardsRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap(await service.assign_yards(handle, staff_id, payload.yard_ids))


@router.post("/admin/staff/{staff_id}/deactivate", summary="Deactivate a staff member", response_model=StaffDeactivateResponse, responses=ADMIN_ERROR_RESPONSES)
async def deactivate(staff_id: str, payload: schemas.DeactivateRequest, handle: TxHandle = Depends(require_permission("staff.manage"))):
    return wrap(await service.deactivate(handle, staff_id, payload.reason))
