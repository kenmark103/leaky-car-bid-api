import random
import re

import asyncpg

from app.integrations.sms import get_sms
from tests.conftest import TEST_URLS


def unique_mobile() -> str:
    return "+2547" + "".join(str(random.randint(0, 9)) for _ in range(8))


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}.{random.randint(100000, 999999999)}@example.test"


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def staff_login(client, email: str = "admin@leakeybid.test") -> dict:
    started = await client.post("/api/v1/auth/staff/login", json={"email": email})
    assert started.status_code == 200, started.text
    body = response_data(started)
    messages = getattr(get_sms(), "messages", [])
    code = re.search(r"code is (\d+)", messages[-1]["text"]).group(1)
    verified = await client.post(
        "/api/v1/auth/staff/login/verify",
        json={"challenge_token": body["challenge_token"], "code": code},
    )
    assert verified.status_code == 200, verified.text
    return response_data(verified)


async def admin_token(client, email: str = "admin@leakeybid.test") -> str:
    return (await staff_login(client, email))["access_token"]


async def register_bidder(client, *, mobile: str | None = None, email: str | None = None, full_name: str = "Test Bidder") -> dict:
    mobile = mobile or unique_mobile()
    payload = {
        "kind": "individual",
        "full_name": full_name,
        "email": email if email is not None else unique_email("bidder"),
        "mobile_e164": mobile,
        "id_type": "national_id",
        "id_number": f"ID{random.randint(100000, 999999999)}",
        "id_country": "KE",
    }
    resp = await client.post("/api/v1/auth/bidder/register", json=payload)
    assert resp.status_code == 201, resp.text
    reg = resp.json()["data"]
    verified = await client.post(
        "/api/v1/auth/bidder/otp/verify",
        json={
            "otp_challenge_id": reg["otp_challenge_id"],
            "mobile_e164": mobile,
            "code": reg["dev_code"],
            "device_id": "test-device",
        },
    )
    assert verified.status_code == 200, verified.text
    return verified.json()["data"]


async def owner_conn():
    dsn = TEST_URLS["DATABASE_URL_OWNER"].replace("postgresql+asyncpg://", "postgresql://")
    return await asyncpg.connect(dsn)


async def _unused():
    return None
def response_data(response):
    body = response.json()
    assert set(body) == {"data"}, body
    return body["data"]

