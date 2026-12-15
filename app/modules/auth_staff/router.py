from fastapi import APIRouter, Depends, Request

from app.core.deps import TxHandle, backoffice_tx, current_staff
from app.core.rate_limit import auth as auth_rate_limit
from app.core.http import STAFF_AUTHENTICATED_ERROR_RESPONSES, STAFF_AUTH_UNAUTHENTICATED_ERROR_RESPONSES, wrap
from app.modules.auth_staff import schemas, service
from app.api_contracts.admin import StaffActionResponse, StaffActivationResponse, StaffAuthResponse, StaffMfaEnrollmentResponse, StaffMfaStatusResponse, StaffOtpResponse, StaffProfileResponse, StaffSessionListResponse, StaffSessionResponse, StaffTokenResponse

router = APIRouter(tags=["auth_staff"])


@router.post("/auth/staff/login", summary="Start staff sign-in (email OTP)", response_model=StaffOtpResponse, responses=STAFF_AUTH_UNAUTHENTICATED_ERROR_RESPONSES)
async def login(payload: schemas.StaffLoginRequest, request: Request, handle: TxHandle = Depends(backoffice_tx)):
    auth_rate_limit(request, payload.email)
    return wrap(await service.login(handle, str(payload.email)))


@router.post("/auth/staff/login/verify", summary="Verify staff email OTP and optional TOTP", response_model=StaffAuthResponse, responses=STAFF_AUTH_UNAUTHENTICATED_ERROR_RESPONSES)
async def verify_login(payload: schemas.StaffLoginVerifyRequest, request: Request, handle: TxHandle = Depends(backoffice_tx)):
    auth_rate_limit(request)
    return wrap(await service.verify_login(handle, payload.challenge_token, payload.code, payload.totp_code))


@router.post("/auth/staff/activate", summary="Activate a staff invitation", response_model=StaffActivationResponse, responses=STAFF_AUTH_UNAUTHENTICATED_ERROR_RESPONSES)
async def activate(payload: schemas.ActivateRequest, handle: TxHandle = Depends(backoffice_tx)):
    return wrap(await service.authenticate_invite(handle, payload.invite_token))


@router.post("/auth/staff/refresh", summary="Rotate staff tokens", response_model=StaffTokenResponse, responses=STAFF_AUTH_UNAUTHENTICATED_ERROR_RESPONSES)
async def refresh(payload: schemas.RefreshRequest, handle: TxHandle = Depends(backoffice_tx)):
    return wrap(await service.refresh(handle, payload.refresh_token))


@router.post("/auth/staff/logout", summary="Sign out the current staff session", response_model=StaffActionResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def logout(handle: TxHandle = Depends(current_staff)):
    return wrap(await service.logout(handle))


@router.get("/auth/staff/me", summary="Current staff profile", response_model=StaffProfileResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def me(handle: TxHandle = Depends(current_staff)):
    return wrap(await service.me(handle))


@router.post("/auth/staff/mfa/enroll", summary="Start TOTP enrolment", response_model=StaffMfaEnrollmentResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def mfa_enroll(handle: TxHandle = Depends(current_staff)):
    return wrap(await service.mfa_enroll(handle))


@router.post("/auth/staff/mfa/verify", summary="Confirm TOTP enrolment", response_model=StaffMfaStatusResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def mfa_verify(payload: schemas.MfaVerifyRequest, handle: TxHandle = Depends(current_staff)):
    return wrap(await service.mfa_verify(handle, payload.code))


@router.get("/auth/staff/sessions", summary="List my staff sessions", response_model=StaffSessionListResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def sessions(handle: TxHandle = Depends(current_staff)):
    return wrap({"items": await service.list_sessions(handle), "next_cursor": None})


@router.post("/auth/staff/sessions/{session_id}/revoke", summary="Revoke one of my staff sessions", response_model=StaffActionResponse, responses=STAFF_AUTHENTICATED_ERROR_RESPONSES)
async def revoke_session(session_id: str, handle: TxHandle = Depends(current_staff)):
    return wrap(await service.revoke_session(handle, session_id))
