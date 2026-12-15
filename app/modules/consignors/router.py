from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, require_any_permission, require_permission
from app.core.http import ok
from app.core.pagination import PageParams, page_params
from app.modules.consignors import schemas, service

router = APIRouter(tags=["consignors"])

READERS = ("consignors.manage", "listings.create", "imports.manage", "statements.manage", "payments.confirm", "listings.manage")


@router.get("/admin/consignors", summary="List consignors")
async def list_consignors(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(active|deactivated)$"),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_any_permission(*READERS)),
):
    return ok(await service.list_consignors(handle, page, q, status))


@router.post("/admin/consignors", summary="Create a consignor", status_code=201)
async def create_consignor(payload: schemas.ConsignorCreate, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.create_consignor(handle, payload), status_code=201)


@router.get("/admin/consignors/{consignor_id}", summary="View a consignor with commission terms and bank accounts")
async def get_consignor(consignor_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return ok(await service.detail(handle, consignor_id))


@router.patch("/admin/consignors/{consignor_id}", summary="Edit a consignor")
async def update_consignor(consignor_id: str, payload: schemas.ConsignorUpdate, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.update_consignor(handle, consignor_id, payload))


@router.post("/admin/consignors/{consignor_id}/deactivate", summary="Deactivate a consignor")
async def deactivate_consignor(consignor_id: str, payload: schemas.ConsignorDeactivate, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.deactivate_consignor(handle, consignor_id, payload))


@router.get("/admin/consignors/{consignor_id}/commission-terms", summary="List commission terms (new row per change)")
async def list_terms(consignor_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return ok({"items": await service.list_terms(handle, consignor_id), "next_cursor": None})


@router.post("/admin/consignors/{consignor_id}/commission-terms", summary="Request new commission terms (needs approval)", status_code=201)
async def create_term(consignor_id: str, payload: schemas.CommissionTermCreate, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.create_term(handle, consignor_id, payload), status_code=201)


@router.post("/admin/consignors/{consignor_id}/commission-terms/{term_id}/activate", summary="Activate approved commission terms")
async def activate_term(consignor_id: str, term_id: str, payload: schemas.ApprovalAction, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.activate_term(handle, consignor_id, term_id, payload))


@router.post("/admin/consignors/{consignor_id}/commission-terms/{term_id}/reject", summary="Reject a pending commission term")
async def reject_term(consignor_id: str, term_id: str, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.reject_term(handle, consignor_id, term_id))


@router.get("/admin/consignors/{consignor_id}/bank-accounts", summary="List consignor bank accounts (account number encrypted)")
async def list_banks(consignor_id: str, handle: TxHandle = Depends(require_any_permission(*READERS))):
    return ok({"items": await service.list_banks(handle, consignor_id), "next_cursor": None})


@router.post("/admin/consignors/{consignor_id}/bank-accounts", summary="Request a new bank account (letter required, needs approval)", status_code=201)
async def create_bank(consignor_id: str, payload: schemas.BankAccountCreate, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.create_bank(handle, consignor_id, payload), status_code=201)


@router.post("/admin/consignors/{consignor_id}/bank-accounts/{bank_id}/activate", summary="Activate an approved bank account")
async def activate_bank(consignor_id: str, bank_id: str, payload: schemas.ApprovalAction, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.activate_bank(handle, consignor_id, bank_id, payload))


@router.post("/admin/consignors/{consignor_id}/bank-accounts/{bank_id}/reject", summary="Reject a pending bank account")
async def reject_bank(consignor_id: str, bank_id: str, handle: TxHandle = Depends(require_permission("consignors.manage"))):
    return ok(await service.reject_bank(handle, consignor_id, bank_id))
