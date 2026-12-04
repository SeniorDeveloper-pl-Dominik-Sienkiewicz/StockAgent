"""WIA-49 + D-22: wygaszanie nierozliczonych predykcji i zamknięcie ich pozycji.

`reflect_node` nie oceni już predykcji starszej niż `reflection_max_age_hours`
(WIA-04), więc bez jawnego wygaszenia zostałaby po cichu bez oceny — w mailu
wyglądałoby to jak brak predykcji. Wygaszanie idzie w każdym Fast Loopie, bez
względu na paper ledger; 0 wyłącza granicę wieku, więc nic nie wygasa.

Pozycja papierowa wygasłej predykcji (WIA-59) nie zostanie już rozliczona, więc
z ledgerem zamyka się po cenie wejścia z PnL 0 jako `ExitReason.EXPIRED` — poza
krzywą kapitału. Przed migracją 086 zamknięcie odbija się od CHECK: błąd portu
tylko loguje, a pozycja czeka otwarta na kolejny przebieg (bez nowej flagi).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime

from src.application.errors import PortError
from src.application.ports import RepositoryPort
from src.domain.paper_ledger import ExitReason, close_trade

logger = logging.getLogger(__name__)


class CloseExpiredPaperTradesUseCase:
    """Wygasza stare predykcje symboli i (za `close_positions`) zamyka ich pozycje."""

    def __init__(
        self, repository: RepositoryPort, *, max_age_hours: int, close_positions: bool
    ) -> None:
        self._repository = repository
        self._max_age_hours = max_age_hours
        self._close_positions = close_positions

    def run(self, symbols: Sequence[str], *, now: datetime) -> int:
        """Liczba predykcji wygaszonych w tym przebiegu (do sekcji Track Record maila)."""
        expired = self._expire(symbols)
        if self._close_positions:
            self._close_expired_positions(now)
        return expired

    def _expire(self, symbols: Sequence[str]) -> int:
        if self._max_age_hours <= 0:
            return 0
        expired = 0
        for symbol in symbols:
            try:
                expired += self._repository.expire_unverified_predictions(
                    symbol, self._max_age_hours
                )
            except PortError:
                logger.warning("Failed to expire stale predictions of %s", symbol, exc_info=True)
        if expired:
            logger.info(
                "Expired %d unverified prediction(s) older than %dh",
                expired,
                self._max_age_hours,
            )
        return expired

    def _close_expired_positions(self, now: datetime) -> None:
        try:
            entries = self._repository.get_open_expired_paper_trades()
        except PortError:
            logger.warning(
                "Open expired paper trades unavailable — retried next run", exc_info=True
            )
            return
        for entry in entries:
            close = close_trade(
                entry.side, entry.entry_price, entry.entry_price, now, ExitReason.EXPIRED
            )
            try:
                self._repository.close_paper_trade(entry.prediction_id, close)
            except PortError:
                logger.warning(
                    "Expired paper trade %s of %s stays open — retried next run",
                    entry.prediction_id,
                    entry.symbol,
                    exc_info=True,
                )
