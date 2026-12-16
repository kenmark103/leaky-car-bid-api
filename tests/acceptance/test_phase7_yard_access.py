"""Phase 7 acceptance checks for actual-resource yard authorization.

These are deliberately mock-backed: they exercise the authorization boundary
without depending on a particular Keycloak tenant or seeded staff identities.
"""

import pytest

from app.core.context import RequestContext
from app.core.deps import TxHandle, assert_yard_access
from app.core.errors import DomainError
from app.core.pagination import PageParams
from app.modules.listings import service as listings_service
from app.modules.media import service as media_service

pytestmark = pytest.mark.acceptance


def staff_handle(role="clerk", yard_ids=None):
    return TxHandle(
        conn=None,
        ctx=RequestContext(actor_role=role),
        pool="backoffice",
        staff={"yard_ids": list(yard_ids or [])},
    )


async def test_phase7_mock_yard_membership_allows_only_assigned_resources():
    handle = staff_handle(yard_ids=["yard-1"])

    await assert_yard_access(handle, "yard-1")

    with pytest.raises(DomainError) as denied:
        await assert_yard_access(handle, "yard-2")
    assert denied.value.status_code == 403
    assert denied.value.code == "forbidden"


async def test_phase7_mock_admin_role_is_cross_yard():
    await assert_yard_access(staff_handle(role="admin"), "yard-2")


async def test_phase7_mock_listing_detail_checks_actual_listing_yard(monkeypatch):
    async def fake_get_listing(handle, listing_id):
        return {"id": listing_id, "yard_id": "yard-2", "status": "published"}

    monkeypatch.setattr(listings_service.repo, "get_listing", fake_get_listing)
    handle = staff_handle(yard_ids=["yard-1"])

    with pytest.raises(DomainError) as denied:
        await listings_service.get_listing(handle, "11111111-1111-1111-1111-111111111111")
    assert denied.value.status_code == 403


async def test_phase7_mock_listing_list_passes_assigned_yards_to_repository(monkeypatch):
    captured = {}

    async def fake_list_listings(handle, page, status, q, consignor_id, yard_id, include_discarded, allowed_yard_ids=None):
        captured["allowed_yard_ids"] = allowed_yard_ids
        return {"items": [], "next_cursor": None}

    monkeypatch.setattr(listings_service.repo, "list_listings", fake_list_listings)
    result = await listings_service.list_listings(
        staff_handle(yard_ids=["yard-1"]),
        PageParams(limit=20, offset=0),
        None,
        None,
        None,
        None,
        False,
    )

    assert result == {"items": [], "next_cursor": None}
    assert captured["allowed_yard_ids"] == ["yard-1"]


async def test_phase7_mock_media_checks_actual_listing_yard(monkeypatch):
    async def fake_listing_info(handle, listing_id):
        return {"id": listing_id, "yard_id": "yard-2", "status": "published", "discarded_at": None}

    monkeypatch.setattr(media_service.repo, "listing_info", fake_listing_info)
    handle = staff_handle(yard_ids=["yard-1"])

    with pytest.raises(DomainError) as denied:
        await media_service._listing(handle, "11111111-1111-1111-1111-111111111111")
    assert denied.value.status_code == 403
