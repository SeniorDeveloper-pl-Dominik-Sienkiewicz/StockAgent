## Python Style

### Module Files and Private Helpers
Modules are snake_case; entry points are `main_<job>.py` at the repository root; a helper module shared only inside one package starts with an underscore (`src/infrastructure/adapters/_http.py`).

### Class and Function Names
Classes are PascalCase, module-private ones `_PascalCase`; functions and methods are snake_case.

### Absolute Imports
Project modules are imported absolutely through the `src` package (`from src.application.errors import NotFound`); relative imports are not used.

### Postponed Annotations
Every module, in source and in tests, starts after its docstring with `from __future__ import annotations`.

### Annotated Signatures
Every function and method declares its return type, test functions included (`-> None`).

### Modern Typing Syntax
Write `X | None` and builtin generics (`list[str]`, `dict[str, int]`, `tuple[...]`); take `Callable`, `Sequence`, `Mapping` and `Iterable` from `collections.abc`. `Optional`, `Union` and the `typing` collection aliases are not used.

### Frozen Dataclasses
Value objects, options and results are `@dataclass(frozen=True)` or a `NamedTuple`; a changed copy is made with `dataclasses.replace`, never by mutation.

### Time Is UTC and Injected
Take the current time from an injected `clock` or `now` parameter, or as `datetime.now(UTC)`; never `datetime.now()` without a zone or `datetime.utcnow()`.

### Module Logger, Lazy Arguments
A module that logs declares `logger = logging.getLogger(__name__)` and passes arguments separately, never as an f-string message:

```python
logger.warning("FRED fetch failed for series %s", series_id, exc_info=True)
```

### Operator Text in English
Log and exception messages are English; text the mail reader sees is Polish. When an error needs both, keep a separate English log message.

### Specific Exception Bases
A custom exception subclasses a class of the port-error taxonomy in `src/application/errors.py` or a specific builtin (`ValueError`, `LookupError`), keeping the builtin as a second base when callers already catch it; a translated provider error is re-raised `from None`.

### Provider Numbers via Decimal(str())
A number from a provider payload becomes `Decimal(str(value))`, never `Decimal(value)` of a float, so float noise never enters a price; a price is wrapped in the `Money` value object.

### supabase Is a Third-Party Import
isort treats the `supabase` package as third-party (`known-third-party` in `pyproject.toml`), because the root `supabase/` migrations folder would otherwise make it first-party; its import goes in the third-party block.
