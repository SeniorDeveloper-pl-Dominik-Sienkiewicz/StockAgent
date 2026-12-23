# System Architecture

## Overview
StockAgent is a set of scheduled batch jobs over one shared Python codebase. Each job is a composition root (`main_*.py`) that wires adapters to use cases, runs once and exits; the jobs share state through Supabase and a GitHub Release. The binding rules of the architecture are in [`CONTEXT.md`](../../../CONTEXT.md#architektura--hexagonal--ddd) (Polish); the README has the diagrams ([Architecture](../../../README.md#architecture)). This page is a map, not a second copy of those rules (DOC-29).

## Architecture Pattern
**Pattern**: Hexagonal (ports and adapters) with DDD, as a batch pipeline.

Dependencies point one way — `domain ← application ← infrastructure` — and `tests/test_architecture.py` parses every import and fails when the domain reaches beyond the standard library or the application reaches into the infrastructure. A new external integration is a port in `src/application/ports.py` plus an adapter in `src/infrastructure/`.

## System Structure

### Domain
- **Location**: `src/domain/`
- **Purpose**: pure business rules — the volatility gate (`Asset.evaluate_volatility`), budgets and FinOps, regime, sizing and risk math, the paper ledger hash chain, walk-forward fold design, exit policy. Standard library only.
- **Key Files**: `value_objects.py` (`Ratio`, `Percent`), `finops.py`, `backtest.py`, `paper_ledger.py`, `exit_policy.py`, `feature_requirements.py`

### Application
- **Location**: `src/application/`
- **Purpose**: ports, use cases, the LangGraph graph, prompts, the advisory council and the report builder. Knows the domain, never a concrete adapter.
- **Key Files**: `ports.py`, `agent_graph.py` (`AgentGraphDeps`, `AgentState`), `council_service.py`, `use_cases/run_cycle.py`, `use_cases/assemble_report.py`, `reporting/registry.py` (`REPORT_SECTIONS`), `errors.py` (port error taxonomy)

### Infrastructure
- **Location**: `src/infrastructure/` (`adapters/`, `llm/`)
- **Purpose**: the only place with I/O — data providers (Finnhub, Alpha Vantage, FRED, NBP, CoinGecko, EDGAR, Reddit), LLM clients with retry and failover, Supabase repository and stores, delivery (Resend, Telegram, Slack), publishers (files, Rekor), the local XGBoost model, the in-memory repository for offline mode.
- **Key Files**: `adapters/supabase_repo.py`, `adapters/_http.py`, `adapters/xgboost_local.py`, `llm/anthropic_client.py`, `llm/_retry.py`

### Composition roots
- **Location**: repository root
- **Purpose**: the only places that build `Settings` and adapters and inject them into use cases.
- **Key Files**: `main_agent.py` (Fast Loop), `main_trainer.py` (Slow Loop), `main_watch.py` (Shock Watch), `main_deadman.py`, `main_bot.py`, `main_scorecard.py`, `main_backtest.py`, `main_tools.py` (one-off subcommands over the pure functions in `src/tools/`)

## Data Flow
1. A scheduled workflow starts a job. The Fast Loop reads quotes, settles past predictions (`reflect_node`, before the gate) and checks each symbol's move against the volatility gate.
2. Only a move past the gate reaches the paid ports: news sentiment, the LLM analysis, the advisory council, embeddings — within a per-cycle call ceiling and daily and monthly USD limits.
3. The terminal node of each completed cycle saves the price snapshot that the next cycle measures from.
4. The report assembler reads the repository and the email goes out through Resend, with optional Telegram and Slack pushes.
5. The weekly Slow Loop trains the shared model on settled predictions and ships weights to the `model-latest` Release only past the walk-forward gate.

## External Integrations
Listed with interface and status in the [README Integrations table](../../../README.md#integrations): GitHub Actions and Releases, Finnhub, CoinGecko, Alpha Vantage, FRED, NBP, Anthropic, OpenAI, Supabase, Resend, Telegram, Slack; off by flag: SEC EDGAR, Reddit, Deribit, Sigstore Rekor, GitHub Pages.

## Database Schema
SQL migrations in `supabase/migrations/NNN_name.sql` (001–086, 82 files, gaps at 066–069), applied only by the manual DB Migrate workflow. Every migration is tested on a real pgvector container (`tests/infrastructure/test_migrations.py`); tables and views are listed in [`docs/data-and-access.md`](../../../docs/data-and-access.md).

## Configuration
Non-secret configuration — symbols, thresholds, flags, models, budgets — lives in the committed `config.toml`, validated by `Settings` (an unknown key fails at start). `.env` holds only secrets and the `DB_WRITES_ENABLED` and `PAID_CALLS_ENABLED` switches ([D-7](../../../docs/decisions.md), [`docs/configuration.md`](../../../docs/configuration.md)).

## Deployment Architecture
No containers or servers. Every job is a GitHub Actions workflow on `ubuntu-latest`; model weights travel through a GitHub Release, the database is a hosted Supabase project, and secrets are repository secrets (with `SUPABASE_DB_URL` in the `production-db` environment).

---
*Based on codebase analysis performed 2026-12-03*
