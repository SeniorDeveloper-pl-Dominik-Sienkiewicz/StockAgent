# Migracje bazy — zasady szczegółowe

Część zasad z [CONTEXT.md](../../CONTEXT.md), czytana przed zmianą w tym obszarze.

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
