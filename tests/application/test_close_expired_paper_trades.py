"""WIA-49 + D-22: wygaszanie starych predykcji i zamknięcie ich pozycji papierowych.

Wygaszanie idzie w każdym Fast Loopie bez względu na ledger; pozycje wygasłych
predykcji zamykają się (za `paper_ledger_enabled`) po cenie wejścia z PnL 0 jako
`ExitReason.EXPIRED`. Błąd zamknięcia zostawia pozycję otwartą na następny przebieg.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest

from src.application.errors import ProviderUnavailable
from src.application.ports import RepositoryPort
from src.application.use_cases.close_expired_paper_trades import CloseExpiredPaperTradesUseCase
from src.domain.paper_ledger import ExitReason, PaperTradeClose, PaperTradeEntry, TradeSide

NOW = datetime(2026, 12, 3, 5, 30, tzinfo=UTC)


def _open_entry() -> PaperTradeEntry:
    return PaperTradeEntry(
        prediction_id="pred-1",
        symbol="AAPL",
        side=TradeSide.SHORT,
        entry_price=Decimal("106.0000"),
        entry_ts=datetime(2026, 11, 28, 5, 30, tzinfo=UTC),
        cost_bps=Decimal("10"),
    )


def _repository() -> Mock:
    repository = Mock(spec=RepositoryPort)
    repository.expire_unverified_predictions.return_value = 0
    repository.get_open_expired_paper_trades.return_value = []
    return repository


def test_a_failed_close_is_retried_next_run(caplog: pytest.LogCaptureFixture) -> None:
    repository = _repository()
    repository.get_open_expired_paper_trades.return_value = [_open_entry()]
    repository.close_paper_trade.side_effect = [ProviderUnavailable("23514 check"), None]
    use_case = CloseExpiredPaperTradesUseCase(repository, max_age_hours=96, close_positions=True)

    with caplog.at_level(logging.WARNING):
        use_case.run(["AAPL"], now=NOW)
    use_case.run(["AAPL"], now=NOW)

    expired_close = PaperTradeClose(
        exit_price=Decimal("106.0000"), exit_ts=NOW, pnl=Decimal(0), exit_reason=ExitReason.EXPIRED
    )
    assert [c.args for c in repository.close_paper_trade.call_args_list] == [
        ("pred-1", expired_close),
        ("pred-1", expired_close),
    ]
    assert "pred-1" in caplog.text


def test_a_failed_expiry_of_stale_predictions_is_logged_not_raised(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repository = _repository()
    repository.expire_unverified_predictions.side_effect = [ProviderUnavailable("down"), 4]
    use_case = CloseExpiredPaperTradesUseCase(repository, max_age_hours=96, close_positions=True)

    with caplog.at_level(logging.WARNING):
        expired = use_case.run(["AAPL", "VOO"], now=NOW)

    assert expired == 4
    assert "AAPL" in caplog.text


def test_stale_predictions_expire_with_the_ledger_off() -> None:
    repository = _repository()
    repository.expire_unverified_predictions.side_effect = [2, 0, 1]
    use_case = CloseExpiredPaperTradesUseCase(repository, max_age_hours=96, close_positions=False)

    expired = use_case.run(["AAPL", "VOO", "BTC"], now=NOW)

    assert expired == 3
    assert [c.args for c in repository.expire_unverified_predictions.call_args_list] == [
        ("AAPL", 96),
        ("VOO", 96),
        ("BTC", 96),
    ]
    repository.get_open_expired_paper_trades.assert_not_called()
    repository.close_paper_trade.assert_not_called()
