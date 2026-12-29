"""NIEZ-13: Fast Loop i Slow Loop pingują zewnętrzny heartbeat na końcu przebiegu.

`ok` = przebieg zakończony kodem 0. Wyjątek przebiegu pinguje porażkę i leci
dalej (job w Actions i tak pada), a błąd samego pingu tylko loguje. Brak
`HEARTBEAT_URL_<LOOP>` danej pętli = `NullHeartbeat`, czyli zero requestów (D-19).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest

import main_agent
import main_trainer
from src.application.ports import HeartbeatPort
from src.application.report_delivery import DeliveryOutcome, LoopOutcome
from src.config import Settings
from src.infrastructure.adapters.http_heartbeat import HttpHeartbeat, NullHeartbeat
from tests.settings_kwargs import NO_ENV_FILE

ASSEMBLY = "src.application.use_cases.assemble_report"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        **NO_ENV_FILE,
        openai_api_key="sk-test",
        finnhub_api_key="fh",
        alpha_vantage_api_keys=["av1", "av2"],
        supabase_url="https://test.supabase.co",
        supabase_key="anon",
        symbols=["AAPL", "VOO"],
        volatility_threshold=Decimal("0.02"),
        ml_model_path="data/models/missing.ubj",
        db_writes_enabled=True,
        paid_calls_enabled=True,
    )


@pytest.fixture
def mock_external_clients(mocker: Any) -> None:
    mocker.patch("src.infrastructure.adapters.supabase_repo.build_supabase_client")
    mocker.patch("src.infrastructure.llm.openai_client.OpenAI")


@pytest.fixture
def heartbeat(mocker: Any) -> MagicMock:
    port = MagicMock(spec=HeartbeatPort)
    mocker.patch("main_agent.build_heartbeat", return_value=port)
    return port


class TestBuildHeartbeat:
    def test_without_a_url_the_heartbeat_is_null(self, settings: Settings) -> None:
        assert isinstance(main_agent.build_heartbeat(settings, "fast"), NullHeartbeat)

    def test_blank_url_is_treated_as_missing(self, settings: Settings) -> None:
        settings.heartbeat_url_slow = "  "

        assert isinstance(main_agent.build_heartbeat(settings, "slow"), NullHeartbeat)

    def test_url_builds_the_http_heartbeat(self, settings: Settings) -> None:
        settings.heartbeat_url_watch = "https://hc-ping.com/5f3c0b9e-7a1d-4c2e-9b8f-0d6a2e4c1b7f"

        assert isinstance(main_agent.build_heartbeat(settings, "watch"), HttpHeartbeat)


class TestFastLoopHeartbeat:
    def test_successful_cycle_pings_ok(
        self, settings: Settings, mock_external_clients: None, mocker: Any, heartbeat: MagicMock
    ) -> None:
        fake_uc = MagicMock()
        fake_uc.run.return_value = {"status": "ignored", "delta": Decimal("0")}
        mocker.patch("main_agent.build_use_case", return_value=fake_uc)
        mocker.patch("main_agent._dispatch_reports", return_value=DeliveryOutcome(True))

        assert main_agent.main(settings) == 0

        heartbeat.ping.assert_called_once_with(ok=True)

    def test_cycle_where_every_symbol_failed_pings_a_failure(
        self, settings: Settings, mock_external_clients: None, mocker: Any, heartbeat: MagicMock
    ) -> None:
        fake_uc = MagicMock()
        fake_uc.run.side_effect = RuntimeError("API down")
        mocker.patch("main_agent.build_use_case", return_value=fake_uc)
        mocker.patch("main_agent._dispatch_reports", return_value=DeliveryOutcome(True))

        assert main_agent.main(settings) == 1

        heartbeat.ping.assert_called_once_with(ok=False)

    def test_refused_start_pings_a_failure(self, settings: Settings, heartbeat: MagicMock) -> None:
        # FIN-35: zapis z atrapami = odmowa startu (exit 2) — to nie jest zdrowy przebieg.
        settings.paid_calls_enabled = False

        assert main_agent.main(settings) == main_agent.STUB_WRITES_REFUSED_EXIT_CODE

        heartbeat.ping.assert_called_once_with(ok=False)

    def test_crashed_cycle_pings_a_failure_and_reraises(
        self, settings: Settings, mock_external_clients: None, mocker: Any, heartbeat: MagicMock
    ) -> None:
        mocker.patch("main_agent.build_use_case", side_effect=RuntimeError("DI broke"))

        with pytest.raises(RuntimeError, match="DI broke"):
            main_agent.main(settings)

        heartbeat.ping.assert_called_once_with(ok=False)

    def test_failed_ping_is_only_logged(
        self,
        settings: Settings,
        mock_external_clients: None,
        mocker: Any,
        heartbeat: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        heartbeat.ping.side_effect = RuntimeError("heartbeat ping failed (ConnectTimeout)")
        fake_uc = MagicMock()
        fake_uc.run.return_value = {"status": "ignored", "delta": Decimal("0")}
        mocker.patch("main_agent.build_use_case", return_value=fake_uc)
        mocker.patch("main_agent._dispatch_reports", return_value=DeliveryOutcome(True))

        with caplog.at_level(logging.WARNING, logger="main_agent"):
            assert main_agent.main(settings) == 0

        assert "heartbeat" in caplog.text.lower()


class TestDeliveryAwareHeartbeat:
    """D-19: heartbeat mówi, czy właściciel dostał raport — niedostarczony raport
    pinguje porażkę, a exit code zostaje 0 (NIEZ-12, NIEZ-38)."""

    def test_an_undelivered_report_pings_failure_while_exit_stays_zero(
        self, settings: Settings, mock_external_clients: None, mocker: Any, heartbeat: MagicMock
    ) -> None:
        settings.messenger_digest_enabled = False
        settings.attestation_enabled = False
        settings.cycle_diff_enabled = False
        fake_uc = MagicMock()
        fake_uc.run.return_value = {"status": "ignored", "delta": Decimal("0")}
        mocker.patch("main_agent.build_use_case", return_value=fake_uc)
        notifier = MagicMock()
        notifier.send_report.side_effect = RuntimeError("Resend 503")
        mocker.patch("main_agent.build_notifier", return_value=notifier)
        mocker.patch(f"{ASSEMBLY}.fetch_report_context", return_value=(None, [], [], [], []))
        mocker.patch(f"{ASSEMBLY}.build_track_record", return_value=(None, None, None))
        mocker.patch(f"{ASSEMBLY}.build_signal_calibration", return_value=None)
        mocker.patch(f"{ASSEMBLY}.build_model_scorecard", return_value=None)
        mocker.patch("main_agent._build_user_portfolio", return_value=None)
        mocker.patch(
            "src.application.report_builder.build_html_report", return_value=("<html>", "text")
        )
        mocker.patch("main_agent._publish_public_scorecard")

        assert main_agent.main(settings) == 0

        notifier.send_report.assert_called_once()
        heartbeat.ping.assert_called_once_with(ok=False)

    def test_a_run_ending_before_delivery_pings_success(
        self, settings: Settings, heartbeat: MagicMock
    ) -> None:
        # FIN-34: sobota bez krypto — przebieg kończy się przed fazą wysyłki.
        settings.nyse_closure_skip_enabled = True
        settings.crypto_symbols = []
        saturday = datetime(2026, 10, 17, 9, 0, tzinfo=UTC)

        assert main_agent.main(settings, clock=lambda: saturday) == 0

        heartbeat.ping.assert_called_once_with(ok=True)


class TestSlowLoopHeartbeat:
    def test_successful_training_pings_ok(
        self, settings: Settings, mock_external_clients: None, mocker: Any, heartbeat: MagicMock
    ) -> None:
        fake_uc = MagicMock()
        fake_uc.run.return_value = {"status": "skipped", "n_samples": 3}
        fake_uc.run_pooled.return_value = {"status": "skipped", "n_samples": 6}
        mocker.patch("main_trainer.build_use_case", return_value=fake_uc)

        assert main_trainer.main(settings) == 0

        heartbeat.ping.assert_called_once_with(ok=True)

    def test_failed_feature_store_refresh_pings_a_failure(
        self, settings: Settings, mock_external_clients: None, mocker: Any, heartbeat: MagicMock
    ) -> None:
        fake_uc = MagicMock()
        fake_uc.refresh_feature_store.side_effect = RuntimeError("DB down")
        mocker.patch("main_trainer.build_use_case", return_value=fake_uc)

        assert main_trainer.main(settings) == 1

        heartbeat.ping.assert_called_once_with(ok=False)


def test_each_loop_pings_its_own_url(settings: Settings, mocker: Any) -> None:
    # NIEZ-13 (D-19): Fast Loop, Slow Loop i watch pingują każdy swój check — godzinowy watch nie
    # chowa się już za tygodniowym okresem wspólnego URL-a.
    import main_watch

    urls = {
        "heartbeat_url_fast": "https://hc-ping.com/fast-0000-check",
        "heartbeat_url_slow": "https://hc-ping.com/slow-0000-check",
        "heartbeat_url_watch": "https://hc-ping.com/watch-000-check",
    }
    configured = settings.model_copy(update=urls)
    get = mocker.patch("requests.Session.get", return_value=MagicMock(status_code=200))
    mocker.patch("main_agent._run_fast_loop_metered", return_value=LoopOutcome(0))
    mocker.patch("main_trainer._run_with_summary", return_value=LoopOutcome(0))
    mocker.patch("main_watch._run_watch", return_value=0)

    main_agent.main(configured)
    main_trainer.main(configured)
    main_watch.main(configured)

    assert [call.args[0] for call in get.call_args_list] == [
        urls["heartbeat_url_fast"],
        urls["heartbeat_url_slow"],
        urls["heartbeat_url_watch"],
    ]
