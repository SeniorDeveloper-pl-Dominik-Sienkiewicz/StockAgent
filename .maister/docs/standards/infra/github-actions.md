## GitHub Actions

### Pin Actions and Tools Exactly
Every `uses:` names a full 40-character commit SHA followed by a `# vX.Y.Z` comment. `setup-uv` pins one uv version in every workflow, bumped everywhere in one commit together with the number quoted in `docs/running-locally.md`; tools run through `uvx` carry an exact version, and the Supabase CLI a concrete one, never `latest`.

### Least Privilege and Hard Limits
Every workflow declares top-level `permissions: contents: read`; a write scope (`contents`, `pages`, `id-token`) goes only on the one job that needs it. Every job sets `timeout-minutes`; every checkout declares `persist-credentials`, false unless the job pushes; a workflow with a cron or a database write has a `concurrency` group, and a job that calls a paid API never sets `cancel-in-progress: true`. `tests/test_workflow_policy.py` checks these.

### Lint Workflows and Scripts
The `lint-infra` job runs actionlint (with shellcheck over `run:` blocks), zizmor over `.github/workflows` and shellcheck over `scripts/*.sh`. A warning is fixed, not silenced.

### Only Secrets in the Environment
A production job's environment carries only `${{ secrets.* }}` values and the `DB_WRITES_ENABLED` / `PAID_CALLS_ENABLED` switches; non-secret configuration comes from `config.toml`, never from repository variables. Each secret is mapped into the step that uses it, free jobs get placeholders instead of paid keys, a comma-separated secret is masked key by key (`scripts/mask-csv-secret.sh`) before any Python step, and the DDL-capable database URL lives only in the `production-db` environment.

### Harden the Runner of Secret-Bearing Jobs
A job that receives API keys starts with `step-security/harden-runner` in `egress-policy: audit` mode, which inventories outbound traffic and never blocks it.
