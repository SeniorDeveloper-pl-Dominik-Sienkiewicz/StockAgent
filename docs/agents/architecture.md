# Architektura — zasady szczegółowe

Część zasad z [CONTEXT.md](../../CONTEXT.md), czytana przed zmianą w tym obszarze.

## Entry-pointy

- **`main_agent.py` / `main_trainer.py` / `main_watch.py` / `main_deadman.py` / `main_tools.py` / `main_scorecard.py` / `main_bot.py` / `main_backtest.py`** — DI Container.
  Jedyne miejsce, gdzie konkretne adaptery są łączone z use case'ami. `main_watch.py` (R-11)
  i `main_deadman.py` (NIEZ-11) reużywają fabryk z `main_agent` i NIE WOŁAJĄ żadnego
  płatnego portu ani `save_price_snapshot`; watch zapisuje do bazy wyłącznie stemple swoich
  alarmów (`shock_alerts`, `price_level_alerts`, `prediction_logs.invalidation_alerted_at`),
  stawiane dopiero po pushu, który zwrócił `SENT` (`application/watch_delivery.py`), i jeden
  wiersz `cycle_runs` z `loop='watch'` na przebieg za `cycle_runs_enabled` (ślad dla deadmana,
  D-19). Każda pętla pinguje własny heartbeat (`HEARTBEAT_URL_FAST` / `_SLOW` / `_WATCH`).
  `main_scorecard.py` (WIA-52) tylko czyta bazę i zapisuje pliki strony (scorecard,
  `scorecard.json`, strona statusu NIEZ-33) — bez płatnych portów i bez zapisu do bazy.
  `main_bot.py` (MAIL-48) reużywa fabryk z `main_agent`, nie woła żadnego płatnego portu ani
  `save_price_snapshot`; zapisuje do bazy wyłącznie offset `bot_state` i wyciszenia
  `symbol_mutes`, odpowiada tylko czatowi `TELEGRAM_CHAT_ID` i nie pinguje heartbeatu.
  Każde narzędzie jednorazowe to podkomenda `main_tools.py`, które jako jedyne składa dla niego
  `Settings` i adaptery, a `src/tools/` trzyma wyłącznie czyste funkcje — osobny `main_<x>.py`
  dostaje tylko entry-point z własnym workflow (ARCH-39, bez wyjątków).
  `main_watch.py` i `main_deadman.py` importują `main_agent` leniwie, a `main_agent.py` nie
  ładuje XGBoost na poziomie modułu: `XGBoostAdapter` i `load_challenger` importują fabryki
  (`build_agent_graph_deps`, `build_shadow_setup`), więc `import main_watch, main_agent` nie
  wciąga `xgboost` (`test_watch_import_does_not_load_xgboost`). Rozmiar entry-pointów pilnuje
  zapadka `MAIN_AGENT_MAX_LINES` / `MAIN_WATCH_MAX_LINES` w `tests/test_architecture.py`:
  nowa logika trafia do `src/application/`, nie do `main_*.py`, a zapadki się nie podnosi.

## Graf, raport i use case'y

Podłączenie portu do Fast Loopa = **jedno pole** w `AgentGraphDeps`
(`application/agent_graph.py`). Ten sam obiekt biorą `create_agent_graph`
i `AnalyzeMarketUseCase`, więc nie ma już trzech list argumentów do zsynchronizowania.
Węzeł grafu zwraca `AgentState`; nowy klucz stanu = pole w `AgentState`. LangGraph po
cichu gubi klucz spoza schematu — pilnują tego mypy i
`test_node_outputs_use_only_declared_state_keys` (ARCH-10).
Repozytorium Fast Loopa to wąski `PredictionStorePort` (Protocol w `ports.py`, ARCH-32) z
metodami wołanymi przez graf i `AnalyzeMarketUseCase`. Nowe wywołanie repozytorium w grafie =
metoda dopisana do Protocolu z sygnaturą identyczną z `RepositoryPort`
(`tests/application/test_prediction_store_port.py`). `LLMAdvisoryCouncil` to orkiestracja w
`src/application/council_service.py` (ARCH-19).

Analogicznie nowa sekcja maila = nowy moduł `src/application/report_<nazwa>.py`
(renderery HTML i tekstu + obiekt `ReportSection`), jeden wpis w `REPORT_SECTIONS`
(`application/reporting/registry.py`, kolejność maila) i jedno pole w `ReportContext`
(`application/report_builder.py`), które sekcja deklaruje w `context_fields`. Pole
czytane przez wspólne wejście sekcji (`SectionInput`) albo przez kilka sekcji trafia do
`SHARED_CONTEXT_FIELDS`; `tests/application/test_report_registry.py` pilnuje, że każde
pole ma dokładnie jednego konsumenta (ARCH-12). Nowa sekcja dopisuje też swój klucz do
`MAIL_ORDER` (ten sam plik testów) i wiersz z kolumną `Key` w tabeli sekcji
`docs/report-email.md` (`tests/test_docs_contract.py`). Kolory tekstu biorą się z `PALETTE`
(`report_formatting.py`) — `tests/application/test_report_a11y.py` liczy kontrast AA każdego
tekstu na jego tle. „Portfel” w nazwach sekcji to realne pozycje (`💼 Twój portfel`), liczby
z równych wag to „watchlista”; etykiety rekomendacji i prefiks tematu są w
`src/domain/polish_labels.py`. Pole z odczytów repozytorium wypełnia
`ReportAssembler.assemble` (`application/use_cases/assemble_report.py`) przez
`dataclasses.replace`; pole z adaptera (np. portfel właściciela) dokłada
`main_agent._report_inputs`. Zwarty mail cichego dnia (MAIL-35) = `COMPACT_REPORT_SECTIONS`;
stopka ze źródłami danych i warunkami jest w każdej postaci maila. `llm_budget_breach` jest w
`SHARED_CONTEXT_FIELDS` — czytają je banner limitów, sekcja kosztu i notka budżetu (FIN-36).
Błąd symbolu w mailu (MAIL-32): `SymbolResult.error_category` (`ErrorCategory`,
`application/errors.py`) i `error_provider` (`infrastructure/error_provider.provider_of`, hook
`error_provider` w `RunFastLoopCycle`); `error_message` jest tylko do logów. Nowy adapter
dostawcy = wpis w `PROVIDER_BY_MODULE`.

