"""Push-then-stamp Shock Watcha i jego ślad życia (ALR-14, NIEZ-29, D-19).

Kontrakt dostarczenia watcha to at-least-once: push idzie PIERWSZY, stempel w bazie
(`shock_alerts`, `price_level_alerts`, `prediction_logs.invalidation_alerted_at`)
powstaje dopiero wtedy, gdy kanał zwrócił `SENT` — przy kilku kanałach push
(`MultiChannelNotifierPort`) wystarczy jeden, który doręczył. Push, który nie wyszedł, rzuca
`PushNotDelivered` (klasa taksonomii portów): pętla watcha liczy go jak błąd elementu,
stempla nie ma, więc kolejny godzinny przebieg ponawia alert.

Wiersz `cycle_runs` z `loop='watch'` to ślad życia watcha, który czyta deadman
i strona statusu — same liczby przebiegu, bez płatnych wywołań i bez raportu.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal

from src.application.errors import ProviderUnavailable
from src.application.ports import (
    CycleRun,
    MultiChannelNotifierPort,
    ReportNotifierPort,
    RepositoryPort,
)
from src.application.report_delivery import DeliveryStatus
from src.domain.shock import ShockAlert

logger = logging.getLogger(__name__)

WATCH_LOOP = "watch"


class PushNotDelivered(ProviderUnavailable):
    """Kanał push nie przyjął alertu watcha (`FAILED` albo `SKIPPED`)."""


def push_alert(push: ReportNotifierPort, subject: str, body: str, *, silent: bool) -> None:
    """Push alertu watcha; wszystko poza `SENT` rzuca `PushNotDelivered`. Kilka kanałów
    liczy się jako dostarczenie, gdy doręczył którykolwiek (`send_any`)."""
    send = push.send_any if isinstance(push, MultiChannelNotifierPort) else push.send_report
    status = send(subject=subject, html_body=body, plain_text=body, silent=silent)
    if status is not DeliveryStatus.SENT:
        raise PushNotDelivered(f"push {subject!r} not delivered ({status})")


def push_shock_alert(
    push: ReportNotifierPort,
    repository: RepositoryPort,
    message: tuple[str, str],
    silent: bool,
    today: date,
    alert: ShockAlert,
    level: int = 1,
) -> None:
    """Push szoku i dopiero po nim wiersz `shock_alerts`. UNIQUE(symbol, alert_date)
    blokuje duplikat WIERSZA, nie drugiego pusha: kolizja albo błąd zapisu kończą się
    logiem. Szczebel 1 idzie bez `level` (DEFAULT 081), więc zapis bez drabiny jest jak
    dotąd."""
    subject, body = message
    push_alert(push, subject, body, silent=silent)
    delta, direction = float(alert.delta.fraction), alert.direction.value
    try:
        if level == 1:
            repository.save_shock_alert(alert.symbol, today, delta, direction)
        else:
            repository.save_shock_alert(alert.symbol, today, delta, direction, level=level)
    except Exception:
        logger.exception("Failed to persist shock alert for %s", alert.symbol)


def push_price_level_alert(
    push: ReportNotifierPort,
    repository: RepositoryPort,
    message: tuple[str, str],
    silent: bool,
    alert_id: str,
    price: Decimal,
    moment: datetime,
) -> None:
    """ALR-11: push trafienia poziomu, potem wyłączenie alertu w bazie."""
    subject, body = message
    push_alert(push, subject, body, silent=silent)
    repository.mark_price_level_triggered(alert_id, price, moment)


def push_invalidation_alert(
    push: ReportNotifierPort,
    repository: RepositoryPort,
    message: tuple[str, str],
    silent: bool,
    prediction_id: str,
    moment: datetime,
) -> None:
    """ML-27: push unieważnionej tezy, potem stempel `invalidation_alerted_at`."""
    subject, body = message
    push_alert(push, subject, body, silent=silent)
    repository.mark_invalidation_alerted(prediction_id, moment)


def watch_cycle_run(
    *,
    run_id: str,
    run_attempt: int | None,
    started_at: datetime,
    duration_s: float,
    total: int,
    sent: int,
    failures: int,
) -> CycleRun:
    """Wiersz `cycle_runs` przebiegu watcha: `eligible` — sprawdzane elementy, `saved` —
    wysłane alerty. Zero płatnych wywołań i brak kanału e-mail (`report_delivered` None)."""
    return CycleRun(
        loop=WATCH_LOOP,
        run_id=run_id,
        run_attempt=run_attempt,
        started_at=started_at,
        duration_s=duration_s,
        eligible=total,
        saved=sent,
        failures=failures,
        paid_calls={},
        report_delivered=None,
    )
