## Entry Points and Use Cases

### Entry Point Shape
Each `main_*.py` defines `main(settings: Settings | None = None, ...) -> int`, configures logging first with `configure_logging("<job>", settings.secret_values())`, and ends with `if __name__ == "__main__": sys.exit(main())`. Taking `Settings` (and a clock) as arguments lets tests call `main` with a real `Settings`.

### Jobs Log, They Do Not Print
Scheduled entry points and library code report through `logging` only; console `print` output belongs to the interactive `main_tools.py` commands.

### Use Case Classes
A module in `src/application/use_cases/` holds one orchestrating class named `<Action>UseCase` that receives its ports through the constructor and exposes one `run(...)` method; the current time is passed in (`now: datetime`) rather than read inside. Example: `src/application/use_cases/monitor_output_drift.py`.
