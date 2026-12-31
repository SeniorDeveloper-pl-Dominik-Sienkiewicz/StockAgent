"""Deadman (NIEZ-11): raz dziennie sprawdza ślady życia jobów w bazie i mailuje,
gdy job, który powinien chodzić, zamilkł. Brak maila nie może wyglądać jak spokojny tydzień."""

from __future__ import annotations

import logging
import tomllib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

import main_deadman
from src.application.errors import NotFound
from src.application.ports import CycleRun, RepositoryPort
from src.config import Settings
from src.infrastructure.adapters.resend_notifier import NullNotifier
from tests.settings_kwargs import NO_ENV_FILE

CONFIG_TOML = Path(__file__).parent.parent / "config.toml"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        **NO_ENV_FILE,
        openai_api_key="sk-test",
        finnhub_api_key="fh",
        alpha_vantage_api_keys=["av1"],
        supabase_url="https://test.supabase.co",
        supabase_key="anon",
        symbols=["AAPL"],
        crypto_symbols=[],
        volatility_threshold=Decimal("0.02"),
        liveness_fast_loop_max_gap_h=0,
        liveness_slow_loop_max_gap_h=192,
    )


def _wire(mocker: Any, repository: MagicMock) -> MagicMock:
    mocker.patch("main_agent.build_repository", return_value=repository)
    notifier = MagicMock()
    mocker.patch("main_agent.build_notifier", return_value=notifier)
    return notifier


def _repo(slow_loop_last_seen: datetime | None) -> MagicMock:
    repository = MagicMock(spec=RepositoryPort)
    repository.get_last_scorecard_at.return_value = slow_loop_last_seen
    return repository


def test_silent_slow_loop_sends_one_mail(settings: Settings, mocker: Any) -> None:
    notifier = _wire(mocker, _repo(datetime.now(UTC) - timedelta(days=9)))

    assert main_deadman.main(settings) == 0

    notifier.send_report.assert_called_once()
    assert "Slow Loop" in notifier.send_report.call_args.kwargs["subject"]


def test_recent_heartbeat_sends_nothing(settings: Settings, mocker: Any) -> None:
    notifier = _wire(mocker, _repo(datetime.now(UTC) - timedelta(days=2)))

    assert main_deadman.main(settings) == 0

    notifier.send_report.assert_not_called()


def test_paused_fast_loop_is_not_checked(settings: Settings, mocker: Any) -> None:
    repository = _repo(datetime.now(UTC) - timedelta(days=2))
    _wire(mocker, repository)

    main_deadman.main(settings)

    repository.get_latest_snapshot_at.assert_not_called()


def test_unreadable_heartbeat_exits_1_so_the_workflow_alert_fires(
    settings: Settings, mocker: Any
) -> None:
    repository = _repo(None)
    repository.get_last_scorecard_at.side_effect = RuntimeError("Supabase 503")
    notifier = _wire(mocker, repository)

    assert main_deadman.main(settings) == 1

    notifier.send_report.assert_not_called()


def test_deadman_builds_no_paid_adapter(settings: Settings, mocker: Any) -> None:
    _wire(mocker, _repo(datetime.now(UTC)))
    paid_builders = [
        mocker.patch(f"main_agent.{name}")
        for name in (
            "build_llm_adapter",
            "build_council_adapter",
            "build_embedding_adapter",
            "build_use_case",
        )
    ]

    main_deadman.main(settings)

    for builder in paid_builders:
        builder.assert_not_called()


# NIEZ-11 (dni handlowe): po wznowieniu Fast Loopa (`liveness_fast_loop_max_gap_h` > 0)
# jego oczekiwanie liczy się w dniach handlowych NYSE — weekend i święto nie alarmują.
FRIDAY_CYCLE = datetime(2026, 10, 16, 5, 35, tzinfo=UTC)
MONDAY_DEADMAN = datetime(2026, 10, 19, 9, 17, tzinfo=UTC)


@pytest.fixture
def resumed_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"liveness_fast_loop_max_gap_h": 26})


def _resumed_repo(fast_loop_last_seen: datetime, now: datetime) -> MagicMock:
    repository = _repo(now - timedelta(days=1))
    repository.get_latest_snapshot_at.return_value = fast_loop_last_seen
    return repository


def test_resumed_fast_loop_after_a_weekend_sends_nothing(
    resumed_settings: Settings, mocker: Any
) -> None:
    notifier = _wire(mocker, _resumed_repo(FRIDAY_CYCLE, MONDAY_DEADMAN))

    assert main_deadman.main(resumed_settings, now=MONDAY_DEADMAN) == 0

    notifier.send_report.assert_not_called()


