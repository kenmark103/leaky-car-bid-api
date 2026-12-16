from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.core.deps import TxHandle, require_permission
from app.core.http import wrap
from app.core.pagination import PageParams, page_params
from app.modules.imports import schemas, service

router = APIRouter(tags=["imports"])


@router.post("/admin/imports", summary="Upload a CSV or XLSX import batch", status_code=201)
async def create_import(
    file: UploadFile = File(...),
    consignor_id: str = Form(...),
    planned_auction_id: str | None = Form(default=None),
    defaults: str | None = Form(default=None),
    column_mapping: str | None = Form(default=None),
    handle: TxHandle = Depends(require_permission("imports.manage")),
):
    data = await file.read()
    batch = await service.create_batch(
        handle,
        consignor_id=consignor_id,
        planned_auction_id=planned_auction_id,
        defaults_raw=defaults,
        column_mapping_raw=column_mapping,
        data=data,
        filename=file.filename or "import.csv",
        mime_type=(file.content_type or "text/csv").lower(),
    )
    return wrap(batch)


@router.get("/admin/imports", summary="List import batches")
async def list_imports(
    status: str | None = Query(default=None),
    consignor_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("imports.manage")),
):
    return wrap(await service.list_batches(handle, page, status, consignor_id))


@router.get("/admin/imports/{batch_id}", summary="View an import batch with rows")
async def get_import(batch_id: str, handle: TxHandle = Depends(require_permission("imports.manage"))):
    return wrap(await service.get_batch(handle, batch_id))


@router.get("/admin/imports/{batch_id}/rows", summary="List import rows")
async def import_rows(
    batch_id: str,
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("imports.manage")),
):
    return wrap(await service.list_rows(handle, batch_id, page, status))


@router.put("/admin/imports/{batch_id}/mapping", summary="Set column mapping and defaults, resetting row checks")
async def set_mapping(batch_id: str, payload: schemas.ImportMappingRequest, handle: TxHandle = Depends(require_permission("imports.manage"))):
    return wrap(await service.update_mapping(handle, batch_id, payload))


@router.post("/admin/imports/{batch_id}/check", summary="Check every row and count ready, error and duplicate rows")
async def check_import(batch_id: str, handle: TxHandle = Depends(require_permission("imports.manage"))):
    return wrap(await service.check_batch(handle, batch_id))


@router.post("/admin/imports/{batch_id}/commit", summary="Create draft listings from ready rows")
async def commit_import(batch_id: str, handle: TxHandle = Depends(require_permission("imports.manage"))):
    return wrap(await service.commit_batch(handle, batch_id))


@router.post("/admin/imports/{batch_id}/abandon", summary="Abandon an import batch")
async def abandon_import(batch_id: str, handle: TxHandle = Depends(require_permission("imports.manage"))):
    return wrap(await service.abandon_batch(handle, batch_id))
