# Reguły domenowe / FinOps

Część zasad z [CONTEXT.md](../../CONTEXT.md), czytana przed zmianą w tym obszarze.

- **Bramka volatility**: płatne porty (LLM, Alpha Vantage, embeddingi) **nie mogą**
  być wołane, gdy zmiana ceny < `volatility_threshold`. Logika progu żyje w domenie
  (`Asset.evaluate_volatility`) — graf jest tylko wykonawcą.
  Wyjątek (FIN-30): Slow Loop (recap tygodniowy, diagnoza zbiorcza EXP-17, spłata diagnoz
  WIA-53, sędzia diagnoz EXP-10; kalibracja pewności jest arytmetyczna i nie woła LLM,
  WIA-65) woła LLM poza bramką, ale tylko w tygodniowym budżecie
  `slow_loop_max_paid_llm_calls_per_week` (config.toml: 15). Przydział liczy domena
  (`slow_loop_paid_budget`), wywołanie ponad przydział odrzuca `BudgetedLLMPort`
  przed dostawcą, a licznikiem jest ten sam `MeteredLLMPort` + `CycleTelemetry`
  co w Fast Loopie. Prompt joba Slow Loopa żyje w module jego use case'u, nie w
  `prompts.py` — bajty modułów promptów wchodzą do `prompt_sha256` przepisu.
  Twardy limit USD doby i miesiąca UTC (FIN-25, `daily_llm_budget_usd`,
  `monthly_llm_budget_usd`) czyta `llm_calls` raz przed grafem (fail-open) i ustawia
  `AgentGraphDeps.llm_budget_spent`. Koszt tygodnia (FIN-26) liczy domena
  `summarize_weekly_cost` bez LLM i przed progiem próbki recapu; przy pominiętym recapie Slow
  Loop wysyła sam rachunek tygodnia (za `cost_ledger_enabled` i `cycle_runs_enabled`).
  Pieniądze, także koszty LLM i limity USD, to `Decimal`/`NUMERIC` (reguła globalna); obecne
  `float` w `finops.py`, `llm_budget.py` i `llm_calls.cost_usd DOUBLE PRECISION` to znany dług do
  osobnej migracji, nie wzorzec (`.maister/docs/standards/data/schema.md`).
- **Cold-start**: snapshot ceny (`price_snapshots`) zapisuje węzeł TERMINALNY każdego
  ukończonego cyklu — `save_node` albo `ignore_node` (`_persist_price_snapshot`), nie
  `check_price_node` — żeby następny cykl miał punkt odniesienia. Cykl padły w połowie
  nie zostawia snapshotu, więc retry liczy Δ od ostatniego ukończonego cyklu.
  Jedyny wyjątek (FIN-12): symbol odcięty sufitem płatnych wywołań cyklu
  (`max_paid_llm_calls_per_cycle`, węzeł `budget_exhausted`) kończy jako 'ignored'
  BEZ snapshotu ceny — inaczej następny cykl liczyłby Δ od nowej ceny i ruch ponad
  progiem zniknąłby bez analizy. Drugi wyjątek (DAT-15, za `price_outlier_guard_enabled`):
  odczyt ceny, który detektor MAD uznał za anomalię, a `pc` notowania jej nie potwierdził,
  kończy jako 'ignored' BEZ snapshotu i bez rozliczenia; stęchła referencja wyłącza strażnika.
  Wyczerpany limit USD (FIN-25) prowadzi każdy symbol za bramką do `budget_exhausted` — bez
  snapshotu, jak FIN-12. Symbol wyciszony z bota (MAIL-45, za `symbol_mutes_enabled`) nie
  idzie do grafu, a jego snapshot zapisuje `main_agent.snapshot_muted_symbols` z darmowego
  `/quote` — inaczej pierwszy cykl po wyciszeniu liczyłby Δ od ceny sprzed tygodni.
- **Self-Reflection**: `reflect_node` działa PRZED bramką volatility — ocena
  przeszłej predykcji jest niezależna od tego, czy bieżący cykl robi nową prognozę.
  Po podejrzanym splicie (DAT-23, za `split_detection_enabled`) reflect rozlicza ceną
  w jednostkach predykcji (`to_pre_split_price`), a bramka liczy ruch od skorygowanej referencji.
- **Resilience**: pojedynczy błąd per-symbol nie wywala cyklu. Entry-pointy per symbol
  (`main_agent`, `main_trainer`, `main_watch`, `main_backtest`) zwracają exit 1 tylko gdy
  **wszystkie** symbole padły (`src/domain/exit_policy.run_exit_code`, NIEZ-38); częściowa
  porażka to exit 0 i WARNING `PARTIAL_FAILURE_LOG`, w Slow Loopie także sam padnięty
  model wspólny (z alertem CRITICAL `source` „Model” w `quota_alerts` i pushem, D-19). Niedostarczenie raportu (mail
  Fast Loopa albo recap Slow Loopa, który padł, albo `NullNotifier` przy
  `notifications_enabled = true`) też zostawia exit 0,
  ale nie jest ciche: `flag_undelivered_report` (`main_agent.py`) drukuje adnotację
  `::error title=StockAgent::Raport nie został dostarczony` i zapisuje alert CRITICAL
  (`source` „Raport”) w `quota_alerts` (NIEZ-12), a heartbeat pinguje `/fail`
  (`LoopOutcome`, D-19). Deadman z `NullNotifier` przy włączonym mailu kończy exit 1.
