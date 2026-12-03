"""CompositeNotifier — fan-out `send_report` do wielu kanałów.

Pozwala wstrzyknąć JEDEN `ReportNotifierPort` do orkiestratora, a pod spodem
rozesłać raport do N kanałów (Resend + Telegram + Slack). Mirror wzorca
`RoutingMarketDataPort`: warstwa application nie wie o podziale na kanały.

Izolacja per-kanał: wyjątek jednego dziecka jest logowany i połknięty, więc
nie blokuje pozostałych ani nie propaguje do cyklu. Wynik (D-19): `FAILED`, gdy
padło którekolwiek dziecko; `SENT`, gdy któreś wysłało; `SKIPPED`, gdy żadne.
"""

from __future__ import annotations

import logging

from src.application.ports import ReportNotifierPort
from src.application.report_delivery import DeliveryStatus

logger = logging.getLogger(__name__)


class CompositeNotifier(ReportNotifierPort):
    def __init__(self, notifiers: list[ReportNotifierPort]) -> None:
        self._notifiers = notifiers

    def send_report(
        self, subject: str, html_body: str, plain_text: str, *, silent: bool = False
    ) -> DeliveryStatus:
        # ALR-09: zwykła wysyłka idzie do kanałów z dokładnie tymi argumentami co
        # przed `silent`; flagę dokładamy tylko, gdy push ma być cichy.
        options = {"silent": True} if silent else {}
        statuses: list[DeliveryStatus] = []
        for notifier in self._notifiers:
            try:
                statuses.append(notifier.send_report(subject, html_body, plain_text, **options))
            except Exception:
                # Jeden zepsuty kanał nie może zatrzymać pozostałych.
                logger.exception(
                    "CompositeNotifier: child %s raised on send_report",
                    type(notifier).__name__,
                )
                statuses.append(DeliveryStatus.FAILED)
        if DeliveryStatus.FAILED in statuses:
            return DeliveryStatus.FAILED
        return DeliveryStatus.SENT if DeliveryStatus.SENT in statuses else DeliveryStatus.SKIPPED
