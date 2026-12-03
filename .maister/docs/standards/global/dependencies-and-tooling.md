## Dependencies and Tooling

### Tested Lower Bounds, Deliberate SDK Majors
A direct dependency's lower bound is the oldest version the manual `lowest-direct` CI job installs and tests; when that job goes red, the bound is raised. The LLM SDKs (`anthropic`, `openai`) and `langgraph` stay below their next major, Dependabot ignores the SDK majors, and a new major is a deliberate adapter migration that checks the arguments each adapter sends against the installed SDK.

### New Releases Wait Two Weeks
Dependabot opens one grouped pull request per ecosystem (`uv`, GitHub Actions) each week, with a 14-day cooldown and the commit prefixes `build` and `ci`. An exact pin added by hand (a test library, a `uvx` tool) uses a release that has been public for at least two weeks, and is raised deliberately.

### One Python Minor
The project declares exactly Python 3.14 (`requires-python = ">=3.14,<3.15"`), and ruff, mypy, Sonar and every `setup-python` step target it. Moving to a new minor changes the bound, the lock and CI together in one change.

### Every Entry Point in the Quality Tools
A new `main_*.py` is added to the mypy `files` list in `pyproject.toml`, to `sonar.sources` in `sonar-project.properties` and to the `--cov` list of the SonarCloud job in `.github/workflows/ci.yml`.

### Lockfile Vulnerability Audit
`.github/workflows/dependency_audit.yml` scans `uv.lock` with osv-scanner on every push to `main` that changes the lock and once a week; the scanner binary is pinned and checked against its SHA-256 before use, and a finding turns the job red.

### Persona Files Validated Before Commit
A change to `data/council_personas/*.json` or `*.toml` runs `uv run python -m src.tools.validate_personas` in the pre-commit hook, which catches missing fields, malformed JSON and duplicate names.
