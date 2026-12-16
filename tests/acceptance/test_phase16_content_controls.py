"""Phase 16 acceptance checks for content, settings, approvals, and audit."""

from types import SimpleNamespace

import pytest

from app.core.errors import DomainError
from app.modules.approvals import service as approval_service
from app.modules.content import service as content_service
from app.modules.settings import service as settings_service

pytestmark = pytest.mark.acceptance


def handle(**staff):
    return SimpleNamespace(ctx=SimpleNamespace(actor_id="staff-1", approval_id=None, reason=None), staff=staff or {"permissions": {"approve_settings"}})


@pytest.mark.asyncio
async def test_phase16_terms_publication_records_publisher(monkeypatch):
    captured = {}

    async def get_terms(*args):
        return {"id": "term-1", "status": "draft"}

    async def publish(*args):
        captured["actor"] = args[-1]
        return {"id": "term-1", "status": "published"}

    monkeypatch.setattr(content_service.repo, "get_terms", get_terms)
    monkeypatch.setattr(content_service.repo, "publish_terms", publish)
    result = await content_service.publish_terms(handle(), "00000000-0000-0000-0000-000000000001")
    assert result["status"] == "published"
    assert captured["actor"] == "staff-1"


@pytest.mark.asyncio
async def test_phase16_settings_publication_binds_approval(monkeypatch):
    captured = {}

    async def version(*args):
        return {"id": "settings-1", "status": "draft"}

    async def bind(*args):
        captured["approval"] = args[0].ctx.approval_id

    async def publish(*args):
        return {"id": "settings-1"}

    async def current(*args):
        return {"id": "settings-1", "status": "in_force"}

    monkeypatch.setattr(settings_service, "get_version", version)
    monkeypatch.setattr(settings_service, "bind_actor", bind)
    monkeypatch.setattr(settings_service.repo, "publish_version", publish)
    monkeypatch.setattr(settings_service.repo, "current_settings", current)
    result = await settings_service.publish_version(handle(), "settings-1", SimpleNamespace(approval_id="00000000-0000-0000-0000-000000000001", reason="approved"))
    assert result["status"] == "in_force"
    assert captured["approval"] == "00000000-0000-0000-0000-000000000001"


@pytest.mark.asyncio
async def test_phase16_approval_cannot_be_decided_by_requester(monkeypatch):
    async def request(*args):
        return {"status": "pending", "requested_by": "staff-1", "subject_type": "approval", "subject_id": "00000000-0000-0000-0000-000000000001"}

    monkeypatch.setattr(approval_service, "get_request", request)
    with pytest.raises(DomainError) as denied:
        await approval_service.decide(handle(permissions={"approve_settings"}), "approval-1", "approved", None)
    assert denied.value.code == "self_approval_forbidden"
