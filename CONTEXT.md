# CONTEXT.md — zasady pracy w repo StockAgent

StockAgent to zestaw wsadowych jobów w Pythonie (Fast Loop, Slow Loop, watch i inne `main_*.py`),
które analizują rynek z pomocą LLM i XGBoost, rozliczają własne predykcje i wysyłają raport
mailem; stan trzymają w Supabase.

Jedyne źródło zasad dla każdego agenta (Codex, Claude Code, Gemini i innych) i dla ludzi
(DOC-29). `AGENTS.md`, `CLAUDE.md` i `GEMINI.md` tylko tu odsyłają; `CLAUDE.md` importuje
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
Jednorazowo per klon: `uv tool install pre-commit && pre-commit install` — hooki: ruff check,
ruff format --check, `uv lock --check`, gitleaks, check-toml, check-yaml (CI-27); mypy i pytest
zostają w bramce.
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

## Konwencje testów

- Adaptery HTTP: testy mockują **`requests.Session.get` / `requests.Session.post`**
  (adaptery wołają przez `self._session` z `_http.build_session()`, nie przez gołe `requests`).
- Adapter z sekretem w URL-u albo nagłówku woła `safe_get` / `raise_for_status_redacted`
  z `_http.py`, a jego test sprawdza, że komunikat wyjątku nie zawiera sekretu.
- Testy integracyjne (prawdziwe API): oznaczone `@pytest.mark.integration`,
  pomijane bez kluczy w env. CI uruchamia `pytest -m "not integration and not containers"`,
  a testy kontenerowe osobnym krokiem `pytest -m containers`.
- Mocki portów: `Mock(spec=SomePort)`.
- Prawdziwe `Settings` w testach, nie `MagicMock`: `build_settings(**overrides)` z
  `tests/entrypoint_support.py` (rzuca na nieznane pole) albo `Settings(**NO_ENV_FILE, ...)`
  z `tests/settings_kwargs.py` — mypy ma plugin `pydantic.mypy` (`init_typed`,
  `init_forbid_extra`) i zna `_env_file`; `NO_ENV_FILE` zostaje wspólną konwencją testów.
  Wspólne fixture'y `settings` i `mock_external_clients` żyją w `tests/conftest.py`.
- Stan bota i wyciszenia to osobne porty `BotStatePort` i `SymbolMutePort` (adapter
  `bot_store.py`, nie `RepositoryPort`); kontrakt w
  `test_supabase_repo_postgrest.py::TestBotStoreContract`.
- Adapter Supabase buduje klienta przez `build_supabase_client` (`adapters/_supabase.py`, limit
  PostgREST 15 s, NIEZ-35); testy patchują `<moduł>.build_supabase_client`. Token Finnhub idzie
  nagłówkiem `X-Finnhub-Token` (`finnhub_auth_headers`, BEZ-15).
- Payloady dostawców: `tests/fixtures/providers/` (TEST-16). Nowy parser adaptera = plik w
  kształcie prawdziwej odpowiedzi (bez kluczy i treści newsów) + test w
  `tests/infrastructure/test_provider_shapes.py`.
- Nowa kolumna, RPC albo metoda `SupabaseRepository` = test kontraktowy w
  `tests/infrastructure/test_supabase_repo_postgrest.py` (marker `containers`, prawdziwy
  PostgREST z JWT, jeden zestaw kontenerów na moduł, TEST-17).
- `InMemoryRepository` (`src/infrastructure/adapters/in_memory_repo.py`) to fake `RepositoryPort`
  dla trybu offline (`main_tools.py offline`, DX-04). Nowa metoda abstrakcyjna `RepositoryPort`
  = implementacja także tam, inaczej padnie `tests/test_main_offline.py`.

## Migracje bazy

- Pliki: `supabase/migrations/NNN_nazwa.sql`, numer zero-paddowany do 3 cyfr.
  Ta lokalizacja i konwencja nazw NIE są dowolne — `supabase db push` czyta
  wyłącznie `supabase/migrations/` i parsuje nazwy regexem `^([0-9]+)_(.*)\.sql$`.
  Plik spoza wzorca jest **po cichu POMIJANY** (ostrzeżenie na stderr, nie błąd).
- Zero-padding jest wymagany: CLI aplikuje pliki w kolejności leksykograficznej,
  więc bez niego `10_x.sql` poszłoby PRZED `2_x.sql`.
- Pierwsza migracja nie może nazywać się `<14 cyfr>_init.sql` — CLI pomija taki
  plik dla wstecznej kompatybilności.
- Każda nowa migracja = wpis w `MIGRATION_FILES` + asercja w
  `tests/infrastructure/test_migrations.py` (testy aplikują komplet na prawdziwym
  kontenerze pgvector; osobny test pilnuje, żeby lista nie rozjechała się z katalogiem).
- Aplikacja: ręczny workflow „🗄️ DB Migrate", nigdy z crona Fast Loopa.
- Uprawnienia (od 038): nowa tabela = `ENABLE ROW LEVEL SECURITY` (bez polityk);
  nowa funkcja = `REVOKE EXECUTE ... FROM PUBLIC` i `GRANT EXECUTE ... TO service_role`
  w bloku `DO` z guardem `pg_roles`. Test emulacji ról w `test_migrations.py` pada,
  gdy któregoś brakuje; szczegóły w `docs/data-and-access.md`.
  RLS bez polityk to zamierzony deny-all: tabele czyta i pisze wyłącznie serwer (`service_role`),
  żadna rola klienta nie ma dozwolonej operacji, więc żadna polityka nie jest potrzebna.
