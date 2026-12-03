"""Strażnik alertu o porażce jobu (NIEZ-23).

GitHub mailuje o porażce crona tylko autora ostatniej zmiany crona i nie odróżnia
timeoutu od crasha, a anulowanie przez timeout jest całkowicie ciche. Każdy
workflow z cronem albo zapisem kończy się więc krokiem, który przy porażce lub
anulowaniu wysyła mail przez Resend — kanał, którego sekrety już są w repo.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).parent.parent
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
SCRIPT = ROOT / "scripts" / "notify-failure.sh"
# Kanał alertu poza produkcyjnym: workflow → prefiks jego sekretów Resend. Smoke ma własne
# sekrety SMOKE_* (CI-05), więc jego mail o porażce nie idzie na adres digestu.
ALERT_SECRET_PREFIX = {"integration_smoke.yml": "SMOKE_"}

FAKE_CURL = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$FAKE_DIR/args"
cat > "$FAKE_DIR/stdin"
for arg in "$@"; do
  case "$arg" in @*) cp "${arg#@}" "$FAKE_DIR/body" ;; esac
done
"""


def _triggers(spec: dict[Any, Any]) -> dict[str, Any]:
    # PyYAML (YAML 1.1) czyta gołe `on:` jako klucz True.
    triggers = spec.get("on", spec.get(True)) or {}
    return triggers if isinstance(triggers, dict) else {}


def _writes_to_the_database(spec: dict[Any, Any]) -> bool:
    """Job produkcyjny: zapis do bazy (`DB_WRITES_ENABLED`) albo środowisko z DDL (BEZ-22)."""
    for job in (spec.get("jobs") or {}).values():
        if job.get("environment") == "production-db":
            return True
        for step in job.get("steps", []):
            if str(dict(step.get("env") or {}).get("DB_WRITES_ENABLED", "")).lower() == "true":
                return True
    return False


def _alerted_workflows() -> dict[str, dict[Any, Any]]:
    """Workflowy z cronem albo z zapisem do bazy — każdy ich job musi alarmować o porażce."""
    specs = {
        path.name: yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in sorted(WORKFLOWS_DIR.glob("*.y*ml"))
    }
    return {
        name: spec
        for name, spec in specs.items()
        if "schedule" in _triggers(spec) or _writes_to_the_database(spec)
    }


def _alert_violations(name: str, job_name: str, job: dict[str, Any]) -> list[str]:
    steps = job.get("steps", [])
    last = steps[-1] if steps else {}
    condition = str(last.get("if", ""))
    env = dict(last.get("env") or {})
    prefix = ALERT_SECRET_PREFIX.get(name, "")
    label = f"{name}:{job_name}"
    violations = []
    if not ("failure()" in condition and "cancelled()" in condition):
        violations.append(f"{label}: ostatni krok bez `if: failure() || cancelled()`")
    if "scripts/notify-failure.sh" not in str(last.get("run", "")):
        violations.append(f"{label}: ostatni krok nie woła scripts/notify-failure.sh")
    for key in ("RESEND_API_KEY", "DIGEST_TO_EMAIL"):
        if env.get(key) != f"${{{{ secrets.{prefix}{key} }}}}":
            violations.append(f"{label}: {key} nie z sekretu {prefix}{key}")
    return violations


def test_every_scheduled_workflow_is_alerted() -> None:
    workflows = _alerted_workflows()
    assert workflows, "żaden workflow z cronem ani zapisem — strażnik bez celu"

    violations = [
        violation
        for name, spec in workflows.items()
        for job_name, job in spec["jobs"].items()
        for violation in _alert_violations(name, job_name, job)
    ]

    assert violations == [], violations


def _run_script(tmp_path: Path, **env: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    if shutil.which("jq") is None:
        pytest.skip("skrypt wymaga jq (jest na runnerach GitHuba)")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl = fake_bin / "curl"
    curl.write_text(FAKE_CURL, encoding="utf-8")
    curl.chmod(0o755)
    full_env = {
        "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        "FAKE_DIR": str(tmp_path),
        **env,
    }
    result = subprocess.run(
        [str(SCRIPT), "🟢 Fast Loop"], env=full_env, capture_output=True, text=True, check=False
    )
    return result, tmp_path


def test_failure_alert_mails_the_run_with_the_key_on_stdin(tmp_path: Path) -> None:
    result, out = _run_script(
        tmp_path,
        RESEND_API_KEY="re_test_key",
        DIGEST_TO_EMAIL="owner@example.com",
        RUN_URL="https://github.com/o/r/actions/runs/42",
        JOB_STATUS="cancelled",
    )

    assert result.returncode == 0, result.stderr
    args = (out / "args").read_text(encoding="utf-8")
    assert "https://api.resend.com/emails" in args
    assert "re_test_key" not in args, "klucz nie może trafić do argv"
    assert "Authorization: Bearer re_test_key" in (out / "stdin").read_text(encoding="utf-8")
    body = json.loads((out / "body").read_text(encoding="utf-8"))
    assert body["to"] == ["owner@example.com"]
    assert "Fast Loop" in body["subject"] and "cancelled" in body["subject"]
    assert "https://github.com/o/r/actions/runs/42" in body["text"]
    assert body["from"]


def test_missing_key_warns_without_failing_or_calling_resend(tmp_path: Path) -> None:
    result, out = _run_script(tmp_path, DIGEST_TO_EMAIL="owner@example.com")

    assert result.returncode == 0
    assert "::warning::" in result.stdout
    assert not (out / "args").exists()
