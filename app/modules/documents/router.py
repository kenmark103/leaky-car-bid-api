from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.core.deps import TxHandle, current_bidder, require_any_permission
from app.core.http import ME_ERROR_RESPONSES, ok, wrap
from app.core.pagination import PageParams, page_params
from app.modules.documents import schemas, service
from app.api_contracts.bidder import DocumentListResponse

router = APIRouter(tags=["documents"])

DOC_PERMS = ("media.manage", "consignors.manage", "payments.confirm", "statements.manage", "listings.manage")


@router.post("/admin/documents", summary="Upload a document (new version points to the old via supersedes_id)", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    owner_type: schemas.OwnerType = Form(...),
    owner_id: str = Form(...),
    kind: schemas.DocKind = Form(...),
    visibility: str = Form(default="staff", pattern="^(public|staff|owner)$"),
    supersedes_id: str | None = Form(default=None),
    handle: TxHandle = Depends(require_any_permission(*DOC_PERMS)),
):
    data = await file.read()
    doc = await service.upload_document(
        handle,
        owner_type=owner_type,
        owner_id=owner_id,
        kind=kind,
        visibility=visibility,
        data=data,
        filename=file.filename or "",
        mime_type=(file.content_type or "application/octet-stream").lower(),
        supersedes_id=supersedes_id,
    )
    return ok(doc, status_code=201)


@router.get("/admin/documents", summary="List documents")
async def list_documents(
    owner_type: str | None = Query(default=None),
    owner_id: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_any_permission(*DOC_PERMS)),
):
    return ok(await service.list_documents(handle, page, owner_type, owner_id, kind))


@router.get("/admin/documents/{document_id}", summary="View a document with its version chain")
async def get_document(document_id: str, handle: TxHandle = Depends(require_any_permission(*DOC_PERMS))):
    return ok(await service.get_document(handle, document_id))


@router.patch("/admin/documents/{document_id}", summary="Mark a document as signed")
async def update_document(document_id: str, payload: schemas.DocumentUpdate, handle: TxHandle = Depends(require_any_permission(*DOC_PERMS))):
    return ok(await service.update_document(handle, document_id, payload))


@router.get("/me/documents", summary="List my documents", response_model=DocumentListResponse, responses=ME_ERROR_RESPONSES)
async def my_documents(handle: TxHandle = Depends(current_bidder)):
    return wrap({"items": await service.list_my_documents(handle), "next_cursor": None})
