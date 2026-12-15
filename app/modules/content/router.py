from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, app_tx, current_bidder, require_permission
from app.core.http import ME_ERROR_RESPONSES, PUBLIC_ERROR_RESPONSES, ok, wrap
from app.core.pagination import PageParams, page_params
from app.modules.content import schemas, service
from app.api_contracts.public import FAQListResponse, TermsListResponse, TermsResponse
from app.api_contracts.bidder import TermsAcceptanceListResponse, TermsAcceptanceResponse

router = APIRouter(tags=["content"])


@router.get("/public/terms", summary="List published terms versions", response_model=TermsListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_terms(page: PageParams = Depends(page_params), handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_terms(handle, page))


@router.get("/public/terms/current", summary="Current published terms version", response_model=TermsResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_current_terms(handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_current_terms(handle))


@router.get("/public/terms/{version_id}", summary="View a published terms version", response_model=TermsResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_get_terms(version_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_get_terms(handle, version_id))


@router.post("/me/terms/{version_id}/accept", summary="Accept a published terms version", response_model=TermsAcceptanceResponse, responses=ME_ERROR_RESPONSES)
async def accept_terms(version_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.accept_terms(handle, version_id))


@router.get("/me/terms/acceptances", summary="List my terms acceptances", response_model=TermsAcceptanceListResponse, responses=ME_ERROR_RESPONSES)
async def my_acceptances(handle: TxHandle = Depends(current_bidder)):
    return wrap({"items": await service.list_acceptances(handle), "next_cursor": None})


@router.get("/public/faqs", summary="List published FAQs", response_model=FAQListResponse, responses=PUBLIC_ERROR_RESPONSES)
async def public_faqs(topic: str | None = Query(default=None), page: PageParams = Depends(page_params), handle: TxHandle = Depends(app_tx)):
    return wrap(await service.public_faqs(handle, page, topic))


@router.get("/admin/terms", summary="List all terms versions")
async def admin_terms(page: PageParams = Depends(page_params), handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.admin_terms(handle, page))


@router.post("/admin/terms", summary="Create a draft terms version", status_code=201)
async def create_terms(payload: schemas.TermsCreate, handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.create_terms(handle, payload), status_code=201)


@router.get("/admin/terms/{version_id}", summary="View a terms version")
async def admin_get_terms(version_id: str, handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.admin_get_terms(handle, version_id))


@router.patch("/admin/terms/{version_id}", summary="Edit a draft terms version")
async def update_terms(version_id: str, payload: schemas.TermsUpdate, handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.update_terms(handle, version_id, payload))


@router.post("/admin/terms/{version_id}/publish", summary="Publish a terms version")
async def publish_terms(version_id: str, handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.publish_terms(handle, version_id))


@router.get("/admin/faqs", summary="List all FAQs")
async def admin_faqs(
    topic: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("content.manage")),
):
    return ok(await service.admin_faqs(handle, page, topic))


@router.post("/admin/faqs", summary="Create a FAQ", status_code=201)
async def create_faq(payload: schemas.FaqCreate, handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.create_faq(handle, payload), status_code=201)


@router.patch("/admin/faqs/{faq_id}", summary="Update a FAQ")
async def update_faq(faq_id: str, payload: schemas.FaqUpdate, handle: TxHandle = Depends(require_permission("content.manage"))):
    return ok(await service.update_faq(handle, faq_id, payload))
