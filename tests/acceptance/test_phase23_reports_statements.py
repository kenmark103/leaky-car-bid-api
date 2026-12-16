"""Phase 23 reporting and consignor statement acceptance checks."""

from pathlib import Path

import pytest

pytestmark = pytest.mark.acceptance


def test_phase23_has_ledger_reconciliation_and_delivery_outbox():
    sql = Path("db/extensions/018_reports_statements_hardening.sql").read_text(encoding="utf-8")
    assert "statement_delivery_outbox" in sql
    assert "guard_sent_statement" in sql
    assert "ledger_reconciliation" in sql
    assert "CREATE TABLE" in sql and "DROP TABLE" not in sql.upper()


def test_statement_preview_uses_authoritative_outstanding_balance():
    repo = Path("app/modules/statements/repo.py").read_text(encoding="utf-8")
    assert "lb.sale_outstanding(s.id) = 0" in repo
    assert "pg_advisory_xact_lock" in repo


def test_report_endpoint_and_worker_queue_are_explicit():
    router = Path("app/modules/reports/router.py").read_text(encoding="utf-8")
    worker = Path("app/workers/scheduler.py").read_text(encoding="utf-8")
    assert "/admin/reports/ledger-reconciliation" in router
    assert "statement_delivery_queue" in worker


def test_phase23_ui_handover_states_ledger_and_statement_versions():
    handover = Path("docs/ui-handover.md").read_text(encoding="utf-8")
    assert "ledger-reconciliation" in handover
    assert "statement version" in handover
    assert "failed delivery" in handover
