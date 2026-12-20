"""`.env.pass` jest w publicznym repo, więc niesie wyłącznie odnośniki do Proton Pass.

Wartość wklejona zamiast odnośnika byłaby wyciekiem, a klucz spoza `.env.example` — sekretem
bez opisu i bez wiersza w SECURITY.md. Przełączniki `DB_WRITES_ENABLED` i `PAID_CALLS_ENABLED`
nie mają tu wpisu: ich brak znaczy „bez zapisu i bez płatnych wywołań”.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.test_secrets_inventory import _env_example_secrets

ROOT = Path(__file__).parent.parent
_ASSIGNMENT = re.compile(r"^(?:# )?([A-Z][A-Z0-9_]*)=(.*)$")


def _references() -> dict[str, str]:
    lines = (ROOT / ".env.pass").read_text(encoding="utf-8").splitlines()
    return {match[1]: match[2] for line in lines if (match := _ASSIGNMENT.match(line))}


def test_env_pass_holds_only_references_to_its_own_fields() -> None:
    references = _references()

    assert references == {name: f"pass://Dev/StockAgent/{name}" for name in references}


def test_env_pass_names_exactly_the_secrets_of_env_example() -> None:
    assert set(_references()) == _env_example_secrets()


def test_env_pass_has_no_line_that_is_neither_reference_nor_comment() -> None:
    lines = (ROOT / ".env.pass").read_text(encoding="utf-8").splitlines()

    assert [line for line in lines if line and line[0] != "#" and not _ASSIGNMENT.match(line)] == []
