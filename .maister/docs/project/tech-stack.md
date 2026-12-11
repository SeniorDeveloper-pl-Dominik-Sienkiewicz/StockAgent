# Technology Stack

## Overview
This document describes the technology choices for StockAgent. Versions are the locked ones from `uv.lock`; the lower bounds in `pyproject.toml` are the oldest versions the `lowest-direct` CI job installs and tests (CI-12).

## Languages

### Python (3.14)
- **Usage**: the only application language — about 71k lines across `src/` and `main_*.py`, and 384 test modules. SQL for the 82 Supabase migrations, Bash for `scripts/`, Jinja2 for the email section templates, TOML for configuration.
- **Rationale**: `requires-python = ">=3.14,<3.15"`; only the minor version CI tests is allowed, and a new Python is a deliberate change of the bound, the lock and CI together (CI-28, [D-17](../../../docs/decisions.md)).
- **Key Features Used**: strict typing with `NewType` value objects (`Ratio`, `Percent`), `Protocol` and ABC ports, dataclasses, `TypedDict` graph state.

## Frameworks

### Frontend
None. The outputs are an HTML email, Telegram and Slack messages, and an optional static GitHub Pages scorecard and status page (both off).

### Backend
- **LangGraph 1.2.22** — the Fast Loop's `StateGraph` (`src/application/agent_graph.py`). The RAG search is the project's own code on pgvector, without LangChain.
- **Pydantic 2.14.3 and pydantic-settings** — `Settings`, validated from `config.toml` and `.env`.
- **XGBoost 3.4.1, scikit-learn 1.9.1, pandas 3.1.1, NumPy 2.5.4** — the Slow Loop's shared model and its walk-forward gate.
- **Jinja2 3.1.6** — email section templates.

### Testing
- **pytest 9.2.0** with pytest-mock, pytest-cov and pytest-socket (`--disable-socket`: unit tests have no network).
- **testcontainers 4.15.0** — a real Postgres with pgvector for the migrations and a real PostgREST with JWT for the repository contract (`containers` marker).
- **Hypothesis 6.170.15** (pinned exactly) — property tests of the risk math in `tests/domain/test_*_properties.py`.
- **mutmut** — manual mutation testing (`mutation_testing.yml`).

## Database

### Supabase Postgres with pgvector
- **Type**: relational, with vector search for the RAG analogues.
- **ORM/Client**: `supabase` 2.34.1 and `postgrest` 2.34.1 over PostgREST, through `build_supabase_client` (15 s limit). No ORM; the schema is the SQL migrations in `supabase/migrations/`.
- **Rationale**: one hosted store for the predictions, the council votes, the snapshots, the paper ledger and the embeddings. The project is on the Free plan, which pauses after 7 days without activity.
- **Also written**: a private Supabase Storage bucket `digests` (the email archive), the GitHub Release `model-latest` (model weights) and GitHub Actions artifacts.

## Build Tools & Package Management
- **uv** — every command runs through `uv run`; CI pins uv and syncs with `--locked` / `--frozen`. Dependencies change only with `uv add`, committing `pyproject.toml` and `uv.lock` together.
- **hatchling** — build backend.

## Infrastructure

### Containerization
None for deployment. Docker is used only by the container tests.

### CI/CD
GitHub Actions, with actions pinned to commit SHAs: `ci.yml` (quality gate, container tests, `lint-infra` with actionlint, zizmor and shellcheck, SonarCloud, `lowest-direct`), `dependency_audit.yml` (osv-scanner), `integration_smoke.yml` (live APIs), `db_migrate.yml` (manual, `production-db` environment).

### Hosting
The jobs themselves run as scheduled GitHub Actions workflows: `fast_loop_12h.yml` (weekdays 05:30 UTC), `shock_watch_hourly.yml`, `slow_loop_weekly.yml` (Sunday 03:00 UTC), `deadman_daily.yml` and `bot_poll.yml` (every 15 minutes; exits while the bot is off). There is no long-running server.

## Development Tools

### Linting & Formatting
ruff 0.17.5 (`ruff check`, `ruff format --check`, RUF100), pre-commit hooks (ruff, `uv lock --check`, gitleaks, check-toml, check-yaml, persona validation).

### Type Checking
mypy 2.4.1 in strict mode with the `pydantic.mypy` plugin, over `src/`, `main_*.py` and all of `tests/`; `ignore-without-code`, and ratchets on `# type: ignore[...]` and `cast(Any, …)`.

## Key Dependencies
- `anthropic` 1.17.0 (<2) — the main analysis (`llm_provider = "anthropic"`, Claude Sonnet 4.6)
- `openai` 3.51.0 (<4) — the advisory council (`gpt-5-mini`), embeddings and failover
- `httpx`, `requests` — HTTP adapters through `_http.build_session()` (per-host circuit breaker, 30 s default timeout)
- `cryptography` — keyless signing of cycle roots for Sigstore Rekor (off)

## Version Management
Exact versions in `uv.lock`; Dependabot opens grouped updates for `uv` and GitHub Actions. The LLM SDKs move one major at a time ([D-15](../../../docs/decisions.md)).

---
*Last Updated*: 2026-12-03
*Auto-detected*: every entry, from `pyproject.toml`, `uv.lock`, `config.toml`, the workflows and the README; nothing user-provided.
