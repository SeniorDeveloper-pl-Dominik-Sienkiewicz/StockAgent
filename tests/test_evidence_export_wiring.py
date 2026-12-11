"""NIEZ-32: krok kopii tabel dowodowych w Slow Loopie i jego workflow.

Kopia jest szyfrowana `age` kluczem odbiorcy z sekretu `BACKUP_AGE_RECIPIENT`
PRZED zapisem; bez sekretu krok jest pomijany z WARNING-iem — nieszyfrowany
upload nie powstaje nigdy. Workflow uploaduje wyłącznie `*.age` (retencja 90 dni).
"""

from __future__ import annotations

import copy
import re
import shutil
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

import main_trainer
from src.application.ports import ArchiveReceipt, EvidenceSourcePort
from src.config import SECRET_SETTINGS_FIELDS, Settings
from src.infrastructure.adapters.age_archive import is_age_recipient
from tests.settings_kwargs import NO_ENV_FILE

ROOT = Path(__file__).parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "slow_loop_weekly.yml"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
# Prawdziwy klucz publiczny ML-KEM-768 + X25519 z `age-keygen` 1.4 (tożsamość wyrzucona).
RECIPIENT = (ROOT / "tests" / "fixtures" / "age" / "pq-recipient.txt").read_text().strip()
NOW = datetime(2026, 10, 25, 3, 0, tzinfo=UTC)
SECRET_REF = "${{ secrets.BACKUP_AGE_RECIPIENT }}"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        **NO_ENV_FILE,
        openai_api_key="sk-test",
        finnhub_api_key="fh",
        alpha_vantage_api_keys=["av1"],
        supabase_url="https://test.supabase.co",
        supabase_key="sb_secret_test",
    )


class _Source(EvidenceSourcePort):
    def read_rows(self, table: str, columns: Sequence[str]) -> list[dict[str, Any]]:
        return [{"id": 1, "commitment_salt": "salt"}]


