"""NIEZ-30: bramka schematu na starcie przebiegu.

Flaga zależna od migracji, włączona przed jej zaaplikowaniem, kończy się PGRST204 i
gubi cały zapis predykcji. Entry-point pyta bazę o najwyższą zaaplikowaną migrację
(`schema_version()`, migracja 071) i dostaje tu listę flag do wyłączenia na czas
przebiegu razem z alertem do bannera maila.

Brak samej funkcji `schema_version()` (`NotFound`, migracja 071 nieobecna) to dowód,
nie wątpliwość (D-21): baza stoi przed 071, więc wynik czyta wersję 0 i wyłącza każdą
włączoną flagę z migracją, z alertem WARNING w bannerze maila.

Decyzja właściciela (2026-10-24), fail-open dla reszty: gdy wersji nie da się ustalić
(baza nie odpowiada, rejestr migracji pusty, odpowiedź nie jest liczbą), flagi ZOSTAJĄ.
Wynik niesie wtedy `schema_version = None`, a ostrzeżenie idzie do logu; alertu w mailu
nie ma, bo to brak informacji, nie dowód rozjazdu. Zamiana wyniku na `Settings` i podsumowanie
przebiegu należą do entry-pointu — warstwa application nie zna konfiguracji.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.application.errors import NotFound, PortError
from src.domain.feature_requirements import FLAG_REQUIRED_MIGRATION, flags_missing_migration
from src.domain.quota import QuotaAlert, QuotaSeverity

logger = logging.getLogger(__name__)

SCHEMA_ALERT_SOURCE = "Schemat bazy"


class SchemaVersionSource(Protocol):
    """Port, który umie podać numer najnowszej zaaplikowanej migracji."""

    def schema_version(self) -> int | None: ...


@dataclass(frozen=True)
class SchemaGateOutcome:
    """`schema_version` None = nie wiadomo (flagi zostają); `alert` tylko przy wyłączeniu."""

    schema_version: int | None
    disabled: frozenset[str]
    alert: QuotaAlert | None


def evaluate_schema_gate(
    source: SchemaVersionSource, enabled: Mapping[str, bool], *, now: datetime
) -> SchemaGateOutcome:
    """Które z włączonych flag `enabled` czekają na migrację, której baza jeszcze nie ma.

    Brak funkcji (`NotFound`) to wersja 0 (D-21). Inny błąd portu (awaria bazy) i odpowiedź,
    która nie jest liczbą całkowitą, oznaczają „nie wiem”: flagi zostają, w logu WARNING."""
    try:
        version = source.schema_version()
    except NotFound:
        return _gate(0, enabled, now=now, missing_probe=True)
    except PortError as exc:
        logger.warning(
            "Schema probe unavailable (%s) — migration-bound flags left on", type(exc).__name__
        )
        return _unknown()
    if isinstance(version, bool) or not isinstance(version, int):
        logger.warning(
            "Schema version unknown (registry missing or empty) — migration-bound flags left on"
        )
        return _unknown()
    return _gate(version, enabled, now=now, missing_probe=False)


def _gate(
    version: int, enabled: Mapping[str, bool], *, now: datetime, missing_probe: bool
) -> SchemaGateOutcome:
    disabled = flags_missing_migration(enabled, schema_version=version)
    if not disabled:
        return SchemaGateOutcome(schema_version=version, disabled=frozenset(), alert=None)
    needed = ", ".join(
        f"{flag} (needs {FLAG_REQUIRED_MIGRATION[flag]:03d})" for flag in sorted(disabled)
    )
    logger.warning("Database is at migration %d — switched off for this run: %s", version, needed)
    message = (
        _missing_probe_message(disabled) if missing_probe else _behind_message(version, disabled)
    )
    return SchemaGateOutcome(schema_version=version, disabled=disabled, alert=_alert(message, now))


def _unknown() -> SchemaGateOutcome:
    return SchemaGateOutcome(schema_version=None, disabled=frozenset(), alert=None)


def _behind_message(version: int, disabled: frozenset[str]) -> str:
    return (
        f"Baza ma migracje do {version:03d}, więc na ten przebieg wyłączono flagi "
        f"czekające na nowsze: {', '.join(sorted(disabled))}."
    )


def _missing_probe_message(disabled: frozenset[str]) -> str:
    return (
        "Baza nie ma funkcji schema_version() (migracja 071), więc na ten przebieg "
        f"wyłączono każdą flagę zależną od migracji: {', '.join(sorted(disabled))}."
    )


def _alert(message: str, now: datetime) -> QuotaAlert:
    return QuotaAlert(
        source=SCHEMA_ALERT_SOURCE,
        severity=QuotaSeverity.WARNING,
        message=message,
        action=(
            "Uruchom workflow „DB Migrate (manual)” (najpierw dry_run); kolejny przebieg "
            "włączy flagi sam."
        ),
        occurred_at=now,
    )
