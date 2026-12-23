## Project Rules

### Where the Rules Live
`CONTEXT.md` is the single source of this repository's working rules: architecture, quality gate, tests, FinOps, migrations, secrets, configuration and the decision log. Its table names the files under `docs/agents/` that hold the details of one area each; they are part of it, and are read before a change in that area. `CLAUDE.md` imports it and adds only Claude Code notes; `AGENTS.md` and `GEMINI.md` only refer to it. The standards under `.maister/docs/standards/` add what `CONTEXT.md` does not say and never restate it: when a standard and `CONTEXT.md` disagree, `CONTEXT.md` holds, and a new rule for every agent goes into `CONTEXT.md` or the `docs/agents/` file of its area, not here.

### Branches in Worktrees, Merged by the Owner
Work happens on a dated feature branch (`<type>/<description>-YYYY-MM-DD`, with a Conventional Commit type) in its own worktree under `.worktrees/`, never on `main`. There are no pull requests for this work: the owner merges with `scripts/merge.sh <branch> "<Conventional Commit message>"`, dry run first. The branch helpers in `scripts/` are canonical copies of shared templates and are not edited here.

### Local Runs Are Read-Only and Free by Default
`DB_WRITES_ENABLED` and `PAID_CALLS_ENABLED` default to false and are read only from the environment or `.env`, never from `config.toml`; a workflow that writes or pays sets them in the step that runs the entry point. A new `main_*.py` is classified as writing or read-only and as paying or free, and every abstract method of a guarded port is classified as a read or a write in `src/infrastructure/adapters/write_guard.py`; the wiring tests fail on an unclassified one.

### Recipe Changes Wait Behind an Off Flag
While the prediction experiments recorded in `docs/decisions.md` run, every change to how a prediction is made or settled and every new database write goes behind a new flag that is off by default, so that behaviour and the email golden snapshot stay byte-identical with the flag off. Each new `Settings` field is classified exactly once: secret, outside the recipe, or part of the recipe hash.

### Flags Retire on a Clock
The thresholds are in `docs/agents/configuration.md` (§ Konfiguracja); this is the procedure. Retire one family of flags per commit: inline the winning behaviour (or delete the losing one), remove the `Settings` field, its `config.toml` entry and its `FLAG_REQUIRED_MIGRATION` entry, lower `FLAG_BASELINE` in `tests/test_quality_gate_sync.py` in the same commit, and close the flag's entry in `docs/decisions.md` (Flag rationale, and its row in Post-experiment rollout when it has one). A flag that cannot be retired on time gets a dated decision with a "Review by" date instead; a new flag is added only in the commit that retires another.
