from app.core.errors import DomainError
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
    stk = None
    return {"replayed": result["replayed"], "payment_intent": intent_view(intent), "stk_push": stk}

