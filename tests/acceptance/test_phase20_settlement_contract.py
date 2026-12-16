"""Task 20 settlement read-model and scheduler safety checks."""

from pathlib import Path

import pytest

from app.api_contracts.bidder import Sale

pytestmark = pytest.mark.acceptance


def test_sale_contract_exposes_authoritative_payment_and_collector_fields():
    fields = Sale.model_fields
    assert {"instalments", "amount_paid", "amount_outstanding", "paid_in_full_at", "collector_name", "collector_id_last4"}.issubset(fields)


def test_overdue_migration_is_non_destructive_and_keeps_default_approval_controlled():
    sql = Path("db/extensions/014_task20_settlement_read_model.sql").read_text(encoding="utf-8")
    assert "status = 'overdue'" in sql
    assert "lb.instalment_paid(id) < amount_due" in sql
    assert "default, forfeiture, and re-auction remain approval-controlled" in sql
    assert "DROP TABLE" not in sql.upper()


def test_scheduler_runs_overdue_marking_as_a_separate_retryable_job():
    worker = Path("app/workers/scheduler.py").read_text(encoding="utf-8")
    assert "mark_overdue_sale_instalments" in worker
    assert '"overdue_instalments"' in worker