- Funkcja w `public` ma stały `search_path = public, extensions, pg_catalog` (070, 084, 085);
  migracja z `CREATE OR REPLACE` istniejącej funkcji powtarza `SET search_path`, bo zastąpienie
  go kasuje (082 zgubiła go przy `persona_vote_outcomes`).
- Flaga zależna od migracji ma wpis w `FLAG_REQUIRED_MIGRATION`
  (`src/domain/feature_requirements.py`); Fast Loop, Slow Loop i watch wyłączają na czas
  przebiegu flagi, których migracji baza jeszcze nie ma (`schema_version()`, migracja 071).
  Mapę z kolumną Migration tabeli flag w `docs/configuration.md` pilnuje
  `tests/test_feature_requirements_wiring.py`. Nowa migracja = też wiersz w
  `MIGRATION_PROBES` w `scripts/prod-state-check.sh` (`tests/test_prod_state_probes.py`).
- Nowa tabela albo widok = wiersz w tabeli Relations w `docs/data-and-access.md`
  (`tests/test_data_and_access_relations.py`, DOC-37, bez Dockera). Runbook odtworzenia kopii
  dowodów (`docs/running-locally.md`) wykonuje test kontenerowy `TestEvidenceRestoreDrill`
  (NIEZ-48) — zmiana kroków runbooka = zmiana testu.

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

## Konfiguracja: `config.toml` vs `.env` (DOC-30)

- **Konfiguracja niewrażliwa** (symbole, progi, flagi, modele, budżety, harmonogramy
  eksperymentów) żyje w commitowanym `config.toml` — jedyne źródło prawdy, wersjonowane
  i walidowane przez `Settings` (klucz spoza `Settings` = błąd startu). Nie dopisuj jej do
  `.env` ani do YAML-a workflowów.
- **`.env` i `.env.example`** zawierają wyłącznie sekrety (klucze API, tokeny, URL-e baz,
  adresy odbiorców) oraz przełączniki środowiska `DB_WRITES_ENABLED` i
  `PAID_CALLS_ENABLED`. W `.env.example` sekrety mają tylko placeholdery (`sk-...`,
  `re_...`, `https://twoj-projekt.supabase.co`, `you@example.com`); nowy sekret w `.env`
  = ten sam klucz z placeholderem w `.env.example` w tym samym kroku.
- **Flagi wygasają** (`*_enabled`, poza `DB_WRITES_ENABLED` i `PAID_CALLS_ENABLED`): flaga
  włączona od 30 dni, z zastosowaną migracją, jest wciągana w kod (inline); flaga wyłączona od
  90 dni jest wycofywana albo dostaje datowaną decyzję w `docs/decisions.md` z datą „Review by”.
  Nowa flaga niczego nie obniża i mieści się w `FLAG_BASELINE`
  (`tests/test_quality_gate_sync.py`) tylko przez wycofanie innej; procedura jest w
  `.maister/docs/standards/global/project-rules.md` („Flags Retire on a Clock”).
- Sygnał, że robisz to dobrze: `.env` i `.env.example` mają ten sam zestaw kluczy,
  a różnią się wyłącznie wartościami sekretów.

## Dziennik decyzji (DOC-40)

- Pozycja roadmapy ma numer `R-N`, definiowany wyłącznie w `docs/decisions.md`. W kodzie,
  `config.toml` i docs nie pisz „roadmap #N”; `tests/test_decision_log.py` pilnuje, że każde
  `R-N` ma wiersz.
- Komentarz ani docstring w `src/`, `main_*.py` i `tests/` nie niesie gołego „#N” (DOC-53,
  DOC-55): pozycja roadmapy to `R-N`, znalezisko audytu z 2026-10-15 — jego identyfikator z
  audytu (`G-N`, zapisywany jak `G03`), a odwołanie spoza obu spisów (np. znalezisko pierwszego
  audytu z czerwca 2026) opisujesz słowami. Numer, który nie jest odwołaniem (kolor, przykład
  dawnej numeracji), trafia do `NOT_A_REFERENCE` z powodem. Pilnują
  `tests/test_docs_consistency.py::test_no_bare_hash_reference_in_src_comments` i
  `::test_no_bare_hash_reference_in_entrypoints_and_tests`.
- Nowa decyzja architektoniczna = wpis `D-N` w `docs/decisions.md` (data, status, hashe
  commitów, strażnicy). Nowy incydent = wiersz w `docs/engineering-log.md` (incydent → reguła →
  test).
- Uzasadnienie flagi (dlaczego, historia) = wpis w sekcji `Flag rationale` w
  `docs/decisions.md` z kotwicą `<a id="flag-…"></a>`; `docs/configuration.md` trzyma tylko
  zwięzły opis (co robi, kiedy włączyć, czego wymaga) i link `decisions.md#flag-…`
  (`tests/test_flag_rationale.py`, DOC-19).

## Język

- Komentarze w kodzie i treść raportu mailowego: **polski**.
- `README.md` i `SECURITY.md`: **angielski**.
- Identyfikatory (klasy, funkcje, zmienne): angielski.

## Lokalne koncepcje

- Propozycje nowych funkcji, plany, audyty i notatki badawcze trzymaj w lokalnym
  `docs/concepts/`, wykluczonym z Gita. Utrzymywana dokumentacja techniczna i przyjęte
  decyzje architektoniczne zostają śledzone w pozostałej części `docs/`.
