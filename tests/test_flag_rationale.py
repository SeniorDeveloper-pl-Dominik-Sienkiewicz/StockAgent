"""DOC-19: uzasadnienia flag mieszkają w docs/decisions.md, a configuration.md na nie linkuje.

`test_markdown_links` zdejmuje kotwicę `#…` przed sprawdzeniem pliku, więc literówka w
`decisions.md#flag-…` albo wpis bez żadnego linku przeszłyby niezauważone. Ten strażnik
pilnuje obu kierunków: każdy link ma kotwicę, a każda kotwica ma link.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
CONFIGURATION = ROOT / "docs" / "configuration.md"
DECISIONS = ROOT / "docs" / "decisions.md"
RATIONALE_HEADING = "## Flag rationale"
SECTION_ANCHOR = "flag-rationale"  # slug nagłówka sekcji, nie kotwica wpisu

_LINK = re.compile(r"\]\(decisions\.md#(flag-[\w-]+)\)")
_ANCHOR = re.compile(r'<a id="(flag-[\w-]+)"></a>')


def _rationale_section() -> str:
    text = DECISIONS.read_text(encoding="utf-8")
    assert RATIONALE_HEADING in text, "docs/decisions.md nie ma sekcji Flag rationale"
    start = text.index(RATIONALE_HEADING)
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def _linked_anchors() -> set[str]:
    found = set(_LINK.findall(CONFIGURATION.read_text(encoding="utf-8")))
    return found - {SECTION_ANCHOR}


def _defined_anchors() -> set[str]:
    return set(_ANCHOR.findall(_rationale_section()))


def test_every_rationale_link_in_configuration_has_an_anchor() -> None:
    linked = _linked_anchors()

    assert linked, "configuration.md nie linkuje do żadnego uzasadnienia flagi"
    assert sorted(linked - _defined_anchors()) == []


def test_every_rationale_entry_is_linked_from_configuration() -> None:
    defined = _defined_anchors()

    assert defined, "sekcja Flag rationale nie ma żadnej kotwicy flag-…"
    assert sorted(defined - _linked_anchors()) == []


# Flagi czekające na koniec EXP-02/03: wyłączone w `config.toml`, a blok komentarza nad nimi
# wskazuje te eksperymenty albo ich datę końca. Każda ma mieć dokładnie jeden wiersz tabeli
# „Post-experiment rollout”, żeby po 2027-01-29 nie została flaga bez miejsca w kolejce.
ROLLOUT_HEADING = "## Post-experiment rollout"
CONFIG_TOML = ROOT / "config.toml"
_OFF_FLAG = re.compile(r"^([a-z0-9_]+_enabled)\s*=\s*false\b")
_WAITING_FOR_EXPERIMENTS = re.compile(r"EXP-02|EXP-03|2027-01-29")
_ROLLOUT_ROW = re.compile(r"^\|\s*`([a-z0-9_]+_enabled)`\s*\|")
EXPECTED_WAITING_FLAGS = 16


def _flags_waiting_for_the_experiments() -> set[str]:
    lines = CONFIG_TOML.read_text(encoding="utf-8").splitlines()
    waiting: set[str] = set()
    for index, line in enumerate(lines):
        flag = _OFF_FLAG.match(line)
        if flag is None:
            continue
        comment: list[str] = []
        cursor = index - 1
        while cursor >= 0 and lines[cursor].startswith("#"):
            comment.append(lines[cursor])
            cursor -= 1
        if _WAITING_FOR_EXPERIMENTS.search(" ".join(comment)):
            waiting.add(flag.group(1))
    return waiting


def _rollout_rows() -> list[str]:
    text = DECISIONS.read_text(encoding="utf-8")
    assert ROLLOUT_HEADING in text, "docs/decisions.md nie ma sekcji Post-experiment rollout"
    start = text.index(ROLLOUT_HEADING)
    end = text.find("\n## ", start + 1)
    section = text[start:] if end == -1 else text[start:end]
    return [
        match.group(1)
        for line in section.splitlines()
        if (match := _ROLLOUT_ROW.match(line)) is not None
    ]


def test_every_flag_waiting_for_the_experiments_has_a_rollout_slot() -> None:
    waiting = _flags_waiting_for_the_experiments()
    rows = _rollout_rows()

    assert len(waiting) == EXPECTED_WAITING_FLAGS, sorted(waiting)
    assert sorted(waiting - set(rows)) == [], "flaga czeka na eksperymenty, a nie ma wiersza"
    assert sorted(set(rows) - waiting) == [], "wiersz dla flagi, która nie czeka"
    assert len(rows) == len(set(rows)), "flaga ma więcej niż jeden wiersz"
