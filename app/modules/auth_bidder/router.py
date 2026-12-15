from fastapi import APIRouter, Depends, Request

from app.core.deps import TxHandle, app_tx, bearer_token, current_bidder
from app.core.rate_limit import auth as auth_rate_limit
from app.core.http import ok
from app.modules.auth_bidder import schemas, service
from app.api_contracts.bidder import ActionResponse, AuthResponse, DeviceListResponse, OtpResponse, ProfileResponse, RegisterResponse, TokenResponse

router = APIRouter(tags=["auth_bidder"])


@router.post("/auth/bidder/register", summary="Register a bidder and send the first OTP", response_model=RegisterResponse)
async def register(payload: schemas.RegisterRequest, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request, payload.mobile_e164)
    return ok(await service.register(handle, payload), status_code=201)


@router.post("/auth/bidder/otp/request", summary="Request a bidder login OTP (sent on every login)", response_model=OtpResponse)
async def request_otp(payload: schemas.OtpRequestBody, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request, payload.mobile_e164)
    return ok(await service.request_otp(handle, payload))


@router.post("/auth/bidder/otp/verify", summary="Verify a bidder OTP and receive tokens", response_model=AuthResponse)
async def verify_otp(payload: schemas.OtpVerifyRequest, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request, payload.mobile_e164)
    return ok(await service.verify_otp(handle, payload))


@router.post("/auth/bidder/refresh", summary="Rotate bidder tokens", response_model=TokenResponse)
async def refresh(payload: schemas.RefreshRequest, request: Request, handle: TxHandle = Depends(app_tx)):
    auth_rate_limit(request)
    return ok(await service.refresh(handle, payload.refresh_token))


@router.post("/auth/bidder/logout", summary="Sign a bidder out", response_model=ActionResponse)
async def logout(payload: schemas.LogoutRequest | None = None, request: Request = None):
    access = None
    try:
        access = bearer_token(request) if request.headers.get("authorization") else None
    except Exception:
        access = None
    return ok(await service.logout(payload.refresh_token if payload else None, access))


@router.get("/me/profile", summary="Current bidder profile", response_model=ProfileResponse)
async def me(handle: TxHandle = Depends(current_bidder)):
    return ok(await service.profile(handle))


@router.patch("/me/profile", summary="Update bidder contact details", response_model=ProfileResponse)
async def update_me(payload: schemas.ProfileUpdateRequest, handle: TxHandle = Depends(current_bidder)):
    return ok(await service.update_profile(handle, payload))


@router.get("/me/devices", summary="List bidder devices", response_model=DeviceListResponse)
async def devices(handle: TxHandle = Depends(current_bidder)):
    return ok({"items": await service.list_devices(handle), "next_cursor": None})


@router.post("/me/devices/{device_id}/revoke", summary="Revoke a bidder device", response_model=ActionResponse)
async def revoke_device(device_id: str, handle: TxHandle = Depends(current_bidder)):
    return ok(await service.revoke_device(handle, device_id))
