from app.core.errors import DomainError
from decimal import Decimal
from app.integrations.mpesa import get_mpesa
from app.modules.payments import repo as payments_repo
from app.modules.payments.views import intent_view
from . import repo

async def mine(handle, bidder_id):
    return {"items": await repo.list_sales(handle, bidder_id), "next_cursor": None}

async def one(handle, sale_id, bidder_id=None):
    row = await repo.get_sale(handle, sale_id, bidder_id)
    if not row: raise DomainError(404, "not_found", "Sale not found")
    return row

async def create_payment_intent(handle, sale_id, bidder_id, payload, key):
    method = payload.method.strip().lower()
    if method not in {"mpesa", "bank"}:
        raise DomainError(422, "invalid_value", "method must be mpesa or bank")
    result = await repo.create_payment_intent(handle, bidder_id, sale_id, payload.instalment_id, method, key, payload.msisdn_e164)
    intent = await payments_repo.get_intent(handle, result["payment_intent_id"], bidder_id=bidder_id)
    stk = None
    if not result["replayed"] and method == "mpesa":
        if not intent.get("msisdn_e164"):
            raise DomainError(422, "validation_failed", "msisdn_e164 is required for M-Pesa")
        response = await get_mpesa().stk_push(msisdn=str(intent["msisdn_e164"]), amount=Decimal(str(intent["amount"])), reference=intent["reference"], description=f"LeakeyBid instalment {intent['reference']}")
        await payments_repo.register_stk_checkout(handle, result["payment_intent_id"], response.get("merchant_request_id"), response.get("checkout_request_id"))
        await payments_repo.update_intent_status(handle, result["payment_intent_id"], "waiting_pin")
        intent = await payments_repo.get_intent(handle, result["payment_intent_id"], bidder_id=bidder_id)
        stk = {k: response.get(k) for k in ("merchant_request_id", "checkout_request_id", "customer_message", "response_code")}
    return {"replayed": result["replayed"], "payment_intent": intent_view(intent), "stk_push": stk}

