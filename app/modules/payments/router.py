from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile

from app.api_contracts.bidder import (
    BankTransferClaimResponse,
    BankTransferListResponse,
    BankTransferResponse,
    PaymentIntentListResponse,
    PaymentIntentResponse,
    PaymentListResponse,
    PaymentResponse,
)
from app.api_contracts.system import HookResponse
from app.core.deps import (
    TxHandle,
    current_bidder,
    idempotency_key,
    require_permission,
    worker_tx,
)
from app.core.http import ME_ERROR_RESPONSES, wrap
from app.core.pagination import PageParams, page_params
from app.modules.payments import schemas, service

router = APIRouter(tags=["payments"])


# ---------------------------------------------------------------- hooks
@router.post("/hooks/mpesa", summary="Receive a signed M-Pesa STK callback", response_model=HookResponse)
async def mpesa_callback(request: Request, handle: TxHandle = Depends(worker_tx)):
    raw_body = await request.body()
    signature = request.headers.get("x-mpesa-signature")
    token = request.headers.get("x-payment-callback-token") or request.query_params.get("token")
    return wrap(await service.handle_mpesa_callback(handle, raw_body, signature, token))


@router.post("/hooks/mpesa/paybill", summary="Receive a signed M-Pesa paybill callback", response_model=HookResponse)
async def mpesa_paybill_callback(request: Request, handle: TxHandle = Depends(worker_tx)):
    raw_body = await request.body()
    signature = request.headers.get("x-mpesa-signature")
    token = request.headers.get("x-payment-callback-token") or request.query_params.get("token")
    return wrap(await service.handle_paybill_callback(handle, raw_body, signature, token))


# ---------------------------------------------------------------- bidder
@router.get("/me/payment-intents", summary="List my payment intents with screen status", response_model=PaymentIntentListResponse, responses=ME_ERROR_RESPONSES)
async def my_intents(
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return wrap(await service.list_my_intents(handle, page, status))


@router.get("/me/payment-intents/{intent_id}", summary="Poll one of my payment intents and its M-Pesa transactions", response_model=PaymentIntentResponse, responses=ME_ERROR_RESPONSES)
async def my_intent(intent_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.get_my_intent(handle, intent_id))


@router.get("/me/payments", summary="List my confirmed payments", response_model=PaymentListResponse, responses=ME_ERROR_RESPONSES)
async def my_payments(
    method: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return wrap(await service.list_my_payments(handle, page, method))


@router.post("/me/payments/bank-transfers", summary="Claim a bank transfer payment for an intent", status_code=201, response_model=BankTransferClaimResponse, responses=ME_ERROR_RESPONSES)
async def claim_bank_transfer(
    payload: schemas.BankTransferClaim,
    response: Response,
    handle: TxHandle = Depends(current_bidder),
    key: str = Depends(idempotency_key),
):
    body = await service.claim_bank_transfer(handle, payload, key)
    response.status_code = 200 if body["replayed"] else 201
    return wrap(body)


@router.get("/me/payments/{payment_id}", summary="View one of my payments", response_model=PaymentResponse, responses=ME_ERROR_RESPONSES)
async def my_payment(payment_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.get_my_payment(handle, payment_id))


@router.get("/me/bank-transfers", summary="List my bank transfer claims", response_model=BankTransferListResponse, responses=ME_ERROR_RESPONSES)
async def my_transfers(
    status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(current_bidder),
):
    return wrap(await service.list_my_transfers(handle, page, status))


@router.get("/me/bank-transfers/{transfer_id}", summary="View one of my bank transfer claims", response_model=BankTransferResponse, responses=ME_ERROR_RESPONSES)
async def my_transfer(transfer_id: str, handle: TxHandle = Depends(current_bidder)):
    return wrap(await service.get_my_transfer(handle, transfer_id))


# ---------------------------------------------------------------- admin reads
@router.get("/admin/payments", summary="List payments (finance)")
async def admin_payments(
    bidder_id: str | None = Query(default=None),
    method: str | None = Query(default=None),
    payment_intent_id: str | None = Query(default=None),
    bank_transfer_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("payments.view")),
):
    return wrap(
        await service.admin_list_payments(
            handle,
            page,
            bidder_id=bidder_id,
            method=method,
            payment_intent_id=payment_intent_id,
            bank_transfer_id=bank_transfer_id,
        )
    )


@router.get("/admin/payments/{payment_id}", summary="View a payment (finance)")
async def admin_payment(payment_id: str, handle: TxHandle = Depends(require_permission("payments.view"))):
    return wrap(await service.admin_get_payment(handle, payment_id))


@router.get("/admin/payment-intents", summary="List payment intents (finance)")
async def admin_intents(
    bidder_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    method: str | None = Query(default=None),
    purpose: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("payments.view")),
):
    return wrap(
        await service.admin_list_intents(
            handle, page, bidder_id=bidder_id, status=status, method=method, purpose=purpose
        )
    )


