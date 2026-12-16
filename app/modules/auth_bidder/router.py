from fastapi import APIRouter, Depends

from app.api_contracts.bidder import ActionResponse, DeviceListResponse, ProfileResponse
from app.core.deps import TxHandle, current_bidder, onboarding_bidder
from app.core.http import ME_ERROR_RESPONSES, wrap
from app.modules.auth_bidder import schemas, service

router = APIRouter(tags=["auth_bidder"])


@router.get("/me/profile", summary="Current bidder profile", response_model=ProfileResponse, responses=ME_ERROR_RESPONSES)
async def me(handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.profile(handle))


@router.patch("/me/profile", summary="Update bidder contact details", response_model=ProfileResponse, responses=ME_ERROR_RESPONSES)
async def update_me(payload: schemas.ProfileUpdateRequest, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.update_profile(handle, payload))


@router.post("/me/onboarding", summary="Create or resume bidder onboarding", response_model=ProfileResponse, responses=ME_ERROR_RESPONSES)
async def save_onboarding(payload: schemas.OnboardingRequest, handle: TxHandle = Depends(onboarding_bidder)):
    return wrap(await service.onboarding(handle, payload))


@router.get("/me/devices", summary="List bidder devices", response_model=DeviceListResponse, responses=ME_ERROR_RESPONSES)
async def devices(handle: TxHandle = Depends(current_bidder)):
    return wrap({"items": await service.list_devices(handle), "next_cursor": None})


@router.post("/me/devices/{device_id}/revoke", summary="Revoke a bidder device", response_model=ActionResponse, responses=ME_ERROR_RESPONSES)
async def revoke_device(device_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.revoke_device(handle, device_id))
