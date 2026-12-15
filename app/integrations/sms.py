import logging
from typing import Protocol

from app.core.config import get_settings
from app.core.ids import new_uuid

logger = logging.getLogger("leakeybid.sms")


class SMS(Protocol):
    async def send(self, mobile: str, text: str) -> str: ...


class FakeSMS:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send(self, mobile: str, text: str) -> str:
        message_id = f"fake-sms-{new_uuid()}"
        self.messages.append({"id": message_id, "mobile": mobile, "text": text})
        logger.info("fake sms to %s: %s", mobile, text)
        return message_id


_sms: SMS | None = None


def get_sms() -> SMS:
    global _sms
    if _sms is None:
        _sms = FakeSMS()
    return _sms


def reset_sms() -> None:
    global _sms
    _sms = FakeSMS()