def test_resumed_fast_loop_silent_for_two_trading_days_sends_one_mail(
    resumed_settings: Settings, mocker: Any
) -> None:
    tuesday_cycle = datetime(2026, 10, 13, 5, 35, tzinfo=UTC)
    thursday_deadman = datetime(2026, 10, 15, 9, 17, tzinfo=UTC)
    notifier = _wire(mocker, _resumed_repo(tuesday_cycle, thursday_deadman))

    assert main_deadman.main(resumed_settings, now=thursday_deadman) == 0

    notifier.send_report.assert_called_once()
    assert "Fast Loop" in notifier.send_report.call_args.kwargs["subject"]


# NIEZ-28: projekt Supabase jest na planie Free, który wstrzymuje projekt po 7 dniach
# bez aktywności. Deadman raz dziennie czyta jeden wiersz (tylko odczyt) i mailuje,
# gdy baza nie odpowiada — także wtedy, gdy wszystkie joby są wstrzymane.


def test_unreachable_database_sends_the_database_alert(settings: Settings, mocker: Any) -> None:
    repository = _repo(datetime.now(UTC))
    repository.probe_database.side_effect = RuntimeError("Supabase 540: project paused")
    notifier = _wire(mocker, repository)

    assert main_deadman.main(settings) == 0

    notifier.send_report.assert_called_once()
    kwargs = notifier.send_report.call_args.kwargs
    assert "Supabase" in kwargs["subject"]
    assert "7 dniach" in kwargs["plain_text"]
    repository.get_last_scorecard_at.assert_not_called()


def test_database_is_probed_even_when_every_job_is_paused(settings: Settings, mocker: Any) -> None:
    repository = _repo(None)
    notifier = _wire(mocker, repository)
    paused = settings.model_copy(update={"liveness_slow_loop_max_gap_h": 0})

    assert main_deadman.main(paused) == 0

    repository.probe_database.assert_called_once_with()
    notifier.send_report.assert_not_called()


def test_failed_database_alert_exits_1_so_the_workflow_alert_fires(
    settings: Settings, mocker: Any
) -> None:
    repository = _repo(datetime.now(UTC))
    repository.probe_database.side_effect = RuntimeError("timeout")
    notifier = _wire(mocker, repository)
    notifier.send_report.side_effect = RuntimeError("Resend 500")

    assert main_deadman.main(settings) == 1


def test_main_builds_settings_via_from_env(settings: Settings, mocker: Any) -> None:
    # ARCH-41: ten sam punkt wejścia konfiguracji co pozostałe entry-pointy
    # (`Settings.from_env`), bez gołego `Settings()` z ignorem mypy.
    settings_cls = mocker.patch("main_deadman.Settings")
    settings_cls.from_env.return_value = settings
    mocker.patch("main_deadman.configure_logging")
    _wire(mocker, _repo(datetime.now(UTC) - timedelta(days=2)))

    main_deadman.main(now=datetime.now(UTC))

    settings_cls.from_env.assert_called_once_with()


# D-19: `NullNotifier` przy `notifications_enabled=true` (brak sekretów Resend) nie może
# udawać wysłanego alertu — exit 1 włącza alert porażki workflowu.


def test_overdue_job_with_notifications_on_and_no_channel_exits_one(
    settings: Settings, mocker: Any, caplog: pytest.LogCaptureFixture
) -> None:
    mocker.patch("main_agent.build_repository", return_value=_repo(None))
    mocker.patch("main_agent.build_notifier", return_value=NullNotifier())
    settings.notifications_enabled = True

    with caplog.at_level(logging.WARNING, logger="main_deadman"):
        assert main_deadman.main(settings, now=datetime.now(UTC)) == 1

    assert any(r.levelno == logging.ERROR for r in caplog.records)
    assert "wysłano alert" not in caplog.text


def test_overdue_job_with_notifications_off_and_no_channel_exits_zero(
    settings: Settings, mocker: Any, caplog: pytest.LogCaptureFixture
) -> None:
    mocker.patch("main_agent.build_repository", return_value=_repo(None))
    mocker.patch("main_agent.build_notifier", return_value=NullNotifier())
    settings.notifications_enabled = False

    with caplog.at_level(logging.INFO, logger="main_deadman"):
        assert main_deadman.main(settings, now=datetime.now(UTC)) == 0

    assert "wysłano alert" not in caplog.text


