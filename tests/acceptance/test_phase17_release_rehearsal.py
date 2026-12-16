"""Phase 17 release-rehearsal evidence checks."""

from pathlib import Path

import pytest

pytestmark = pytest.mark.acceptance


def test_phase17_ci_pins_postgres16_and_runs_fresh_existing_migrations():
    workflow = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    migration = Path("scripts/migrate.py").read_text(encoding="utf-8")
    assert "postgres:16" in compose
    assert "--mode fresh" in workflow
    assert "--mode existing" in workflow
    assert "schema_migrations" in migration


def test_phase17_release_gates_are_explicit():
    report = Path("docs/reports/TASK-17-release-rehearsal.md").read_text(encoding="utf-8")
    assert "MOCK" in report and "NOT RUN" in report
    assert "Keycloak" in report and "PostgreSQL 16" in report
