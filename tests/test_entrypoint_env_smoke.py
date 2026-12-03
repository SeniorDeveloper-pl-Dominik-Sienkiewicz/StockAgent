"""Strażnik styku workflow ↔ entry point, wyprowadzony z samych workflowów.

Każdy krok `python main_*.py` w `.github/workflows/` dostaje własny przebieg: `Settings`
z prawdziwego `config.toml` i `env:` kroku (sekret → unikalna wartość testowa, literał
zostaje), a potem fabryki, które składa entry point — bez sieci (pytest-socket blokuje
gniazda w całym przebiegu testów). Przebieg pada, gdy:

(a) fabryka prosi `require_*` o klucz, a krok podaje atrapę `unused-in-*` albo nic (D-18),
(b) fabryka czyta sekret, którego krok nie mapuje, albo czyta w nim atrapę,
(c) krok mapuje klucz, który nie jest sekretem `Settings`, przełącznikiem środowiska,
    zmienną runtime GitHuba ani zmienną, którą czyta jego własne `run:`.

Nowy entry point bez fabryki w `ENTRYPOINT_BUILDERS` wywraca test kompletności. Ten plik
zastępuje ręczne listy sekretów i zakazanych kluczy z testów okablowania workflowów.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.config import SECRET_SETTINGS_FIELDS, TOML_HELD_SECRET_FIELDS, Settings

ROOT = Path(__file__).parent.parent
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
_ENTRYPOINT_RUN = re.compile(r"\bpython\s+(main_\w+)\.py(?:\s+([a-z][\w-]*))?")
_SECRET_EXPRESSION = re.compile(r"\$\{\{\s*secrets\.(\w+)\s*\}\}")
_EXPRESSION = re.compile(r"\$\{\{.*?\}\}")
_SHELL_VARIABLE = re.compile(r"\$\{?([A-Za-z_]\w*)")
# Atrapa, którą workflow darmowego joba podstawia za klucz płatnego dostawcy (D-18).
PLACEHOLDER_PREFIX = "unused-in-"
# Przełączniki środowiska (BEZ-08, FIN-35) — jedyne niesekretne klucze `env:` kroku.
ENVIRONMENT_SWITCHES = frozenset({"DB_WRITES_ENABLED", "PAID_CALLS_ENABLED"})
GITHUB_RUNTIME_KEYS = frozenset({"GH_TOKEN", "GH_REPO", "RUN_URL"})
# Sekrety, które w env mapuje workflow; pola trzymane w `config.toml` (D-18) do nich nie należą.
STEP_SECRET_FIELDS = SECRET_SETTINGS_FIELDS - TOML_HELD_SECRET_FIELDS


@dataclass(frozen=True)
class EntrypointStep:
    workflow: str
    job: str
    module: str
    subcommand: str | None
    run: str
    env: Mapping[str, Any]

    @property
    def label(self) -> str:
        return f"{self.workflow}:{self.job}:{self.module}"


def _workflow_env(*scopes: Mapping[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for scope in scopes:
        merged.update(dict(scope.get("env") or {}))
    return merged


def _entrypoint_steps() -> list[EntrypointStep]:
    """Każdy krok workflowu, którego `run:` woła `python main_*.py`."""
    found: list[EntrypointStep] = []
    for path in sorted(WORKFLOWS_DIR.glob("*.y*ml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job_name, job in (spec.get("jobs") or {}).items():
            for step in job.get("steps", []):
                run = str(step.get("run", ""))
                for module, subcommand in _ENTRYPOINT_RUN.findall(run):
                    found.append(
                        EntrypointStep(
                            workflow=path.name,
                            job=job_name,
                            module=module,
                            subcommand=subcommand or None,
                            run=run,
                            env=_workflow_env(spec, job, step),
                        )
                    )
    return found


# --- fabryki entry pointów: to, co składa ich `main()`, bez wywołań sieci -----------------


def _build_fast_loop(settings: Settings) -> None:
    import main_agent
    from src.application.quota_monitor import QuotaMonitor
    from src.infrastructure.adapters.in_memory_repo import InMemoryRepository

    quota_monitor = QuotaMonitor()
    main_agent.build_repository(settings)
    # Deps grafu czytają bazę przy budowie (kalibracja ruchu) — tu z repozytorium w pamięci.
    repository = InMemoryRepository()
    main_agent.build_push_channels(settings, quota_monitor=None)
    main_agent.build_use_case(settings, repository=repository, quota_monitor=quota_monitor)
    if settings.two_phase_cycle_enabled:
        main_agent.build_phase_two_feeds(settings, quota_monitor)(list(settings.symbols))
    main_agent.build_notifier(settings, quota_monitor=quota_monitor, include_push=False)
    main_agent.build_legacy_push_notifier(settings, quota_monitor=quota_monitor)
    main_agent.build_alpha_enrichment(settings, quota_monitor, repository=repository)
    main_agent.build_macro_rates_port(settings)
    main_agent.build_macro_series_port(settings)
    main_agent.build_digest_archive(settings)
    main_agent.build_heartbeat(settings, "fast")


def _build_slow_loop(settings: Settings) -> None:
    import main_agent
    import main_trainer
    from src.application.quota_monitor import QuotaMonitor
    from src.application.usage_ledger import UsageLedger
    from src.infrastructure.adapters.in_memory_repo import InMemoryRepository

    quota_monitor = QuotaMonitor()
    main_trainer.build_use_case(settings)
    # Odświeżenie fundamentów buduje klienta Alpha Vantage; bez spółek nie pyta o żadną.
    main_trainer._refresh_fundamentals_cache(
        settings.model_copy(update={"symbols": []}), InMemoryRepository(), quota_monitor
    )
    main_agent.build_market_port(settings)
    main_trainer._model_catalogs(settings)
    main_trainer._SlowLoopPaidLLM(settings, quota_monitor, UsageLedger()).port_for(
        main_trainer.RECAP_JOB
    )
    main_agent.build_notifier(settings, quota_monitor=quota_monitor)
    main_agent.build_push_channels(settings, quota_monitor=None)
    main_agent.build_heartbeat(settings, "slow")


def _build_watch(settings: Settings) -> None:
    import main_agent

    main_agent.build_repository(settings)
    if main_agent.build_push_channels(settings):
        main_agent.build_push_notifier(settings)
    main_agent.build_market_port(settings, rate_limiter=main_agent.WATCH_FINNHUB_RATE_LIMITER)
    if settings.nbp_enabled:
        main_agent.build_fx_port(settings)
    main_agent.build_heartbeat(settings, "watch")


def _build_deadman(settings: Settings) -> None:
    import main_agent

    main_agent.build_repository(settings)
    main_agent.build_notifier(settings)


def _build_bot(settings: Settings) -> None:
    import main_agent
    import main_bot

    main_bot.build_command_use_case(settings, main_agent.build_repository(settings))


def _build_scorecard(settings: Settings) -> None:
    import main_agent

    repository = main_agent.build_repository(settings)
    main_agent.public_scorecard_use_case(
        settings, repository, main_agent.build_public_scorecard_publisher(settings)
    )


ENTRYPOINT_BUILDERS: dict[str, Callable[[Settings], None]] = {
    "main_agent": _build_fast_loop,
    "main_trainer": _build_slow_loop,
    "main_watch": _build_watch,
    "main_deadman": _build_deadman,
    "main_bot": _build_bot,
    "main_scorecard": _build_scorecard,
}
# Entry point wołany przez workflow bez `Settings` → (podkomenda, dlaczego bez fabryki).
ENTRYPOINTS_WITHOUT_SETTINGS: dict[str, tuple[str, str]] = {
    "main_tools": (
        "junit-summary",
        "renderuje liczby testów z plików JUnit XML do step summary — nie składa "
        "Settings, adapterów ani nie czyta sekretów",
    ),
}


# --- wartości testowe i rejestrator odczytów ------------------------------------------


def _test_secret(name: str) -> str:
    """Unikalna wartość testowa sekretu w kształcie, jaki ma prawdziwa (URL, adres)."""
    slug = name.lower().replace("_", "-")
    if name.endswith("_URL"):
        return f"https://ci-{slug}.example.test/ci"
    if name.endswith("_EMAIL"):
        return f"ci-{slug}@example.test"
    return f"ci-{slug}"


def _step_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    secret = _SECRET_EXPRESSION.fullmatch(text.strip())
    if secret is not None:
        return _test_secret(secret.group(1))
    return _EXPRESSION.sub("", text)


@dataclass
class _Reads:
    """Pola-sekrety przeczytane przez fabryki i klucze, o które prosiły `require_*`."""

    secrets: set[str]
    required: set[str]
    refused: list[str]


@pytest.fixture
def step_environment(monkeypatch: pytest.MonkeyPatch) -> Callable[[Mapping[str, Any]], None]:
    """Środowisko procesu kroku: wyłącznie jego `env:` i prawdziwy `config.toml`."""
    monkeypatch.delenv("STOCKAGENT_DISABLE_TOML", raising=False)
    monkeypatch.delenv("STOCKAGENT_TOML_FILE", raising=False)
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)

    def apply(env: Mapping[str, Any]) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, _step_value(value))

    return apply


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Reads]:
    """Rejestruje odczyt każdego pola-sekretu `Settings` i każde wywołanie `require_*`."""
    recorded = _Reads(secrets=set(), required=set(), refused=[])
    original_getattribute = Settings.__getattribute__

    def recording_getattribute(self: Settings, name: str) -> Any:
        if name in SECRET_SETTINGS_FIELDS:
            recorded.secrets.add(name)
        return original_getattribute(self, name)

    def recording(method_name: str) -> Callable[..., Any]:
        method = getattr(Settings, method_name)
        env_name = method_name.removeprefix("require_").upper()

        def wrapper(self: Settings) -> Any:
            recorded.required.add(env_name)
            try:
                return method(self)
            except ValueError as error:
                recorded.refused.append(f"{method_name}: {error}")
                raise

        return wrapper

    for name in [name for name in dir(Settings) if name.startswith("require_")]:
        monkeypatch.setattr(Settings, name, recording(name))
    monkeypatch.setattr(Settings, "__getattribute__", recording_getattribute)
    yield recorded


# --- asercje -----------------------------------------------------------------------------


def _unexpected_env_keys(step: EntrypointStep) -> list[str]:
    allowed = {field.upper() for field in STEP_SECRET_FIELDS} | ENVIRONMENT_SWITCHES
    allowed |= GITHUB_RUNTIME_KEYS | set(_SHELL_VARIABLE.findall(step.run))
    return sorted(
        key for key in step.env if key not in allowed and not str(key).startswith("GITHUB_")
    )


def _placeholder_fields(settings: Settings, fields: set[str]) -> list[str]:
    held = {name: object.__getattribute__(settings, name) for name in fields}
    return sorted(
        name
        for name, value in held.items()
        for item in (value if isinstance(value, list) else [value])
        if str(item or "").startswith(PLACEHOLDER_PREFIX)
    )


STEPS = _entrypoint_steps()


def test_every_scheduled_entry_point_has_a_builder() -> None:
    assert STEPS, "żaden workflow nie uruchamia `python main_*.py` — strażnik bez celu"
    orphans = [
        f"{step.label} ({step.subcommand or 'bez podkomendy'})"
        for step in STEPS
        if step.module not in ENTRYPOINT_BUILDERS
        and ENTRYPOINTS_WITHOUT_SETTINGS.get(step.module, ("",))[0] != step.subcommand
    ]
    assert orphans == [], (
        f"kroki workflowów bez fabryki w ENTRYPOINT_BUILDERS: {orphans} — dopisz fabrykę "
        "albo wpis w ENTRYPOINTS_WITHOUT_SETTINGS z powodem"
    )


@pytest.mark.parametrize("step", STEPS, ids=[step.label for step in STEPS])
def test_every_workflow_step_builds_its_entry_point_without_placeholders(
    step: EntrypointStep,
    step_environment: Callable[[Mapping[str, Any]], None],
    reads: _Reads,
) -> None:
    assert _unexpected_env_keys(step) == [], (
        f"{step.label} mapuje w env klucze spoza sekretów Settings, przełączników i zmiennych "
        "własnego `run:` — config niewrażliwy należy do config.toml (DOC-30)"
    )
    builder = ENTRYPOINT_BUILDERS.get(step.module)
    if builder is None:
        return
    step_environment(step.env)
    settings = Settings(_env_file=None)
    # Walidatory `Settings` czytają pola przy konstrukcji — liczą się odczyty fabryk.
    reads.secrets.clear()

    builder(settings)

    assert reads.refused == [], f"{step.label}: fabryka dostała atrapę albo brak klucza"
    step_keys = set(step.env)
    unmapped = sorted({name.upper() for name in reads.secrets & STEP_SECRET_FIELDS} - step_keys)
    assert unmapped == [], f"{step.label}: fabryki czytają sekrety, których krok nie mapuje"
    assert sorted(reads.required - step_keys) == [], step.label
    assert _placeholder_fields(settings, reads.secrets) == [], (
        f"{step.label}: fabryka czyta atrapę `{PLACEHOLDER_PREFIX}*` — ten entry point pyta "
        "dostawcę, więc krok musi mapować prawdziwy sekret"
    )