- **Paper ledger (WIA-59)**: `paper_trades` jest append-only — save otwiera pozycję, reflect
  zamyka ją raz (`SETTLED` albo `STALE_QUOTE`, strona i cena wejścia z wpisu ledgera
  `get_open_paper_trade`); pozycję wygasłej predykcji (WIA-49) zamyka po pętli symboli
  `CloseExpiredPaperTradesUseCase` jako `EXPIRED` po cenie wejścia z PnL 0 (D-22, migracja 086),
  poza krzywą. `row_hash = sha256(canonicalize(wejście) + prev_hash)` liczy domena
  (`paper_ledger.py`); baza pilnuje liniowości i jednorazowego zamknięcia. Zmiana
  kanonizacji wpisu = nowa `LEDGER_VERSION`. Błąd zapisu ledgera tylko loguje (`PortError`).
- **Champion/challenger (ML-33)**: prognoza challengera (`ml_challengers`, wagi z Release
  `model-latest`) trafia wyłącznie do `shadow_predictions` i nie może zmienić ceny, promptu,
  rady ani rekordu predykcji. Regułę promocji ma domena (`should_promote`), Slow Loop tylko
  raportuje werdykt — podmiana serwowanych wag należy do właściciela.
- **Trening ML**: jedyną regułą, które wiersze trenują fold walk-forward, jest
  `purge_training_indices` (`domain/backtest.py`, ML-26). Każdy trening niesie
  `TrainingProvenance` (odcisk zbioru, parametry z jawnym `random_state`, wersja XGBoost, SHA
  kodu), zapis wag pisze sidecar `.json`, a `main_tools.py reproduce-training` sprawdza
  odtworzenie (ML-22). Granice foldów i ich wiersze treningu projektuje domena
  (`walk_forward_folds`, `expanding_window_bounds`, ARCH-27); `MLPredictionPort.train` i
  `walk_forward_report` przyjmują gotowe `folds` oraz wiersze cech bez DataFrame (ML-55), a
  `BacktestUseCase` liczy foldy sam.
- **Track Record (WIA-82, WIA-68)**: wiersz reguły referencyjnej to wyłącznie agregat
  `get_reference_outcomes` w prywatnym mailu; scorecard publiczny jest bez niego do zgody
  Finnhub i CoinGecko. PSR/DSR od 30 okresów krzywej, n_trials = `count_recipe_versions` za
  `recipe_version_enabled`.
- **Shadow mode wariantu promptu/modelu (EXP-26)**: wariant (`shadow_prompt_variant`, flaga
  `shadow_prompt_variant_enabled`, migracja 083) wołany tylko dla stałej podpróbki
  (`in_shadow_sample`) za bramką; wynik wyłącznie do `shadow_predictions`
  (`save_shadow_trend_prediction`). Wywołanie liczy się pod `shadow_llm` (poza
  `PAID_LLM_SOURCES`) i idzie tylko w luzie sufitu cyklu (`shadow_call_allowed`,
  `CycleTelemetry.reserve_paid_call`), twardo ≤ 5 na cykl — nigdy nie tnie symbolu produkcji.
  Znaczniki wyniku `LLMPort.analyze` (`LLM_ROUTED_MODEL_KEY`, `LLM_ESCALATION_FAILED_KEY` i
  tożsamość dostawcy) zdejmuje graf przed normalizacją; routing daje `model_used` w kwicie v2
  i flagę jakości `escalation_failed`, a eskalacja frontiera liczy się pod `llm` (FIN-21).
- **Rundy rady (ML-40)**: `council_votes.round` (082) — 1 = niezależny głos, 2 = rewizja
  debaty; trafność person (RPC i odczyty z Pythona od 082) liczy rundę 1.
- **Persony publicznie (MAIL-38)**: nazwiska tylko w mailu, publiczne wyjścia biorą archetyp z
  `data/council_personas/archetypes.toml` (poza hashem przepisu); strażnik
  `tests/test_public_persona_guard.py`.
- **Sędzia diagnoz (EXP-10)**: `diagnosis_judge_enabled` sam tylko ocenia (tryb cienia,
  `diagnosis_judge_score`); odrzucenie (`rejected_diagnosis` i placeholder) wymaga
  `diagnosis_judge_rejects_enabled`, które właściciel włącza po kalibracji na 20 własnych ocenach.
- **Rekor (WIA-73)**: `RekorAttestationPublisher` owija publisher pliku (jedno pole
  `attestation_publisher`); root cyklu idzie jako `hashedrekord` z SHA-256 rootu
  (`root_artifact_sha256`), wpis Rekora trafia do pola `rekor` linii ledgera, awaria daje tylko
  WARNING. `id-token: write` dostaje wyłącznie job, który podpisuje.
- **Archiwum digestów (MAIL-24)**: `DigestArchivePort` i prywatny bucket Supabase Storage
  `digests`; podpisany link (TTL 7 dni) dostaje wyłącznie mail i push właściciela (BEZ-01).
