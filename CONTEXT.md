# CONTEXT.md — zasady pracy w repo StockAgent

StockAgent to zestaw wsadowych jobów w Pythonie (Fast Loop, Slow Loop, watch i inne `main_*.py`),
które analizują rynek z pomocą LLM i XGBoost, rozliczają własne predykcje i wysyłają raport
mailem; stan trzymają w Supabase.

Jedyne źródło zasad dla każdego agenta (Codex, Claude Code, Gemini i innych) i dla ludzi
(DOC-29, D-24). `AGENTS.md`, `CLAUDE.md` i `GEMINI.md` tylko tu odsyłają; `CLAUDE.md` importuje
ten plik linią `@CONTEXT.md` i dokłada wyłącznie dodatki samego Claude Code. Nową regułę dopisuj
tutaj albo w pliku z tabeli poniżej, nigdy w kopii — dwie pełne wersje już raz się rozjechały
(G58); `tests/test_docs_consistency.py::test_claude_md_delegates_to_agents_md` pilnuje, że żadna
sekcja nie stoi w obu plikach.

## Przeczytaj przed zmianą

Tu stoi to, czego potrzebuje każde zadanie. Przed zmianą w obszarze z tabeli przeczytaj cały jego
plik: tamte zasady obowiązują tak samo jak te. Zadanie z dwóch obszarów wymaga obu plików.

