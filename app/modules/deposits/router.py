from fastapi import APIRouter, Depends, Query, Response

from app.api_contracts.bidder import (
    DepositCreationResponse,
    DepositListResponse,
    DepositResponse,
    MpesaIntentResponse,
)
from app.api_contracts.public import DepositQuoteResponse
from app.core.deps import (
    TxHandle,
    app_tx,
    current_bidder,
    idempotency_key,
    require_permission,
)
from app.core.http import ME_ERROR_RESPONSES, PUBLIC_ERROR_RESPONSES, wrap
from app.core.pagination import PageParams, page_params
from app.modules.deposits import schemas, service

router = APIRouter(tags=["deposits"])


@router.get("/public/lots/{lot_id}/deposit-quote", summary="Quote the required deposit tier for a lot", response_model=DepositQuoteResponse, responses=PUBLIC_ERROR_RESPONSES)
async def deposit_quote(lot_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.quote_for_lot(handle, lot_id))


@router.get("/me/deposits", summary="List my deposits", response_model=DepositListResponse, responses=ME_ERROR_RESPONSES)
async def my_deposits(
    status: str | None = Query(default=None),
    auction_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return wrap(await service.list_my_deposits(handle, page, status=status, auction_id=auction_id))


@router.post("/me/deposits", summary="Start a deposit for an auction lot", response_model=DepositCreationResponse, responses=ME_ERROR_RESPONSES)
async def create_deposit(
    payload: schemas.DepositCreate,
    response: Response,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    body = await service.create_deposit_for_lot(handle, payload, key)
    response.status_code = 200 if body["replayed"] else 201
    return wrap(body)


@router.get("/me/deposits/{deposit_id}", summary="View a deposit with balances, holds and payment history", response_model=DepositResponse, responses=ME_ERROR_RESPONSES)
async def my_deposit(deposit_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.get_my_deposit(handle, deposit_id))


@router.post("/me/deposits/{deposit_id}/mpesa", summary="Retry M-Pesa STK push for an unpaid deposit", response_model=MpesaIntentResponse, responses=ME_ERROR_RESPONSES)
async def retry_deposit_mpesa(
    deposit_id: str,
    response: Response,
    payload: schemas.MpesaRetryRequest | None = None,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    msisdn = payload.msisdn_e164 if payload is not None else None
    body = await service.retry_mpesa(handle, deposit_id, msisdn, key)
    response.status_code = 200 if body["replayed"] else 201
    return wrap(body)


@router.get("/admin/deposits", summary="List deposits (admin)")
async def admin_deposits(
    status: str | None = Query(default=None),
    auction_id: str | None = Query(default=None),
    bidder_id: str | None = Query(default=None),
    bidder_number: int | None = Query(default=None),
    q: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("deposits.view")),
):
    return wrap(
        await service.admin_list_deposits(
            handle,
            page,
            status=status,
            auction_id=auction_id,
            bidder_id=bidder_id,
            bidder_number=bidder_number,
            q=q,
        )
    )


@router.get("/admin/deposits/{deposit_id}", summary="View a deposit (admin)")
async def admin_deposit(deposit_id: str, handle: TxHandle = Depends(require_permission("deposits.view"))):
    return wrap(await service.admin_get_deposit(handle, deposit_id))
