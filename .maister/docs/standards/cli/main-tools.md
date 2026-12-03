## main_tools Subcommands

### One Handler per Subcommand
A one-off tool is a subcommand of `main_tools.py`, registered with `subcommands.add_parser(...)` and `parser.set_defaults(handler=_run_<name>)`. The handler returns an exit code — 0 for success, 1 when a check fails, 2 for unreadable or invalid input — and writes its error lines to `sys.stderr`.
