"""Deadman entry point — mail, gdy job, który powinien chodzić, zamilkł (NIEZ-11).

Brak maila wyglądał dotąd identycznie jak spokojny tydzień, a Slow Loop mógł paść
po cichu. Cron raz dziennie (`deadman_daily.yml`) czyta ostatnie ślady życia jobów
w bazie i porównuje je z oczekiwaniami z config.toml (`liveness_*_max_gap_h`;
0 = job świadomie wstrzymany, np. Fast Loop wg decyzji 2). Spóźnienie → jeden mail
przez Resend na przebieg, więc przy dziennym cronie najwyżej jeden na dobę.

Ślady życia: najnowszy `price_snapshots.timestamp` (Fast Loop), najnowszy wiersz
`model_scorecards` (Slow Loop zapisuje go per symbol także przy pominięciu) i najnowszy
wiersz `cycle_runs` z `loop='watch'` (Shock Watch, D-19) — ten ostatni tylko, gdy po
bramce schematu `cycle_runs_enabled` jest włączone, bo tylko wtedy watch go pisze.
Fast Loop liczy się w dniach handlowych NYSE (kalendarz sesji z ALR-15), więc weekend
i święto nie dają fałszywego alarmu; Slow Loop zostaje przy regule godzinowej.

Monitor bazy (NIEZ-28): projekt Supabase jest na planie Free, który wstrzymuje
projekt po 7 dniach bez aktywności. Przy wstrzymanym Fast Loopie jedynym ruchem do
bazy jest cotygodniowy Slow Loop, więc każdy przebieg najpierw czyta jeden wiersz
`price_snapshots` (tylko odczyt). Brak odpowiedzi → osobny mail deadmana. To jawny
monitor, nie udawana aktywność: nie gwarantuje, że Supabase projektu nie wstrzyma.

FinOps: **zero płatnych wywołań** — odczyt Supabase i jeden mail. Gdy śladu nie da
się odczytać, przebieg kończy się exit 1, a krok alertu workflowu mailuje o porażce.

Użycie:
    uv run python main_deadman.py
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from src.application.ports import RepositoryPort
from src.application.quota_monitor import QuotaMonitor
from src.application.report_delivery import DeliveryStatus
from src.config import Settings
from src.domain.liveness import FAST_LOOP_TRADING_DAY_SLOT, LivenessExpectation, overdue_jobs
from src.infrastructure.adapters.resend_notifier import NullNotifier
from src.infrastructure.logging_setup import configure_logging

logger = logging.getLogger(__name__)

SHOCK_WATCH_JOB = "Shock Watch"
# Okno odczytu `cycle_runs` dla śladu watcha: tydzień godzinowych przebiegów, więc mail
# podaje ostatni ślad zamiast „brak” nawet po kilku dniach ciszy.
WATCH_TRACE_WINDOW = timedelta(days=7)


def _render(overdue: tuple[str, ...], last_seen: dict[str, datetime | None]) -> tuple[str, str]:
    """Temat i treść maila deadmana. Po polsku."""
    subject = f"⚠️ StockAgent: brak znaku życia — {', '.join(overdue)}"
    lines = []
    for job in overdue:
        stamp = last_seen.get(job)
        lines.append(f"{job}: ostatni ślad {stamp.isoformat() if stamp else 'brak'}")
    body = "Deadman nie widzi świeżego śladu życia jobów:\n" + "\n".join(lines)
    return subject, body


def _render_database_alert(error: Exception) -> tuple[str, str]:
    """Temat i treść maila o bazie, która nie odpowiada (NIEZ-28). Po polsku; bez
    treści wyjątku, która mogłaby nieść adres projektu."""
    subject = "⚠️ StockAgent: baza Supabase nie odpowiada"
    body = (
        "Deadman nie odczytał jednego wiersza price_snapshots przez PostgREST "
        f"(tylko odczyt): {type(error).__name__}.\n"
        "Projekt Supabase na planie Free jest wstrzymywany po 7 dniach bez aktywności. "
        "Sprawdź status projektu w panelu Supabase i w razie pauzy go wznów — do tego "
        "czasu joby nie zapiszą ani nie odczytają danych."
    )
    return subject, body


def _alert_without_channel(settings: Settings, subject: str) -> int:
    """Alert bez kanału: przy włączonym mailu to awaria (exit 1, D-19), przy
    wyłączonym tylko log — właściciel świadomie nie skonfigurował kanału."""
    if settings.notifications_enabled:
        logger.error("Deadman: mail włączony, ale brak kanału — alert nie wyszedł: %s", subject)
        return 1
    logger.warning("Deadman: nie skonfigurowano kanału, alert tylko w logu — %s", subject)
    return 0


def _send_alert(settings: Settings, subject: str, body: str) -> int:
    """Jeden mail deadmana przez Resend; porażka wysyłki → exit 1 (alert workflowu).

    D-19: `NullNotifier` przy włączonym mailu (brak sekretów Resend) też daje exit 1 —
    alert, który nigdzie nie wyszedł, nie może wyglądać jak wysłany."""
    from main_agent import build_notifier

    try:
        notifier = build_notifier(settings)
        if isinstance(notifier, NullNotifier):
            return _alert_without_channel(settings, subject)
        status = notifier.send_report(subject=subject, html_body=body, plain_text=body)
    except Exception:
        logger.exception("Deadman: wysyłka alertu padła — exit 1")
        return 1
    if status is DeliveryStatus.FAILED:
        logger.error("Deadman: kanał nie przyjął alertu — exit 1: %s", subject)
        return 1
    logger.warning("Deadman: wysłano alert — %s", subject)
    return 0


def _last_watch_run(repository: RepositoryPort, now: datetime) -> datetime | None:
    """Start najnowszego przebiegu watcha z okna `WATCH_TRACE_WINDOW`; None = brak."""
    runs = repository.get_cycle_runs_since(now - WATCH_TRACE_WINDOW)
    return max((run.started_at for run in runs if run.loop == "watch"), default=None)


def main(settings: Settings | None = None, now: datetime | None = None) -> int:
    """`now` — chwila sprawdzenia (testy); None = bieżący czas UTC."""
    settings = settings or Settings.from_env()
    configure_logging("main_deadman", settings.secret_values())

    # Import lokalny — fabryki z DI Containera Fast Loopa; tylko darmowe adaptery
    # (repozytorium tutaj, notifier w `_send_alert`).
    from main_agent import build_repository, gate_flags_by_schema

    moment = now or datetime.now(UTC)
    repository = build_repository(settings)
    try:
        repository.probe_database()
    except Exception as error:
        logger.exception("Deadman: baza Supabase nie odpowiada")
        subject, body = _render_database_alert(error)
        return _send_alert(settings, subject, body)
    # D-19: oczekiwanie watcha czyta flagę po bramce schematu, jak watch, który ją
    # bramkuje; alerty jednorazowego monitora nie trafiają nigdzie.
    settings, repository = gate_flags_by_schema(
        settings, repository, QuotaMonitor(), now=moment, rebuild=build_repository
    )

    fast = LivenessExpectation(
        "Fast Loop",
        settings.liveness_fast_loop_max_gap_h,
        trading_day_slot=FAST_LOOP_TRADING_DAY_SLOT,
    )
    slow = LivenessExpectation("Slow Loop", settings.liveness_slow_loop_max_gap_h)
    probes: list[tuple[LivenessExpectation, Callable[[], datetime | None]]] = [
        (fast, repository.get_latest_snapshot_at),
        (slow, repository.get_last_scorecard_at),
    ]
    if settings.cycle_runs_enabled and settings.liveness_watch_max_gap_h > 0:
        watch = LivenessExpectation(SHOCK_WATCH_JOB, settings.liveness_watch_max_gap_h)
        probes.append((watch, lambda: _last_watch_run(repository, moment)))
    expectations = [expectation for expectation, _ in probes]
    last_seen: dict[str, datetime | None] = {}
    try:
        for expectation, read in probes:
            if expectation.max_gap_hours > 0:
                last_seen[expectation.job] = read()
    except Exception:
        logger.exception("Deadman: nie da się odczytać śladów życia — exit 1")
        return 1

    overdue = overdue_jobs(expectations, last_seen, moment)
    if not overdue:
        logger.info("Deadman: wszystkie oczekiwane joby dały znak życia")
        return 0

    subject, body = _render(overdue, last_seen)
    return _send_alert(settings, subject, body)


if __name__ == "__main__":
    sys.exit(main())
