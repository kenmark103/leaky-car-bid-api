from fastapi import APIRouter, Depends, Request

from app.core.deps import TxHandle, app_tx, bearer_token, current_bidder
from app.core.rate_limit import auth as auth_rate_limit
from app.core.http import ME_ERROR_RESPONSES, PUBLIC_ERROR_RESPONSES, wrap
from app.modules.auth_bidder import schemas, service
from app.api_contracts.bidder import ActionResponse, AuthResponse, DeviceListResponse, OtpResponse, ProfileResponse, RegisterResponse, TokenResponse

router = APIRouter(tags=["auth_bidder"])


@router.post("/auth/bidder/register", summary="Register a bidder and send the first OTP", status_code=201, response_model=RegisterResponse, responses=PUBLIC_ERROR_RESPONSES)
async def register(payload: schemas.RegisterRequest, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request, payload.mobile_e164)
    return wrap(await service.register(handle, payload))


@router.post("/auth/bidder/otp/request", summary="Request a bidder login OTP (sent on every login)", response_model=OtpResponse, responses=PUBLIC_ERROR_RESPONSES)
async def request_otp(payload: schemas.OtpRequestBody, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request, payload.mobile_e164)
    return wrap(await service.request_otp(handle, payload))


@router.post("/auth/bidder/otp/verify", summary="Verify a bidder OTP and receive tokens", response_model=AuthResponse, responses=PUBLIC_ERROR_RESPONSES)
async def verify_otp(payload: schemas.OtpVerifyRequest, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request, payload.mobile_e164)
    return wrap(await service.verify_otp(handle, payload))


@router.post("/auth/bidder/refresh", summary="Rotate bidder tokens", response_model=TokenResponse, responses=PUBLIC_ERROR_RESPONSES)
async def refresh(payload: schemas.RefreshRequest, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request)
    return wrap(await service.refresh(handle, payload.refresh_token))


@router.post("/auth/bidder/logout", summary="Sign a bidder out", response_model=ActionResponse, responses=PUBLIC_ERROR_RESPONSES)
async def logout(payload: schemas.LogoutRequest | None = None, request: Request = None):
    access = None
    try:
        access = bearer_token(request) if request.headers.get("authorization") else None
    except Exception:
        access = None
    return wrap(await service.logout(payload.refresh_token if payload else None, access))


@router.get("/me/profile", summary="Current bidder profile", response_model=ProfileResponse, responses=ME_ERROR_RESPONSES)
async def me(handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.profile(handle))


@router.patch("/me/profile", summary="Update bidder contact details", response_model=ProfileResponse, responses=ME_ERROR_RESPONSES)
async def update_me(payload: schemas.ProfileUpdateRequest, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.update_profile(handle, payload))


@router.get("/me/devices", summary="List bidder devices", response_model=DeviceListResponse, responses=ME_ERROR_RESPONSES)
async def devices(handle: TxHandle = Depends(current_bidder)):
    return wrap({"items": await service.list_devices(handle), "next_cursor": None})


@router.post("/me/devices/{device_id}/revoke", summary="Revoke a bidder device", response_model=ActionResponse, responses=ME_ERROR_RESPONSES)
async def revoke_device(device_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.revoke_device(handle, device_id))
