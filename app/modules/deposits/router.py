from fastapi import APIRouter, Depends, Query

from app.core.deps import TxHandle, app_tx, current_bidder, idempotency_key, require_permission
from app.core.http import PUBLIC_ERROR_RESPONSES, wrap, ok
from app.core.pagination import PageParams, page_params
from app.modules.deposits import schemas, service
from app.api_contracts.public import DepositQuoteResponse
from app.api_contracts.bidder import DepositCreationResponse, DepositListResponse, DepositResponse, MpesaIntentResponse

router = APIRouter(tags=["deposits"])


@router.get("/public/lots/{lot_id}/deposit-quote", summary="Quote the required deposit tier for a lot", response_model=DepositQuoteResponse, responses=PUBLIC_ERROR_RESPONSES)
async def deposit_quote(lot_id: str, handle: TxHandle = Depends(app_tx)):
    return wrap(await service.quote_for_lot(handle, lot_id))


@router.get("/me/deposits", summary="List my deposits", response_model=DepositListResponse)
async def my_deposits(
    status: str | None = Query(default=None),
    auction_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return ok(await service.list_my_deposits(handle, page, status=status, auction_id=auction_id))


@router.post("/me/deposits", summary="Start a deposit for an auction lot", status_code=201, response_model=DepositCreationResponse)
async def create_deposit(
    payload: schemas.DepositCreate,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    body = await service.create_deposit_for_lot(handle, payload, key)
    return ok(body, status_code=200 if body["replayed"] else 201)


@router.get("/me/deposits/{deposit_id}", summary="View a deposit with balances, holds and payment history", response_model=DepositResponse)
async def my_deposit(deposit_id: str, handle: TxHandle = Depends(current_bidder)):
    return ok(await service.get_my_deposit(handle, deposit_id))


@router.post("/me/deposits/{deposit_id}/mpesa", summary="Retry M-Pesa STK push for an unpaid deposit", status_code=201, response_model=MpesaIntentResponse)
async def retry_deposit_mpesa(
    deposit_id: str,
    payload: schemas.MpesaRetryRequest | None = None,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    msisdn = payload.msisdn_e164 if payload is not None else None
    body = await service.retry_mpesa(handle, deposit_id, msisdn, key)
    return ok(body, status_code=200 if body["replayed"] else 201)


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
    return ok(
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
    return ok(await service.admin_get_deposit(handle, deposit_id))
