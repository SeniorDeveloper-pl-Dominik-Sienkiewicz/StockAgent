"""Tabela relacji `docs/data-and-access.md` nadąża za migracjami (DOC-37).

Dokument modelu danych jest ręczny i zdryfuje tak, jak lista migracji w
running-locally kończąca się kiedyś na 018. Bez Dockera: relacje (tabele,
widoki, widoki zmaterializowane) wyliczamy z tekstu `supabase/migrations/*.sql`
w kolejności aplikowania — `CREATE` dodaje, `DROP` zdejmuje — i porównujemy z
pierwszą kolumną tabeli w sekcji `## Relations`.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"
DATA_AND_ACCESS = ROOT / "docs" / "data-and-access.md"

_LINE_COMMENT = re.compile(r"--[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_RELATION_NAME = r"(?:public\.)?\"?(?P<name>\w+)\"?"
_CREATE = re.compile(
    r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:UNLOGGED\s+)?(?:MATERIALIZED\s+)?(?:TABLE|VIEW)\s+"
    r"(?:IF\s+NOT\s+EXISTS\s+)?" + _RELATION_NAME,
    re.IGNORECASE,
)
_DROP = re.compile(
    r"\bDROP\s+(?:MATERIALIZED\s+)?(?:TABLE|VIEW)\s+(?:IF\s+EXISTS\s+)?" + _RELATION_NAME,
    re.IGNORECASE,
)
_RELATION_ROW = re.compile(r"^\| `(?P<name>\w+)` \|", re.MULTILINE)


def relations_after(sql_scripts: list[str]) -> set[str]:
    """Relacje, które zostają po zaaplikowaniu skryptów w podanej kolejności."""
    relations: set[str] = set()
    for script in sql_scripts:
        code = _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", script))
        events = sorted(
            [(m.start(), True, m["name"]) for m in _CREATE.finditer(code)]
            + [(m.start(), False, m["name"]) for m in _DROP.finditer(code)]
        )
        for _, created, name in events:
            if created:
                relations.add(name.lower())
            else:
                relations.discard(name.lower())
    return relations


def documented_relations(markdown: str) -> set[str]:
    """Pierwsza kolumna tabeli w sekcji `## Relations` (do następnego `## `)."""
    section = re.split(r"^## Relations$", markdown, maxsplit=1, flags=re.MULTILINE)[1]
    section = re.split(r"^## ", section, maxsplit=1, flags=re.MULTILINE)[0]
    table = section.split("\n| Function |", 1)[0]
    return {m["name"] for m in _RELATION_ROW.finditer(table)}


_RELATION_ROW_WITH_CLASS = re.compile(
    r"^\| `(?P<name>\w+)` \|[^|\n]*\|\s*(?P<data_class>[^|\n]*)\|", re.MULTILINE
)
MODEL_OUTPUT = "Model output"


def _relations_table(markdown: str) -> str:
    section = re.split(r"^## Relations$", markdown, maxsplit=1, flags=re.MULTILINE)[1]
    section = re.split(r"^## ", section, maxsplit=1, flags=re.MULTILINE)[0]
    return section.split("\n| Function |", 1)[0]


def model_output_relations(markdown: str) -> set[str]:
    """NIEZ-32: relacje, których kolumna „Data class” zaczyna się od „Model output” —
    dowód, który kopia zapasowa ma eksportować albo jawnie wykluczać."""
    return {
        m["name"]
        for m in _RELATION_ROW_WITH_CLASS.finditer(_relations_table(markdown))
        if m["data_class"].strip().startswith(MODEL_OUTPUT)
    }


_CREATE_TABLE_BODY = re.compile(
    r"\bCREATE\s+(?:UNLOGGED\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?" + _RELATION_NAME + r"\s*\(",
    re.IGNORECASE,
)
_ALTER_TABLE = re.compile(
    r"\bALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?" + _RELATION_NAME + r"(?P<actions>[^;]*);",
    re.IGNORECASE,
)
_ADD_COLUMN = re.compile(
    r"\bADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?\"?(?P<column>\w+)\"?", re.IGNORECASE
)
_NOT_A_COLUMN = {"constraint", "primary", "unique", "check", "foreign", "exclude", "like"}


def _balanced_body(code: str, start: int) -> str:
    """Treść nawiasu otwartego tuż przed `start` (do pasującego zamknięcia)."""
    depth = 1
    for index in range(start, len(code)):
        if code[index] == "(":
            depth += 1
        elif code[index] == ")":
            depth -= 1
            if depth == 0:
                return code[start:index]
    return code[start:]


def _top_level_items(body: str) -> list[str]:
    items: list[str] = []
    depth = 0
    current: list[str] = []
    for char in body:
        if char == "," and depth == 0:
            items.append("".join(current))
            current = []
            continue
        depth += {"(": 1, ")": -1}.get(char, 0)
        current.append(char)
    items.append("".join(current))
    return items


def migrated_columns(sql_scripts: list[str]) -> dict[str, set[str]]:
    """NIEZ-32: kolumny każdej tabeli z `CREATE TABLE (...)` i `ALTER TABLE ... ADD COLUMN`
    (migracje nie usuwają ani nie zmieniają nazw kolumn, więc dodawanie wystarcza)."""
    columns: dict[str, set[str]] = {}
    for script in sql_scripts:
        code = _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", script))
        for match in _CREATE_TABLE_BODY.finditer(code):
            table = columns.setdefault(match["name"].lower(), set())
            for item in _top_level_items(_balanced_body(code, match.end())):
                words = item.split()
                if words and words[0].lower() not in _NOT_A_COLUMN:
                    table.add(words[0].strip('"').lower())
        for match in _ALTER_TABLE.finditer(code):
            table = columns.setdefault(match["name"].lower(), set())
            table.update(m["column"].lower() for m in _ADD_COLUMN.finditer(match["actions"]))
    return columns


def test_model_output_relations_reads_the_data_class_column() -> None:
    markdown = (
        "## Relations\n\n| Relation | Migrations | Data class | RLS |\n|---|---|---|---|\n"
        "| `alpha` | `001`, `002` | Model output: forecasts | on |\n"
        "| `beta` | `003` | Operational: quotas | on |\n\n"
        "| Function | Migration |\n|---|---|\n| `gamma` | x | Model output: no | y |\n"
    )

    assert model_output_relations(markdown) == {"alpha"}


def test_column_extractor_reads_create_table_and_add_column() -> None:
    scripts = [
        "CREATE TABLE IF NOT EXISTS public.alpha (\n"
        "    id BIGSERIAL PRIMARY KEY,\n"
        "    price DECIMAL(14, 4) NOT NULL CHECK (price > 0),\n"
        "    -- ghost TEXT,\n"
        "    CONSTRAINT alpha_one UNIQUE (id, price)\n);",
        "ALTER TABLE alpha ADD COLUMN IF NOT EXISTS note TEXT,\n"
        "    ADD COLUMN stamp TIMESTAMPTZ, ADD CONSTRAINT x CHECK (note <> '');",
    ]

    assert migrated_columns(scripts) == {"alpha": {"id", "price", "note", "stamp"}}


def test_extractor_follows_create_and_drop_and_skips_comments() -> None:
    scripts = [
        "-- CREATE TABLE IF NOT EXISTS, CREATE INDEX IF NOT EXISTS.\n"
        "CREATE TABLE IF NOT EXISTS public.alpha (id int);\n"
        "/* CREATE TABLE ghost (id int); */\n"
        "create materialized view beta AS SELECT 1;",
        "DROP MATERIALIZED VIEW IF EXISTS beta;\nCREATE MATERIALIZED VIEW beta AS SELECT 2;\n"
        "CREATE OR REPLACE VIEW gamma AS SELECT 1;\nDROP TABLE alpha;",
    ]

    assert relations_after(scripts) == {"beta", "gamma"}


def test_extractor_reads_only_the_relations_table() -> None:
    markdown = (
        "## Relations\n\n| Relation | Migrations |\n|---|---|\n| `alpha` | `001` |\n\n"
        "| Function | Migration |\n|---|---|\n| `refresh()` | `001` |\n\n"
        "## Keys\n\n| `beta` | x |\n"
    )

    assert documented_relations(markdown) == {"alpha"}


def test_every_migrated_relation_has_a_row_in_data_and_access() -> None:
    scripts = [path.read_text(encoding="utf-8") for path in sorted(MIGRATIONS_DIR.glob("*.sql"))]
    migrated = relations_after(scripts)
    documented = documented_relations(DATA_AND_ACCESS.read_text(encoding="utf-8"))

    assert sorted(migrated - documented) == [], "relacja z migracji bez wiersza w docs"
    assert sorted(documented - migrated) == [], "wiersz w docs bez relacji w migracjach"