# NIEZ-11 (D-19): Shock Watch zostawia wiersz `cycle_runs` z `loop='watch'` co godzinę; deadman
# oczekuje go tylko, gdy watch ten wiersz pisze (`cycle_runs_enabled` po bramce schematu)
# i przerwa `liveness_watch_max_gap_h` jest dodatnia.
WATCH_DEADMAN = datetime(2026, 10, 22, 9, 17, tzinfo=UTC)


def _watch_run(started_at: datetime) -> CycleRun:
    return CycleRun(
        loop="watch",
        run_id="run-1",
        run_attempt=None,
        started_at=started_at,
        duration_s=3.0,
        eligible=4,
        saved=0,
        failures=0,
        paid_calls={},
        report_delivered=None,
    )


def _watch_repo(*runs: CycleRun, slow_loop_age: timedelta = timedelta(days=2)) -> MagicMock:
    repository = _repo(WATCH_DEADMAN - slow_loop_age)
    repository.schema_version.return_value = 999
    repository.get_cycle_runs_since.return_value = list(runs)
    return repository


def _watch_settings(settings: Settings, *, cycle_runs: bool, gap: float) -> Settings:
    return settings.model_copy(
        update={"cycle_runs_enabled": cycle_runs, "liveness_watch_max_gap_h": gap}
    )


def test_watch_silent_past_its_gap_raises_a_shock_watch_alert(
    settings: Settings, mocker: Any
) -> None:
    repository = _watch_repo(_watch_run(WATCH_DEADMAN - timedelta(hours=4)))
    notifier = _wire(mocker, repository)

    exit_code = main_deadman.main(
        _watch_settings(settings, cycle_runs=True, gap=3), now=WATCH_DEADMAN
    )

    assert exit_code == 0
    notifier.send_report.assert_called_once()
    assert "Shock Watch" in notifier.send_report.call_args.kwargs["subject"]
    assert "Slow Loop" not in notifier.send_report.call_args.kwargs["subject"]


@pytest.mark.parametrize(("cycle_runs", "gap"), [(False, 3), (True, 0)])
def test_no_shock_watch_expectation_without_cycle_runs(
    settings: Settings, mocker: Any, cycle_runs: bool, gap: float
) -> None:
    repository = _watch_repo()
    notifier = _wire(mocker, repository)

    exit_code = main_deadman.main(
        _watch_settings(settings, cycle_runs=cycle_runs, gap=gap), now=WATCH_DEADMAN
    )

    assert exit_code == 0
    notifier.send_report.assert_not_called()
    repository.get_cycle_runs_since.assert_not_called()


def test_missing_schema_version_gives_no_shock_watch_alarm(settings: Settings, mocker: Any) -> None:
    # D-21: baza bez `schema_version()` stoi przed 071, więc i przed 041 — watch nie
    # pisze wtedy `cycle_runs`, a deadman go nie oczekuje. Slow Loop dalej alarmuje.
    repository = _watch_repo(slow_loop_age=timedelta(days=9))
    repository.schema_version.side_effect = NotFound("schema_version() missing")
    notifier = _wire(mocker, repository)

    exit_code = main_deadman.main(
        _watch_settings(settings, cycle_runs=True, gap=3), now=WATCH_DEADMAN
    )

    assert exit_code == 0
    notifier.send_report.assert_called_once()
    subject = notifier.send_report.call_args.kwargs["subject"]
    assert "Slow Loop" in subject
    assert "Shock Watch" not in subject


# GitHub uruchamia godzinny cron watcha co kilka godzin (mediana 6,3 h, październik–grudzień
# 2026), więc próg z config.toml musi przepuścić zwykłe opóźnienie i dalej łapać dobę ciszy.
@pytest.mark.parametrize(("silence_h", "alerts"), [(5.3, 0), (18.4, 0), (24, 0), (24.1, 1)])
def test_committed_watch_gap_tolerates_github_cron_delays(
    settings: Settings, mocker: Any, silence_h: float, alerts: int
) -> None:
    committed = tomllib.loads(CONFIG_TOML.read_text(encoding="utf-8"))
    repository = _watch_repo(_watch_run(WATCH_DEADMAN - timedelta(hours=silence_h)))
    notifier = _wire(mocker, repository)

    exit_code = main_deadman.main(
        _watch_settings(settings, cycle_runs=True, gap=committed["liveness_watch_max_gap_h"]),
        now=WATCH_DEADMAN,
    )

    assert exit_code == 0
    assert notifier.send_report.call_count == alerts
