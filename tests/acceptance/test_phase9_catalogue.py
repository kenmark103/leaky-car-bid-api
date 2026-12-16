"""Task 09 acceptance checks for the public catalogue contract."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.errors import DomainError
from app.core.pagination import PageParams
from app.modules.lots import repo, service

pytestmark = pytest.mark.acceptance


async def test_phase9_public_search_forwards_date_and_price_guide_filters(monkeypatch):
    captured = {}

    async def fake_search(handle, page, **kwargs):
        captured.update(kwargs)
        return {"items": [], "next_cursor": None, "facets": {}}

    monkeypatch.setattr(repo, "public_search", fake_search)
    result = await service.public_search(
        SimpleNamespace(),
        PageParams(limit=20, offset=0),
        q="Toyota",
        make_id=1,
        model_id=2,
        year_from=2018,
        year_to=2022,
        condition="starts_drives",
        category="sedan",
        price_min=Decimal("300000"),
        price_max=Decimal("700000"),
        yard_id="11111111-1111-1111-1111-111111111111",
        auction_id=None,
        auction_date_from=date(2026, 1, 1),
        auction_date_to=date(2026, 12, 31),
        sort="price_asc",
    )

    assert result["items"] == []
    assert captured["auction_date_from"] == date(2026, 1, 1)
    assert captured["auction_date_to"] == date(2026, 12, 31)
    assert captured["price_min"] == Decimal("300000")
    assert captured["price_max"] == Decimal("700000")


async def test_phase9_reversed_auction_date_range_is_rejected():
    with pytest.raises(DomainError) as denied:
        await service.public_search(
            SimpleNamespace(),
            PageParams(limit=20, offset=0),
            q=None,
            make_id=None,
            model_id=None,
            year_from=None,
            year_to=None,
            condition=None,
            category=None,
            price_min=None,
            price_max=None,
            yard_id=None,
            auction_id=None,
            auction_date_from=date(2026, 12, 31),
            auction_date_to=date(2026, 1, 1),
            sort="closing_soon",
        )
    assert denied.value.code == "validation_failed"


async def test_phase9_public_detail_returns_only_signed_public_pdf_links(monkeypatch):
    async def fake_get_lot(handle, lot_id):
        return {"id": lot_id, "listing_id": "22222222-2222-2222-2222-222222222222"}

    async def fake_media(handle, listing_id):
        return [{"id": "media", "storage_key": "listings/photo.jpg", "kind": "photo"}]

    async def fake_documents(handle, listing_id):
        return [{"id": "doc", "storage_key": "documents/report.pdf", "kind": "inspection_report", "filename": "report.pdf", "mime_type": "application/pdf"}]

    async def fake_conditions(handle, listing_id):
        return []

    async def fake_damage(handle, listing_id):
        return []

    class FakeStorage:
        def signed_url(self, key):
            return f"signed://{key}"

    monkeypatch.setattr(repo, "public_get_lot", fake_get_lot)
    monkeypatch.setattr(repo, "public_lot_media", fake_media)
    monkeypatch.setattr(repo, "public_lot_documents", fake_documents)
    monkeypatch.setattr(repo, "public_lot_conditions", fake_conditions)
    monkeypatch.setattr(repo, "public_lot_damage", fake_damage)
    monkeypatch.setattr(service, "get_storage", lambda: FakeStorage())

    result = await service.public_get_lot(SimpleNamespace(), "11111111-1111-1111-1111-111111111111")

    assert result["media"][0]["url"] == "signed://listings/photo.jpg"
    assert "storage_key" not in result["media"][0]
    assert result["public_documents"][0]["url"] == "signed://documents/report.pdf"
    assert "storage_key" not in result["public_documents"][0]
