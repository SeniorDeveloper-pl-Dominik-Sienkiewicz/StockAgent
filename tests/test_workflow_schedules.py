"""DOC-07: README zachowuje historię pauzy i opisuje aktualny stan Fast Loopa."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).parent.parent
README = ROOT / "README.md"
FAST_LOOP_WORKFLOW = ROOT / ".github" / "workflows" / "fast_loop_12h.yml"
STATUS_HEADING = "## Status"


def _fast_loop_schedule() -> list[Any]:
    spec = yaml.safe_load(FAST_LOOP_WORKFLOW.read_text(encoding="utf-8"))
    # PyYAML (YAML 1.1) czyta gołe `on:` jako klucz True.
    triggers = spec.get("on", spec.get(True)) or {}
    return list(triggers.get("schedule") or []) if isinstance(triggers, dict) else []


def _status_section(readme: str) -> str:
    _, _, rest = readme.partition(f"\n{STATUS_HEADING}\n")
    return rest.split("\n## ", 1)[0]


def test_fast_loop_readme_has_a_status_section_with_resume_conditions() -> None:
    readme = README.read_text(encoding="utf-8")

    assert STATUS_HEADING in readme
    assert "Resume" in _status_section(readme)


def test_status_section_dates_the_pause_and_links_the_checklist_and_the_runs() -> None:
    section = _status_section(README.read_text(encoding="utf-8"))

    assert "2026-08-17" in section
    assert "02fc397" in section
    assert "docs/resume-checklist.md" in section
    assert "https://github.com/DominikSienkiewicz/StockAgent/actions" in section


def _limitations_section(readme: str) -> str:
    _, _, rest = readme.partition("\n## What this does NOT prove")
    return rest.split("\n## ", 1)[0]


def test_fast_loop_readme_matches_the_schedule() -> None:
    """Pkt 5 i 6 „What this does NOT prove” mówiły o pauzie od 2026-08-17, choć cron
    działa od 2026-10-23 i sekcja Status opisuje wznowienie — README przeczyło sobie."""
    readme = README.read_text(encoding="utf-8")
    if _fast_loop_schedule():
        section = _limitations_section(readme)
        assert section
        assert "paused" not in section
        assert "2026-08-17" not in section
    else:
        assert "paused" in _status_section(readme).lower()
