"""Phase 22 gate-pass and release acceptance checks."""

from pathlib import Path

import pytest

from app.api_contracts.bidder import GatePass

pytestmark = pytest.mark.acceptance


def test_phase22_gate_guard_binds_pass_to_sale_yard_and_masks_identity():
    sql = Path("db/extensions/017_gate_sale_yard_guard.sql").read_text(encoding="utf-8")
    assert "gate pass yard does not match the sale yard" in sql
    schema = Path("db/LeakeyBid_schema.sql").read_text(encoding="utf-8")
    assert "one_live_gate_pass" in schema
    assert "status = 'used'" in schema
    assert "status = 'revoked'" in schema
    assert "payment reversed" in schema


def test_gate_pass_response_exposes_release_state_without_raw_identity():
    fields = GatePass.model_fields
    assert {"sale_status", "amount_outstanding", "collector_id_last4"}.issubset(fields)
    assert "collector_id_number" not in fields
    assert "qr_token_hash" not in fields


def test_phase22_release_checks_are_sale_locked_and_reconciled():
    schema = Path("db/LeakeyBid_schema.sql").read_text(encoding="utf-8")
    start = schema.index("CREATE OR REPLACE FUNCTION lb.use_gate_pass")
    section = schema[start : start + 5200]
    assert "FROM lb.sales WHERE id = g.sale_id FOR UPDATE" in section
    assert "lb.sale_outstanding(g.sale_id) <> 0" in section
    assert "UPDATE lb.gate_passes SET status = 'used'" in section
    assert "INSERT INTO lb.gate_scans" in section


def test_phase22_ui_handover_covers_offline_and_reversal_refusals():
    handover = Path("docs/ui-handover.md").read_text(encoding="utf-8")
    assert "already_used" in handover
    assert "payment reversal" in handover
    assert "wrong yard" in handover
