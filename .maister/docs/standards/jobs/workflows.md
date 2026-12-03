## Scheduled Workflows

### One Queue for Database Writers
Every operational workflow has its own workflow-level concurrency group. Jobs that write to Supabase (Fast Loop, Slow Loop, DB Migrate) also share the job-level group `supabase-writers` with `cancel-in-progress: false`, so their writes run one after another; the hourly shock watch stays outside that queue.

### A Failed Job Mails Its Own Failure
A scheduled or production job ends with a step `if: failure() || cancelled()` that runs `scripts/notify-failure.sh` without Python, because GitHub stays silent about a cron run that timed out or was cancelled. `tests/test_workflow_failure_alerts.py` checks it.
