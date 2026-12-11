<!-- Maintained by maister — edit the source documents, not this file. -->
# Documentation Index

A map of this project's documentation: one entry per file, saying what it is for and when to open it. Open the files themselves; an entry never holds their content.

## Project documentation

### System Architecture (`project/architecture.md`)
How the scheduled jobs, the layers and the composition roots fit together and how data moves between them. Open when a change crosses a layer, adds an integration or a job, or touches configuration or deployment.

### Development Roadmap (`project/roadmap.md`)
What is open next and where each item is tracked, technical debt included. Open when choosing or scoping work, or checking whether a change is already planned.

### Technology Stack (`project/tech-stack.md`)
Which languages, frameworks, database, tooling and key dependencies the project uses and why. Open when adding or upgrading a dependency, choosing a library, or changing CI or the toolchain.

### Project Vision (`project/vision.md`)
What the project is for, who it serves, its goals and its deliberate boundaries. Open when judging whether a feature fits the project's purpose and scope.

## Standards: global

### Coding Style (`standards/global/coding-style.md`)
How new code fits the code already there. Read in full before: writing a helper or component, extracting shared logic, keeping backward compatibility, writing comments or docstrings, citing a tracker identifier in code.

### Development Conventions (`standards/global/conventions.md`)
Project hygiene that every change carries with it. Read in full before: a change that makes a document wrong, handling secrets and credentials, adding a dependency, editing or committing generated files, the run summary or public scorecard.

### Dependencies and Tooling (`standards/global/dependencies-and-tooling.md`)
How dependencies, the Python version and the quality tools are kept in step. Read in full before: dependency lower bounds, SDK major upgrades, pinning a new release, changing the Python version, adding an entry point, the lockfile audit, editing persona files.

### Error Handling (`standards/global/error-handling.md`)
How failures are caught, reported and recovered from. Read in full before: user-facing and API error messages, catching exceptions, retrying calls, releasing resources.

### Minimal Implementation (`standards/global/minimal-implementation.md`)
How much code a task should add and touch. Read in full before: adding an abstraction, adapter or option, changing code outside the task, leaving unused code or placeholders behind.

### Project Rules (`standards/global/project-rules.md`)
Where this repository's rules live and how its work is branched, merged and guarded. Read in full before: adding a rule for agents, branches and worktrees, merging, local runs that write or pay, a new entry point or guarded port method, a prediction recipe change, a new Settings field.

### Python Style (`standards/global/python-style.md`)
How Python code in this project is written. Read in full before: naming modules, classes and functions, imports and annotations, typing syntax, dataclasses, reading the current time, logging and message language, exception classes, numbers from provider payloads.

### Validation (`standards/global/validation.md`)
Where and how input is checked. Read in full before: input from requests, CLI arguments, files, messages or third-party responses, building queries or commands from data, server-side enforcement, third-party text in a prompt, LLM answers, text shown in the email.

## Standards: testing

### Test Conventions (`standards/testing/test-conventions.md`)
How tests in this project are named, patched and counted. Read in full before: naming a test, grouping tests in a class, domain tests, patching in a test, reporting test counts.

### Test Writing (`standards/testing/test-writing.md`)
How tests are written and what they cover. Read in full before: writing or changing a test, mocking dependencies, the database in tests, choosing what to test, flaky or time-dependent tests, a failing test.

## Standards: data

### Migration Conventions (`standards/data/migration-conventions.md`)
How a migration file is laid out and kept safe to re-run. Read in full before: writing a migration's header, DDL that may run twice.

### Database Queries (`standards/data/queries.md`)
How data is read and written safely and fast. Read in full before: queries over related rows, N+1 risks, filtering on new columns, transactions, query timeouts, reading an unbounded set of rows.

### Schema and Migrations (`standards/data/schema.md`)
How the database schema changes. Read in full before: writing a migration, changing an applied migration, rollbacks, renaming or dropping columns, building indexes, constraints, column types, delete behaviour.

## Standards: jobs

### Entry Points and Use Cases (`standards/jobs/entrypoints.md`)
How a job's entry point and its use case classes are shaped. Read in full before: a new entry point, logging setup, printing versus logging, a new use case class.

### Jobs and Message Handlers (`standards/jobs/reruns.md`)
How scheduled jobs, pipeline steps and message handlers behave when run again. Read in full before: writing or changing a job or handler, outside effects such as emails, date or window parameters.

### Scheduled Workflows (`standards/jobs/workflows.md`)
How scheduled and production workflows queue their database writes and report their own failure. Read in full before: a workflow that writes to the database, concurrency groups, failure alerts.

## Standards: infra

### GitHub Actions (`standards/infra/github-actions.md`)
How GitHub Actions workflows are pinned, scoped and secured. Read in full before: adding or bumping an action or tool, workflow permissions, timeouts and concurrency, linting workflows and scripts, secrets in a job's environment, jobs that receive API keys.

### Infrastructure as Code (`standards/infra/infrastructure.md`)
How infrastructure changes are scoped and shown. Read in full before: IAM actions and resources, network ingress, storage access, applying, destroying or importing infrastructure.

## Standards: cli

### main_tools Subcommands (`standards/cli/main-tools.md`)
How a one-off tool is added to `main_tools.py`. Read in full before: a new subcommand, its handler, exit codes, error output.

### Command-Line Interface (`standards/cli/output.md`)
How a command's output and prompts behave. Read in full before: writing to stdout or stderr, prompting for input, coloured output.
