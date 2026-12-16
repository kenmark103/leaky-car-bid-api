from fastapi import APIRouter, Depends

from app.api_contracts.admin import StaffProfileResponse
from app.core.deps import TxHandle, current_staff
from app.core.http import STAFF_AUTHENTICATED_ERROR_RESPONSES, wrap
from app.modules.auth_staff import service

router = APIRouter(tags=["auth_staff"])


@router.get("/auth/staff/me", summary="Current staff profile", response_model=StaffProfileResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def me(handle: TxHandle = Depends(current_staff)):
    return wrap(await service.me(handle))
