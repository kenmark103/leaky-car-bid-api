import hashlib
import hmac
import logging
from decimal import Decimal
from typing import Any, Protocol

from app.core.config import get_settings
from app.core.errors import DomainError
from app.core.ids import new_uuid

logger = logging.getLogger("leakeybid.mpesa")


class MPesa(Protocol):
    async def stk_push(self, *, msisdn: str, amount: Decimal, reference: str, description: str, callback_token: str) -> dict[str, Any]: ...

    async def stk_query(self, *, checkout_request_id: str) -> dict[str, Any]: ...

    async def b2c_payout(self, *, msisdn: str, amount: Decimal, reference: str, remarks: str) -> dict[str, Any]: ...


class FakeMPesa:
    """In-memory M-Pesa substitute used by tests and local development."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def stk_push(self, *, msisdn: str, amount: Decimal, reference: str, description: str, callback_token: str) -> dict[str, Any]:
        merchant_request_id = f"fake-merchant-{new_uuid()}"
        checkout_request_id = f"ws_CO_{new_uuid().replace('-', '')[:24]}"
        result = {
            "merchant_request_id": merchant_request_id,
            "checkout_request_id": checkout_request_id,
            "customer_message": "Success. Request accepted for processing",
            "response_code": "0",
        }
        self.calls.append(
            {
                "kind": "stk_push",
                "msisdn": msisdn,
                "amount": str(amount),
                "reference": reference,
                "description": description,
                "callback_token": callback_token,
                **result,
            }
        )
        logger.info("fake M-Pesa STK push %s for %s amount %s", checkout_request_id, reference, amount)
        return result

    async def stk_query(self, *, checkout_request_id: str) -> dict[str, Any]:
        self.calls.append({"kind": "stk_query", "checkout_request_id": checkout_request_id})
        return {"status": "pending", "checkout_request_id": checkout_request_id}

    async def b2c_payout(self, *, msisdn: str, amount: Decimal, reference: str, remarks: str) -> dict[str, Any]:
        conversation_id = f"fake-b2c-{new_uuid()}"
        result = {
            "conversation_id": conversation_id,
            "originator_conversation_id": f"fake-origin-{new_uuid()}",
            "response_code": "0",
            "response_description": "Accepted",
        }
        self.calls.append(
            {
                "kind": "b2c_payout",
                "msisdn": msisdn,
                "amount": str(amount),
                "reference": reference,
                "remarks": remarks,
                **result,
            }
        )
        logger.info("fake M-Pesa B2C payout %s for %s amount %s", conversation_id, reference, amount)
        return result


class DarajaMPesa:
    """Minimal Daraja placeholder until sandbox credentials are confirmed (OPEN_QUESTIONS Q3)."""

    async def stk_push(self, *, msisdn: str, amount: Decimal, reference: str, description: str, callback_token: str) -> dict[str, Any]:
        raise DomainError(503, "mpesa_unavailable", "Daraja M-Pesa STK push is not configured")

    async def stk_query(self, *, checkout_request_id: str) -> dict[str, Any]:
        raise DomainError(503, "mpesa_unavailable", "Daraja M-Pesa STK query is not configured")

    async def b2c_payout(self, *, msisdn: str, amount: Decimal, reference: str, remarks: str) -> dict[str, Any]:
        raise DomainError(503, "mpesa_unavailable", "Daraja M-Pesa B2C payout is not configured")


_mpesa: MPesa | None = None


def get_mpesa() -> MPesa:
    global _mpesa
    if _mpesa is None:
        _mpesa = FakeMPesa() if get_settings().MPESA_MODE.lower() == "fake" else DarajaMPesa()
    return _mpesa


def reset_mpesa() -> None:
    global _mpesa
    _mpesa = None


def callback_signature(raw_body: bytes) -> str:
    secret = get_settings().MPESA_CALLBACK_SECRET.encode("utf-8")
    return hmac.new(secret, raw_body, hashlib.sha256).hexdigest()


def verify_callback_signature(raw_body: bytes, signature: str | None) -> bool:
    if not signature or not isinstance(signature, str):
        return False
    expected = callback_signature(raw_body)
    return hmac.compare_digest(expected, signature.strip().lower())
