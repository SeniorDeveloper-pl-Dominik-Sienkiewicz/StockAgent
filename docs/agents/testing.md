# Konwencje testów — zasady szczegółowe

Część zasad z [CONTEXT.md](../../CONTEXT.md), czytana przed zmianą w tym obszarze.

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