@router.get("/admin/payment-intents/{intent_id}", summary="View a payment intent with M-Pesa transactions")
async def admin_intent(intent_id: str, handle: TxHandle = Depends(require_permission("payments.view"))):
    return wrap(await service.admin_get_intent(handle, intent_id))


@router.get("/admin/bank-transfers", summary="List bank transfer claims (finance)")
async def admin_transfers(
    bidder_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    payment_intent_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("payments.view")),
):
    return wrap(
        await service.admin_list_transfers(
            handle, page, bidder_id=bidder_id, status=status, payment_intent_id=payment_intent_id
        )
    )


@router.get("/admin/bank-transfers/{transfer_id}", summary="View a bank transfer with match, approvals and payment")
async def admin_transfer(transfer_id: str, handle: TxHandle = Depends(require_permission("payments.view"))):
    return wrap(await service.admin_get_transfer(handle, transfer_id))


@router.get("/admin/statement-lines", summary="List bank statement lines (finance)")
async def admin_statement_lines(
    statement_file_id: str | None = Query(default=None),
    account_last4: str | None = Query(default=None),
    match_status: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("payments.view")),
):
    return wrap(
        await service.admin_list_statement_lines(
            handle,
            page,
            statement_file_id=statement_file_id,
            account_last4=account_last4,
            match_status=match_status,
        )
    )


@router.get("/admin/statement-lines/{line_id}", summary="View a statement line with its match and transfer")
async def admin_statement_line(line_id: str, handle: TxHandle = Depends(require_permission("payments.view"))):
    return wrap(await service.admin_get_statement_line(handle, line_id))


@router.get("/admin/reconciliation", summary="Reconciliation list with summary counts (finance)")
async def admin_reconciliation(
    status: str | None = Query(default=None),
    bank_transfer_id: str | None = Query(default=None),
    statement_line_id: str | None = Query(default=None),
    page: PageParams = Depends(page_params),
    handle: TxHandle = Depends(require_permission("payments.view")),
):
    return wrap(
        await service.reconciliation(
            handle, page, status=status, bank_transfer_id=bank_transfer_id, statement_line_id=statement_line_id
        )
    )


# ---------------------------------------------------------------- finance writes
@router.patch("/admin/bank-transfers/{transfer_id}/query-note", summary="Add or update a query note on a bank transfer")
async def update_query_note(
    transfer_id: str,
    payload: schemas.QueryNoteUpdate,
    handle: TxHandle = Depends(require_permission("payments.confirm")),
):
    return wrap(await service.update_query_note(handle, transfer_id, payload))


@router.post("/admin/bank-transfers/{transfer_id}/match", summary="Match a bank transfer to a statement line")
async def match_transfer(
    transfer_id: str,
    payload: schemas.BankTransferMatchRequest,
    handle: TxHandle = Depends(require_permission("payments.confirm")),
    key: str = Depends(idempotency_key),
):
    return wrap(await service.match_transfer(handle, transfer_id, payload, key))


@router.post("/admin/bank-transfers/{transfer_id}/confirm", summary="Confirm a matched bank transfer with an approved request")
async def confirm_transfer(
    transfer_id: str,
    payload: schemas.BankTransferConfirmRequest | None = None,
    handle: TxHandle = Depends(require_permission("payments.confirm")),
    key: str = Depends(idempotency_key),
):
    body = payload or schemas.BankTransferConfirmRequest()
    return wrap(await service.confirm_transfer(handle, transfer_id, body, key))


@router.post("/admin/statement-lines", summary="Import statement lines from a JSON batch", status_code=201)
async def import_statement_batch(
    payload: schemas.StatementBatchIn,
    handle: TxHandle = Depends(require_permission("payments.confirm")),
):
    return wrap(await service.import_statement_batch(handle, payload))


@router.post("/admin/statement-lines/import", summary="Import statement lines from a CSV file", status_code=201)
async def import_statement_csv(
    file: UploadFile = File(...),
    account_last4: str = Form(...),
    handle: TxHandle = Depends(require_permission("payments.confirm")),
):
    data = await file.read()
    return wrap(
        await service.import_statement_csv(
            handle,
            data=data,
            filename=file.filename or "statement.csv",
            mime_type=(file.content_type or "text/csv").lower(),
            account_last4=account_last4,
        ),
    )
