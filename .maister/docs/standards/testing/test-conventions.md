## Test Conventions

### Behaviour-Sentence Test Names
A test function's name is a snake_case sentence naming the expected behaviour and its condition (`test_emits_alert_when_equity_delta_exceeds_double_threshold`), often grouped in a `class Test<Unit>` per function under test.

### Domain Tests Without Mocks
Tests under `tests/domain/` build real value objects and assert on returned values; they never mock or patch.

### Patch with mocker
When a test must patch, it uses the pytest-mock `mocker` fixture (and `monkeypatch` for environment variables and attributes), not `unittest.mock.patch`.

### Test Counts Come from CI Reports
Both pytest steps in CI write JUnit XML, and `main_tools.py junit-summary` renders the counts into the job summary; a commit or a document links the CI run instead of restating test counts.
