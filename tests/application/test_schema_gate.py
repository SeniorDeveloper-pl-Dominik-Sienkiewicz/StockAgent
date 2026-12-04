"""NIEZ-30: bramka schematu — flagi bez swojej migracji wyłączają się na start.

Decyzja właściciela (2026-10-24), doprecyzowana w D-21: gdy baza nie odpowiada albo
zwraca coś, co nie jest wersją, flagi ZOSTAJĄ (fail-open), a ostrzeżenie trafia do logu
i summary — bez alertu w mailu. Brak funkcji `schema_version()` (`NotFound`) to wersja 0:
każda włączona flaga z migracją wyłącza się z alertem.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from src.application.errors import NotFound, ProviderUnavailable
from src.application.schema_gate import SCHEMA_ALERT_SOURCE, evaluate_schema_gate
from src.domain.quota import QuotaSeverity

NOW = datetime(2026, 10, 26, 5, 30, tzinfo=UTC)


def _source(result: object) -> MagicMock:
    source = MagicMock()
    source.schema_version.return_value = result
    return source


def test_a_flag_ahead_of_the_schema_is_disabled_with_a_warning_alert() -> None:
    outcome = evaluate_schema_gate(
        _source(19), {"receipts_enabled": True, "model_routing_enabled": True}, now=NOW
    )

    assert outcome.schema_version == 19
    assert outcome.disabled == frozenset({"receipts_enabled"})
    assert outcome.alert is not None
    assert outcome.alert.source == SCHEMA_ALERT_SOURCE
    assert outcome.alert.severity is QuotaSeverity.WARNING
    assert outcome.alert.occurred_at == NOW
    assert "receipts_enabled" in outcome.alert.message
    assert "19" in outcome.alert.message
    assert "DB Migrate" in outcome.alert.action


def test_every_disabled_flag_is_named_once_in_the_alert() -> None:
    outcome = evaluate_schema_gate(
        _source(19),
        {"shock_alerts_enabled": True, "receipts_enabled": True, "model_scorecard_enabled": True},
        now=NOW,
    )

    assert outcome.disabled == frozenset({"shock_alerts_enabled", "receipts_enabled"})
    assert outcome.alert is not None
    for flag in outcome.disabled:
        assert outcome.alert.message.count(flag) == 1


def test_a_migrated_database_changes_nothing() -> None:
    outcome = evaluate_schema_gate(_source(71), {"receipts_enabled": True}, now=NOW)

    assert outcome.schema_version == 71
    assert outcome.disabled == frozenset()
    assert outcome.alert is None


def test_missing_schema_version_switches_off_flags_needing_071_or_later(
    caplog: pytest.LogCaptureFixture,
) -> None:
    source = MagicMock()
    source.schema_version.side_effect = NotFound("PGRST202")

    with caplog.at_level(logging.WARNING):
        outcome = evaluate_schema_gate(
            source, {"paper_ledger_enabled": True, "receipts_enabled": False}, now=NOW
        )

    assert outcome.disabled == frozenset({"paper_ledger_enabled"})
    assert outcome.alert is not None
    assert outcome.alert.severity is QuotaSeverity.WARNING
    assert outcome.alert.source == SCHEMA_ALERT_SOURCE
    assert "schema_version()" in outcome.alert.message
    assert "071" in outcome.alert.message
    assert "paper_ledger_enabled" in outcome.alert.message
    assert "DB Migrate" in outcome.alert.action
    assert "switched off for this run" in caplog.text


def test_missing_schema_version_also_switches_off_flags_below_071() -> None:
    source = MagicMock()
    source.schema_version.side_effect = NotFound("PGRST202")

    outcome = evaluate_schema_gate(source, {"stale_quote_enabled": True}, now=NOW)

    assert outcome.schema_version == 0
    assert outcome.disabled == frozenset({"stale_quote_enabled"})
    assert outcome.alert is not None


def test_unreachable_database_keeps_flags_on(caplog: pytest.LogCaptureFixture) -> None:
    source = MagicMock()
    source.schema_version.side_effect = ProviderUnavailable("down")

    with caplog.at_level(logging.WARNING):
        outcome = evaluate_schema_gate(source, {"receipts_enabled": True}, now=NOW)

    assert outcome.schema_version is None
    assert outcome.disabled == frozenset()
    assert outcome.alert is None
    assert "ProviderUnavailable" in caplog.text
    assert "left on" in caplog.text


@pytest.mark.parametrize("unknown", [None, "70", True, MagicMock()], ids=repr)
def test_an_unknown_version_is_never_read_as_zero(
    unknown: object, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        outcome = evaluate_schema_gate(_source(unknown), {"receipts_enabled": True}, now=NOW)

    assert outcome.schema_version is None
    assert outcome.disabled == frozenset()
    assert outcome.alert is None
    assert "left on" in caplog.text