`main_agent.py` zostaje DI rootem Fast Loopa: mapuje `Settings` na opcje use case'ów
(`ReportFlags`, `CycleOptions`, `PublicScorecardOptions`), buduje adaptery i kanały
wysyłki i wstrzykuje hooki świata (`time.sleep`, `redact_secrets`, `symbol_context`).
Logika cyklu i raportu żyje w `src/application/use_cases/`: `run_cycle.py`
(`RunFastLoopCycle` — przebieg symboli z jednym `CycleOptions`), `assemble_report.py`
(`ReportAssembler` — zna tylko `RepositoryPort` i `ReportFlags`, nigdy `Settings`; okno
track recordu czyta raz na dispatch `TrackRecordReads`), `publish_public_scorecard.py` (strona
i `scorecard.json`, WIA-81), `publish_status_page.py` (strona statusu i `badge.json` z
`cycle_runs`, NIEZ-33) i `reveal_attestations.py` (`reconcile` na starcie runu stempluje
`revealed_at` tylko revealom obecnym w checkoucie `attestation-log`, `run` po raporcie tylko
publikuje — WIA-15); wszystkie wyłącznie na portach. Commitmenty cyklu zbiera
`CycleCommitmentCollector` (`application/attestation_cycle.py`), a `main_agent` po przebiegu
symboli publikuje jedną linię rootu Merkle'a na cykl (WIA-60). `main_agent.deliver_report`
(composition, bo kanały buduje z `Settings`) składa i rozsyła raport i zwraca
`DeliveryOutcome` (`application/report_delivery.py`) ze statusem każdego kanału
(ARCH-02, ARCH-06, ARCH-07, ARCH-08).

## Błędy portów

- **Błędy portów**: taksonomia `src/application/errors.py` (ARCH-33) — `PortError` →
  `ProviderUnavailable`, `QuotaExhausted`, `MalformedPayload`, `NotFound`. Adapter
  tłumaczy wyjątek dostawcy przez `as_port_error`, zachowując typ dostawcy. Nowy kod
  łapie klasy taksonomii, nie `except Exception` — `tests/test_exception_ratchet.py`
  pilnuje, żeby szerokich handlerów nie przybywało (obniżaj baseline, gdy któryś
  znika). Sesje z `build_session()` mają circuit breaker per host na czas procesu
  (NIEZ-31). Adapter HTTP woła `translated_get`, `raise_for_status_translated` i
  `json_payload` z `_http.py`, adapter SDK LLM — `as_port_error(exc, sdk_error_kind(exc))`;
  każda publiczna metoda `SupabaseRepository` tłumaczy `APIError` i błędy httpx dekoratorem
  klasy `_translates_public_methods`. Pętla ponowień i alert kwot adapterów LLM to
  `llm/_retry.py` (`call_with_retry`, `RetryPolicy`) i `llm/_quota.py` (`QuotaEmitter`,
  ARCH-29). Sesja `build_session()` daje żądaniu bez `timeout=` 30 s (TEST-31).

## Jednostki zmian względnych (ARCH-04)

- `Ratio` = ułamek (0.025 = 2,5%), `Percent` = procent (2.5 = 2,5%) — NewType nad
  `Decimal` w `src/domain/value_objects.py`. Sufiks `_pct` oznacza procent (`Percent`);
  ułamek nosi typ `Ratio` i w nowym kodzie nazwę bez `_pct` (np. `fraction`, `delta`).
- Ułamek zmienia się w procent wyłącznie przez `to_percent` — NewType nie chroni
  arytmetyki (`Ratio * 100` to goły `Decimal`). Ręczne `* 100` tylko w formaterach
  prezentacji (`report_formatting.pct`, `format_pct_pl`).
- Stan grafu (`AgentState.delta`, `drift`) i `PriceDelta.fraction` to ułamki; procent do
  prezentacji daje `PriceDelta.percent` (alias `percentage` usunięty, ARCH-14).
- Pole z ułamkiem nosi typ `Ratio` i nazwę `*_ratio` (np. `actual_change_ratio`,
  `return_ratio`, `change_ratio`, `eur_pln_30d_change_ratio`); progi alertów to
  `elevated_threshold` / `critical_threshold` typu `Ratio`. Sufiks `_pct` zostaje tylko przy
  prawdziwym procencie (`price_delta_pct`, `min_pct` / `max_pct`, `improvement_pct`,
  `hit_rate_pct`) i w kontraktach poza kodem: klucze JSON narzędzia LLM `get_macro`
  (`eur_pln_30d_change_pct`, `usd_pln_30d_change_pct`) niosą ułamek, ale ich zmiana to
  zmiana przepisu predykcji (tylko za flagą).

## Znane kompromisy

- `agent_graph.py` nie ma `# type: ignore`: każdy węzeł, także `fetch_fundamentals`,
  rejestrujemy lambdą (`lambda s: node(s)`). Goła funkcja węzła w `workflow.add_node` daje
  błąd arg-type stubów LangGraph 1.x (`_Node[Never]`) (ARCH-20).
