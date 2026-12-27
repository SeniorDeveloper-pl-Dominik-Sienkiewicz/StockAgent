---
name: run-app
description: Run two whole StockAgent Fast Loop cycles offline on fakes and read the report email they produce, with no key, database, network or paid call. Use before handing off a change to the graph, a use case, the council, the settlement, the report email or config.toml, and when asked to run, start, try or screenshot StockAgent.
---

# Run StockAgent offline and look at the email

Green tests do not show that a cycle runs from the gate to the email. `main_tools.py offline` does: the real graph,
`RunFastLoopCycle` and `ReportAssembler`, on an in-memory repository, fixture prices and a scripted LLM. The email goes
to a file.

**Never start `main_agent.py`, `main_bot.py`, `main_deadman.py`, `main_watch.py`, `main_trainer.py`,
`main_scorecard.py` or `main_backtest.py` for this check.** They build `Settings`, which reads `.env`, and then the
real adapters: the shared Supabase database, market data providers, e-mail and push. `DB_WRITES_ENABLED=false` and
`PAID_CALLS_ENABLED=false` still read the production database, and `main_backtest.py` refreshes a view in it even then.
Of `main_tools.py`, run only the three commands below: others, such as `evaluate` and `import-positions`, connect to it.

Run every command from the root of your worktree. The empty environment (`env -i`) is a second barrier: no exported key
reaches the process.

## 1. Start

```bash
uv sync --frozen --no-dev
mktemp -d "${TMPDIR:-/tmp}/stockagent-run.XXXXXX"
```

`<run>` below is the directory printed. XGBoost needs `libomp` on macOS (see [CONTEXT.md](../../../CONTEXT.md)).

```bash
env -i PATH=/usr/bin:/bin HOME=<run> .venv/bin/python main_tools.py offline --out-dir <run>/offline
```

## 2. Smoke check

Expect exit code 0 and these lines among the output:

```text
Cykl 1 (2026-10-15 10:30 UTC): zapisane: NVDA, MSFT · pominięte: AAPL, BTC · błędy: — · rozliczone: —
  temat: StockAgent — NVDA +3,0%, rada PODZIELONA (czw 15.10 12:30)
Cykl 2 (2026-10-15 22:30 UTC): zapisane: NVDA, MSFT, BTC · pominięte: AAPL · błędy: — · rozliczone: NVDA ✓, MSFT ✗
  temat: StockAgent — BTC +5,2%, rada PODZIELONA (pt 16.10 00:30)
```

Five `data_quality issues … paid_calls_disabled` warnings are normal: news and sentiment are stubs. The output is the
same on every run, so a difference comes from your change. When it is intended, update these lines.

## 3. Look at the change

The offline scenario has no portfolio, alerts or trained model. The sample report shows those sections with fictional
data:

```bash
env -i PATH=/usr/bin:/bin HOME=<run> .venv/bin/python main_tools.py render-sample-report --out-dir <run>/sample
```

Serve both as a background task; if the port is taken, choose another and never stop a process you did not start:

```bash
.venv/bin/python -m http.server 18158 --bind 127.0.0.1 --directory <run>
```

Open `http://127.0.0.1:18158/offline/cycle-2/report-email.html` and `http://127.0.0.1:18158/sample/report-email.html` in
a browser tool and read the changed section; the `.txt` file next to each is the plain-text version of the same email.
Cycle 2 starts with „Najważniejsze w tym cyklu” (BTC, NVDA, MSFT) and shows `1/2` settled predictions. The prices and
recommendations are scripted: never present them as a market view.

After a change to `config.toml` or `src/config.py`, check that the settings load. The command builds no adapter, and the
two required values are dummies:

```bash
env -i PATH=/usr/bin:/bin HOME=<run> SUPABASE_URL=http://127.0.0.1:9 SUPABASE_KEY=dummy \
  .venv/bin/python main_tools.py cost-envelope
```

Expect the table `Estimated cost envelope of one Fast Loop cycle` and exit code 0.

## 4. Stop and clean up

Stop the background task and delete the `<run>` directory you created.

## 5. Report

Name the commit, the commands you ran, the sections you read and what you saw. This run does not cover the Supabase
adapter and migrations, the provider adapters, real model answers, e-mail delivery, the bot, the watch jobs or
training: name the ones your change touches.

If a command here no longer works, correct this file in the same change.
