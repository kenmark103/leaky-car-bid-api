from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, app_tx, require_permission
from app.core.http import PUBLIC_ERROR_RESPONSES, ok, wrap
from app.core.pagination import PageParams, page_params
from app.modules.settings import schemas, service
from app.api_contracts.public import SettingsListResponse, SettingsResponse

router = APIRouter(tags=["settings"])


@router.get("/public/settings", summary="Current money rules, deposit tiers and increment bands", response_model=SettingsResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_settings(handle: TxHandle = Depends(app_tx)):
    return wrap(await service.current(handle))


@router.get("/public/settings/versions", summary="List settings versions (public read of rules history)", response_model=SettingsListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_settings_versions(
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(app_tx),
):
    return wrap(await service.list_versions(handle, page, status))


@router.get("/admin/settings/versions", summary="List settings versions")
async def admin_versions(
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("settings.manage")),
):
    return ok(await service.list_versions(handle, page, status))


@router.post("/admin/settings/versions", summary="Create a draft settings version", status_code=201)
async def create_version(payload: schemas.SettingsVersionCreate, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.create_version(handle, payload), status_code=201)


@router.get("/admin/settings/versions/{version_id}", summary="View a settings version")
async def get_version(version_id: str, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.get_version(handle, version_id))


@router.patch("/admin/settings/versions/{version_id}", summary="Edit a draft settings version")
async def update_version(version_id: str, payload: schemas.SettingsVersionUpdate, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.update_version(handle, version_id, payload))


@router.post("/admin/settings/versions/{version_id}/publish", summary="Publish a settings version (needs approved settings_change)")
async def publish_version(version_id: str, payload: schemas.PublishSettingsRequest, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.publish_version(handle, version_id, payload))


@router.post("/admin/settings/versions/{version_id}/tiers", summary="Add a deposit tier to a draft version", status_code=201)
async def create_tier(version_id: str, payload: schemas.DepositTierCreate, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.create_tier(handle, version_id, payload), status_code=201)


@router.patch("/admin/settings/versions/{version_id}/tiers/{tier_id}", summary="Edit a deposit tier in a draft version")
async def update_tier(version_id: str, tier_id: str, payload: schemas.DepositTierUpdate, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.update_tier(handle, version_id, tier_id, payload))


@router.post("/admin/settings/versions/{version_id}/increment-bands", summary="Add an increment band to a draft version", status_code=201)
async def create_band(version_id: str, payload: schemas.IncrementBandCreate, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.create_band(handle, version_id, payload), status_code=201)


@router.patch("/admin/settings/versions/{version_id}/increment-bands/{band_id}", summary="Edit an increment band in a draft version")
async def update_band(version_id: str, band_id: str, payload: schemas.IncrementBandUpdate, handle: TxHandle = Depends(require_permission("settings.manage"))):
    return ok(await service.update_band(handle, version_id, band_id, payload))