| Zanim zmienisz | Przeczytaj |
|---|---|
| `main_*.py`, graf Fast Loopa, use case, port albo adapter i jego błędy, sekcję maila, pole z ułamkiem lub procentem | [docs/agents/architecture.md](docs/agents/architecture.md) |
| wywołanie płatnego portu, limity i koszty, snapshot ceny, rozliczanie predykcji, kod wyjścia i niedostarczony raport, paper ledger, trening ML, tryb cienia, atestacje, publiczne strony | [docs/agents/domain-rules.md](docs/agents/domain-rules.md) |
| test albo fixture, mock portu lub adaptera, payload dostawcy, metodę `RepositoryPort` / `SupabaseRepository` | [docs/agents/testing.md](docs/agents/testing.md) |
| `supabase/migrations/`, kolumnę, tabelę, widok, funkcję SQL, uprawnienia, flagę zależną od migracji, runbook odtworzenia | [docs/agents/migrations.md](docs/agents/migrations.md) |
| `config.toml`, `.env.example`, pole `Settings`, flagę `*_enabled` | [docs/agents/configuration.md](docs/agents/configuration.md) |
| komentarz lub docstring z numerem (`R-N`, `G-N`, „#N”), decyzję w `docs/decisions.md`, incydent, uzasadnienie flagi | [docs/agents/decision-log.md](docs/agents/decision-log.md) |

## Stack i narzędzia

- **Python 3.14**, manager zależności: **`uv`** (nie `pip`!). Każda komenda przez `uv run ...`.
- Dodanie zależności: `uv add <pkg>` → commituj **oba** `pyproject.toml` + `uv.lock`.
- macOS: XGBoost wymaga `brew install libomp` (jednorazowo).

## Quality gate — przed zgłoszeniem pracy jako gotowej

Każda zmiana w kodzie musi przejść **wszystkie cztery**:

```bash
uv run ruff check .
uv run ruff format --check .   # CI-17: repo jest sformatowane; przed commitem `uv run ruff format <pliki>`
uv run mypy          # strict mode; zakres = [tool.mypy].files (src + main_*.py + cały tests/, TEST-13)
uv run pytest -m "not integration and not containers"   # jak CI; kontenerowe: uv run pytest -m containers (Docker)
```

Nie zgłaszaj pracy jako ukończonej, dopóki te cztery nie są zielone. Commit samego
formatowania dopisz do `.git-blame-ignore-revs`.
Po zmianie grafu, use case'a, rady, rozliczania, maila albo `config.toml` przejdź też
[run-app](.claude/skills/run-app/SKILL.md) i napisz, co było w mailu. Commituj lokalnie i zgłoś, że praca
jest gotowa; push dopiero, gdy właściciel poprosi o zakończenie.
Jednorazowo per klon: `uv tool install pre-commit && pre-commit install` — hooki: ruff check,
ruff format --check, `uv lock --check`, gitleaks, check-toml, check-yaml (CI-27); mypy i pytest
zostają w bramce.
Dwa cykle Fast Loopa na atrapach, bez kluczy, bazy i sieci, i podgląd maila:
[run-app](.claude/skills/run-app/SKILL.md).
Jeden plik testów, bez Dockera i kluczy: `uv run pytest tests/test_markdown_links.py`.
Goły `# type: ignore` odrzuca mypy (`ignore-without-code`, CI-15); liczba `# type: ignore[...]`
i `cast(Any, …)` w `src/` i `main_*.py` tylko maleje — obniż `TYPE_IGNORE_BASELINE` /
`CAST_ANY_BASELINE` (`tests/test_quality_gate_sync.py`) w commicie, który usuwa ucieczkę.
Brak stubów wyciszamy tylko per moduł (`[[tool.mypy.overrides]]`: pandas, jsonschema, psycopg2,
docker, testcontainers); nowa biblioteka bez stubów = `types-*` albo wpis w override. Ruff ma
RUF100 (martwe `noqa`).
Workflow z `main_*.py` poza `ci.yml` synchronizuje `uv sync --frozen --no-dev` (CI-18);
narzędzie przez `uvx` w workflowie ma dokładną wersję (CI-23).
CI (job `quality`) uruchamia pytest dodatkowo z `--cov=src/domain --cov-branch --cov-fail-under=98`
(CI-03). Próg tylko rośnie: ten sam numer w `[tool.coverage.report].fail_under` i w
`COVERAGE_RATCHET` (`tests/test_quality_gate_sync.py`).

## Architektura — Hexagonal + DDD

Kierunek zależności jest **jednokierunkowy**, nie wolno go odwracać:

```
domain  ←  application  ←  infrastructure
```

- **`src/domain/`** — czysta logika biznesowa. **Zero importów zewnętrznych** (brak
  `requests`, `pandas`, `openai`, `langgraph` itd.). Tylko stdlib + inne moduły domeny.
- **`src/application/`** — porty (interfejsy ABC w `ports.py`), use cases, graf
  LangGraph, prompty, report builder. Zna `domain`, **nie zna** konkretnych adapterów.
- **`src/infrastructure/`** — adaptery implementujące porty. Jedyne miejsce z I/O.
- **`main_*.py`** — DI Container. Jedyne miejsce, gdzie konkretne adaptery są łączone z use
  case'ami; co wolno któremu entry-pointowi, opisuje `docs/agents/architecture.md`.

Nowa integracja zewnętrzna = nowy port w `application/ports.py` + adapter w
`infrastructure/`. Nigdy nie wstrzykuj konkretnej klasy infrastruktury do `application`.

## TDD — testy przed implementacją

Pracuj cyklem **Red → Green → Refactor**: najpierw test (który failuje), potem
minimalna implementacja, na końcu porządki. Każdy port ma testy z mockami,
każdy adapter ma testy jednostkowe (mock sieci) + opcjonalnie integracyjne.
Przed `scripts/merge.sh`, w worktree: `uv run python main_tools.py commit-policy` — każdy `fix:`
na gałęzi zmienia `tests/` albo idzie po commicie `test:` (DOC-27); `fix(ci):` i `fix(docs):`
są zwolnione.

## Sekrety

- **Nigdy** nie commituj `.env`. Do `.env.example` wpisuj wyłącznie placeholdery.
- `.env.pass` jest w repo i niesie wyłącznie odnośniki `pass://Dev/StockAgent/<KLUCZ>` do Proton
  Pass, nigdy wartości; nowy klucz w `.env.example` = odnośnik tutaj (opcjonalny zakomentowany).
  Pilnuje tego `tests/test_proton_pass_references.py`. Uruchomienie: `docs/running-locally.md`.
- Klucze API w GitHub Actions: jako Repository Secrets (workflowy czytają `${{ secrets.* }}`).
  Wyjątek: `SUPABASE_DB_URL` to sekret środowiska `production-db` (BEZ-22), nie repo;
  `scripts/gh-secrets-*.sh` znają go z `ENVIRONMENT_SECRETS`.
- Pozycje, P/L i adresy e-mail nigdy nie trafiają do promptu ani embeddingu. Inwentarz jest w
  `docs/data-flows.md`, strażnik w `tests/test_llm_private_data_guard.py` (BEZ-32). Nowe pole
  promptu = wiersz w tabeli `docs/data-flows.md`.
- Nowy sekret (w workflowie albo w `.env.example`) = wiersz w tabeli „Secrets inventory and
  rotation” w `SECURITY.md` (rola, konto, rotacja, bez wartości i prefiksu klucza);
  pilnuje tego `tests/test_secrets_inventory.py` (BEZ-24).

## Język

- Komentarze w kodzie i treść raportu mailowego: **polski**.
- `README.md` i `SECURITY.md`: **angielski**.
- Identyfikatory (klasy, funkcje, zmienne): angielski.

## Lokalne koncepcje

- Propozycje nowych funkcji, plany, audyty i notatki badawcze trzymaj w lokalnym
  `docs/concepts/`, wykluczonym z Gita. Utrzymywana dokumentacja techniczna i przyjęte
  decyzje architektoniczne zostają śledzone w pozostałej części `docs/`.