def test_without_recipient_the_step_is_skipped_with_a_warning(
    settings: Settings, mocker: Any, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    repository = mocker.patch("main_trainer.SupabaseRepository")

    main_trainer._run_evidence_export(settings, now=NOW, out_dir=tmp_path)

    repository.assert_not_called()
    assert list(tmp_path.iterdir()) == []
    assert any(
        r.levelname == "WARNING" and "BACKUP_AGE_RECIPIENT" in r.getMessage()
        for r in caplog.records
    )


def test_placeholder_recipient_is_skipped_too(
    settings: Settings, mocker: Any, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    settings.backup_age_recipient = "age1replace-with-your-age-public-key"
    repository = mocker.patch("main_trainer.SupabaseRepository")

    main_trainer._run_evidence_export(settings, now=NOW, out_dir=tmp_path)

    repository.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_export_is_encrypted_and_its_sha256_logged(
    settings: Settings, mocker: Any, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    import logging

    settings.backup_age_recipient = RECIPIENT
    mocker.patch("main_trainer.SupabaseRepository", return_value=_Source())
    archive_cls = mocker.patch("main_trainer.AgeEncryptedArchive")
    archive_cls.return_value.store.return_value = ArchiveReceipt(
        path=str(tmp_path / "evidence-2026-W43.tar.gz.age"), sha256="cd" * 32, size_bytes=99
    )

    with caplog.at_level(logging.INFO, logger="main_trainer"):
        main_trainer._run_evidence_export(settings, now=NOW, out_dir=tmp_path)

    archive_cls.assert_called_once_with(RECIPIENT, tmp_path)
    name, files = archive_cls.return_value.store.call_args.args
    assert name == "evidence-2026-W43"
    assert b"salt" not in b"".join(files.values())
    assert "sha256=" + "cd" * 32 in caplog.text


def test_failed_export_does_not_break_the_run(
    settings: Settings, mocker: Any, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    settings.backup_age_recipient = RECIPIENT
    mocker.patch("main_trainer.SupabaseRepository", return_value=_Source())
    archive_cls = mocker.patch("main_trainer.AgeEncryptedArchive")
    archive_cls.return_value.store.side_effect = FileNotFoundError("age")

    main_trainer._run_evidence_export(settings, now=NOW, out_dir=tmp_path)

    assert "Evidence export failed" in caplog.text


def test_recipient_is_a_secret_settings_field() -> None:
    assert "backup_age_recipient" in SECRET_SETTINGS_FIELDS


def _steps() -> list[dict[str, Any]]:
    spec = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return [step for job in spec["jobs"].values() for step in job.get("steps", [])]


def _trainer_index(steps: list[dict[str, Any]]) -> int:
    return next(i for i, s in enumerate(steps) if str(s.get("run", "")).endswith("main_trainer.py"))


def test_trainer_step_maps_the_recipient_secret() -> None:
    steps = _steps()

    assert steps[_trainer_index(steps)]["env"]["BACKUP_AGE_RECIPIENT"] == SECRET_REF


def _step(steps: list[dict[str, Any]], step_id: str) -> dict[str, Any]:
    (step,) = [s for s in steps if s.get("id") == step_id]
    return step


def _age_pin(step: dict[str, Any]) -> tuple[str, str]:
    env = step["env"]
    return str(env["AGE_VERSION"]), str(env["AGE_SHA256"])


def test_age_is_installed_before_training_without_blocking_it() -> None:
    steps = _steps()
    install = _step(steps, "install-age")
    run = str(install["run"])
    version, sha256 = _age_pin(install)

    assert steps.index(install) < _trainer_index(steps)
    assert "continue-on-error" not in install
    assert install["env"]["BACKUP_AGE_RECIPIENT"] == SECRET_REF
    assert '[ -n "$BACKUP_AGE_RECIPIENT" ]' in run
    assert "::error title=Evidence backup::" in run
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    assert re.fullmatch(r"[0-9a-f]{64}", sha256)
    assert "sha256sum --check --strict" in run
    assert run.index("sha256sum --check --strict") < run.index("GITHUB_PATH")
    assert not re.search(r"apt-get\s+install[^\n]*\bage\b", WORKFLOW.read_text(encoding="utf-8"))


# Atrapa narzędzia: zapisuje wywołanie, zjada stdin (inaczej `echo |` łapie SIGPIPE).
# Udany `tar` kładzie `age/age`, który krok woła na końcu łańcucha.
_FAKE_TOOL = """#!/bin/sh
cat > /dev/null
echo "$0" >> "$CALLS"
{extra}
exit {status}
"""
_UNPACKED_AGE = """mkdir -p "$RUNNER_TEMP/age"
printf '#!/bin/sh\\necho v1.4.0\\n' > "$RUNNER_TEMP/age/age"
chmod +x "$RUNNER_TEMP/age/age"
"""


@pytest.mark.parametrize("failing", [None, "curl", "sha256sum", "tar"])
def test_failed_age_install_never_reaches_the_path_nor_stops_training(
    tmp_path: Path, failing: str | None
) -> None:
    # GitHub odpala `run:` jako `bash -e -o pipefail`; porażka w łańcuchu `&&` ma go
    # przerwać przed rozpakowaniem i dopisaniem do $GITHUB_PATH, a krok kończy się 0.
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("brak bash")
    install = _step(_steps(), "install-age")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    order = ("curl", "sha256sum", "tar")
    for tool in order:
        script = fake_bin / tool
        fails = tool == failing
        extra = _UNPACKED_AGE if tool == "tar" and not fails else ""
        script.write_text(_FAKE_TOOL.format(extra=extra, status=int(fails)), encoding="utf-8")
        script.chmod(0o755)
    runner_temp = tmp_path / "runner"
    runner_temp.mkdir()
    github_path = tmp_path / "github_path"
    calls = tmp_path / "calls"
    env = {
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "RUNNER_TEMP": str(runner_temp),
        "GITHUB_PATH": str(github_path),
        "CALLS": str(calls),
        "AGE_VERSION": _age_pin(install)[0],
        "AGE_SHA256": _age_pin(install)[1],
        "BACKUP_AGE_RECIPIENT": RECIPIENT,
    }

    result = subprocess.run(
        [bash, "-e", "-o", "pipefail", "-c", str(install["run"])],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )

    called = [Path(line).name for line in calls.read_text().splitlines()]
    assert result.returncode == 0, result.stderr
    if failing is None:
        assert called == list(order)
        assert github_path.read_text().splitlines() == [f"{runner_temp}/age"]
        assert "::error" not in result.stdout
    else:
        assert called == list(order[: order.index(failing) + 1])
        assert not github_path.exists()
        assert "::error title=Evidence backup::" in result.stdout
    assert RECIPIENT not in result.stdout + result.stderr


def test_final_backup_check_fails_the_job_when_a_configured_backup_is_missing() -> None:
    steps = _steps()
    check = _step(steps, "backup-check")
    run = str(check["run"])
    uploads = [s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact")]
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    job_steps = next(job["steps"] for job in jobs.values() if check in job.get("steps", []))

    assert uploads and all(steps.index(u) < steps.index(check) for u in uploads)
    assert job_steps.index(check) == len(job_steps) - 2
    assert "notify-failure.sh" in str(job_steps[-1]["run"])
    assert str(check.get("if", "")).replace(" ", "") == "${{!cancelled()}}"
    assert check["env"] == {"BACKUP_AGE_RECIPIENT": SECRET_REF}
    assert '[ -n "$BACKUP_AGE_RECIPIENT" ]' in run
    assert "data/backup/*.age" in run
    assert "::error title=Evidence backup::" in run
    assert "exit 1" in run


def test_ci_installs_the_same_pinned_age_before_the_unit_tests() -> None:
    steps = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]["quality"]["steps"]
    install = _step(steps, "install-age")
    unit_tests = next(s for s in steps if s.get("name") == "🧪 Pytest (unit tests)")
    run = str(install["run"])

    assert steps.index(install) < steps.index(unit_tests)
    assert _age_pin(install) == _age_pin(_step(_steps(), "install-age"))
    assert run.index("sha256sum --check --strict") < run.index("GITHUB_PATH")
    assert "continue-on-error" not in install


# Wagi modelu i tak są publiczne w Release `model-latest`; artefakt tylko przekazuje je
# jobowi publikacji bez kluczy (BEZ-12). Każdy inny upload byłby jawną kopią dowodów.
MODEL_WEIGHT_UPLOADS = frozenset(
    {
        "data/models/price_predictor.ubj",
        "data/models/price_predictor.json",
        "data/models/price_predictor_direction.ubj",
    }
)


def _upload_paths(upload: dict[str, Any]) -> list[str]:
    return [p.strip() for p in str(upload["with"]["path"]).splitlines() if p.strip()]


def _evidence_upload_violations(steps: list[dict[str, Any]]) -> list[str]:
    """Ścieżki uploadów, które mogłyby wynieść jawną kopię dowodów (pusta = OK)."""
    uploads = [s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact")]
    evidence = [u for u in uploads if str(u["with"]["name"]).startswith("evidence-backup-")]
    others = [u for u in uploads if u not in evidence]
    violations = [p for u in evidence for p in _upload_paths(u) if not p.endswith(".age")]
    violations += [p for u in others for p in _upload_paths(u) if p not in MODEL_WEIGHT_UPLOADS]
    if len(evidence) != 1 or not _upload_paths(evidence[0]):
        violations.append(f"{len(evidence)} uploadów evidence-backup-*")
    return violations


def test_only_encrypted_files_are_uploaded_with_90_day_retention() -> None:
    steps = _steps()
    (upload,) = [
        s
        for s in steps
        if str(s.get("uses", "")).startswith("actions/upload-artifact")
        and str(s["with"]["name"]).startswith("evidence-backup-")
    ]

    assert _evidence_upload_violations(steps) == []
    assert upload["with"]["retention-days"] == 90
    assert upload["with"]["if-no-files-found"] == "ignore"
    assert str(upload.get("if", "")).replace(" ", "") == "${{!cancelled()}}"
    assert steps.index(upload) > _trainer_index(steps)


def test_guard_rejects_a_plaintext_upload_path() -> None:
    steps = copy.deepcopy(_steps())
    (upload,) = [s for s in steps if str(s.get("with", {}).get("name", "")).startswith("evidence-")]
    upload["with"]["path"] = "data/backup/\n"

    assert _evidence_upload_violations(steps) == ["data/backup/"]


def test_env_example_ships_a_recipient_placeholder_that_is_not_a_key() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    values = [line.split("=", 1)[1] for line in lines if line.startswith("BACKUP_AGE_RECIPIENT=")]

    assert values == ["age1replace-with-your-age-public-key"]
    assert not is_age_recipient(values[0])


def test_backup_directory_is_git_ignored() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert "/data/backup/" in ignored


def _runbook_section(heading: str) -> str:
    text = (ROOT / "docs" / "running-locally.md").read_text(encoding="utf-8")
    return re.split(r"\n#{2,3} ", text.split(heading, 1)[1], maxsplit=1)[0]


def test_restore_runbook_states_that_decrypting_needs_age_1_4() -> None:
    section = _runbook_section("### Restoring the evidence backup (NIEZ-48)")

    assert "age ≥ 1.4" in section
    assert "age --decrypt -i" in section


def test_backup_runbook_enables_the_post_quantum_recipient_from_the_key_file() -> None:
    lines = (ROOT / "docs" / "running-locally.md").read_text(encoding="utf-8").splitlines()
    paragraph = next(line for line in lines if line.startswith("**Evidence backup (NIEZ-32).**"))

    assert "age1pq1" in paragraph
    assert "age-keygen -y backup-key.txt | gh secret set BACKUP_AGE_RECIPIENT" in paragraph


class _RecordingSource(EvidenceSourcePort):
    def __init__(self) -> None:
        self.requested: dict[str, tuple[str, ...]] = {}

    def read_rows(self, table: str, columns: Sequence[str]) -> list[dict[str, Any]]:
        self.requested[table] = tuple(columns)
        return []


@pytest.mark.parametrize("stale_quote_enabled", [True, False])
def test_export_reads_stale_quote_only_with_the_flag(
    settings: Settings, mocker: Any, tmp_path: Path, stale_quote_enabled: bool
) -> None:
    # NIEZ-50: przed migracją 055 kolumny nie ma — eksport bierze ją za flagą DAT-14.
    settings.backup_age_recipient = RECIPIENT
    settings.stale_quote_enabled = stale_quote_enabled
    source = _RecordingSource()
    mocker.patch("main_trainer.SupabaseRepository", return_value=source)
    mocker.patch("main_trainer.AgeEncryptedArchive")

    main_trainer._run_evidence_export(settings, now=NOW, out_dir=tmp_path)

    assert ("stale_quote" in source.requested["prediction_logs"]) is stale_quote_enabled
