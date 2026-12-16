from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.core.deps import TxHandle, assert_yard_access, require_permission
from app.core.http import wrap
from app.modules.media import schemas, service

router = APIRouter(tags=["media"])


@router.post("/admin/listings/{listing_id}/media", summary="Upload listing media (photo or video)", status_code=201)
async def upload_media(
    listing_id: str,
    file: UploadFile = File(...),
    kind: Literal["photo", "video"] = Form(default="photo"),
    shot_type_code: str | None = Form(default=None),
    sort_order: int | None = Form(default=None),
    capture_id: str | None = Form(default=None),
    capture_revision: int = Form(default=1, ge=1),
    handle: TxHandle = Depends(require_permission("media.manage")),
):
    data = await file.read()
    mime = (file.content_type or "application/octet-stream").lower()
    return wrap(await service.upload_media(handle, listing_id, kind, shot_type_code, sort_order, data, file.filename, mime, capture_id, capture_revision))

@router.post("/yard/{yard_id}/listings/{listing_id}/media", summary="Capture listing media in an assigned yard", status_code=201)
async def yard_upload_media(
    yard_id: str, listing_id: str, file: UploadFile = File(...), shot_type_code: str | None = Form(default=None), sort_order: int | None = Form(default=None), capture_id: str | None = Form(default=None), capture_revision: int = Form(default=1, ge=1),
    handle: TxHandle = Depends(require_permission("yard.media")),
):
    await assert_yard_access(handle, yard_id)
    data = await file.read()
    return wrap(await service.upload_media(handle, listing_id, "photo", shot_type_code, sort_order, data, file.filename, (file.content_type or "image/jpeg").lower(), capture_id, capture_revision))


@router.get("/admin/listings/{listing_id}/media", summary="List listing media")
async def list_media(listing_id: str, handle: TxHandle = Depends(require_permission("media.manage"))):
    return wrap({"items": await service.list_media(handle, listing_id), "next_cursor": None})


@router.patch("/admin/media/{media_id}", summary="Reorder, reclassify or reject media")
async def update_media(media_id: str, payload: schemas.MediaUpdate, handle: TxHandle = Depends(require_permission("media.manage"))):
    return wrap(await service.update_media(handle, media_id, payload))


@router.post("/admin/listings/{listing_id}/damage-points", summary="Add a damage point", status_code=201)
async def create_damage_point(listing_id: str, payload: schemas.DamagePointCreate, handle: TxHandle = Depends(require_permission("media.manage"))):
    return wrap(await service.create_damage_point(handle, listing_id, payload))


@router.patch("/admin/damage-points/{damage_id}", summary="Update a damage point")
async def update_damage_point(damage_id: str, payload: schemas.DamagePointUpdate, handle: TxHandle = Depends(require_permission("media.manage"))):
    return wrap(await service.update_damage_point(handle, damage_id, payload))


@router.post("/admin/listings/{listing_id}/condition-items", summary="Add a condition item", status_code=201)
async def create_condition_item(listing_id: str, payload: schemas.ConditionItemCreate, handle: TxHandle = Depends(require_permission("media.manage"))):
    return wrap(await service.create_condition_item(handle, listing_id, payload))


@router.patch("/admin/condition-items/{item_id}", summary="Update a condition item")
async def update_condition_item(item_id: str, payload: schemas.ConditionItemUpdate, handle: TxHandle = Depends(require_permission("media.manage"))):
    return wrap(await service.update_condition_item(handle, item_id, payload))
