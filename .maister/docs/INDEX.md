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
How new code fits the code already there. Read in full before: writing a helper or component, extracting shared logic, keeping backward compatibility, writing comments.

### Development Conventions (`standards/global/conventions.md`)
Project hygiene that every change carries with it. Read in full before: a change that makes a document wrong, handling secrets and credentials, adding a dependency, editing or committing generated files.

### Error Handling (`standards/global/error-handling.md`)
How failures are caught, reported and recovered from. Read in full before: user-facing and API error messages, catching exceptions, retrying calls, releasing resources.

### Minimal Implementation (`standards/global/minimal-implementation.md`)
How much code a task should add and touch. Read in full before: adding an abstraction or option, changing code outside the task, leaving unused code or placeholders behind.

### Validation (`standards/global/validation.md`)
Where and how input is checked. Read in full before: input from requests, CLI arguments, files, messages or third-party responses, building queries or commands from data, server-side enforcement.

## Standards: testing

### Test Writing (`standards/testing/test-writing.md`)
How tests are written and what they cover. Read in full before: writing or changing a test, mocking dependencies, choosing what to test, flaky or time-dependent tests, a failing test.

## Standards: data

### Database Queries (`standards/data/queries.md`)
How data is read and written safely and fast. Read in full before: queries over related rows, N+1 risks, filtering on new columns, transactions, query timeouts.

### Schema and Migrations (`standards/data/schema.md`)
How the database schema changes. Read in full before: writing a migration, changing an applied migration, rollbacks, renaming or dropping columns, building indexes, constraints, column types, delete behaviour.

## Standards: jobs

### Jobs and Message Handlers (`standards/jobs/reruns.md`)
How scheduled jobs, pipeline steps and message handlers behave when run again. Read in full before: writing or changing a job or handler, outside effects such as emails, date or window parameters.
