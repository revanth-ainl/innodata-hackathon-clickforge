# Mutually exclusive options via `Option(mutually_exclusive=...)`

Many CLIs have options that make no sense together, such as `--json` and `--yaml`, or `--quiet` and `--verbose`. Today each project writes its own callback or post-parse check, usually with inconsistent error messages and usually triggered by default values by mistake. This feature adds a declarative `mutually_exclusive` keyword to `click.Option`. Click then rejects an invocation where the user explicitly supplies two conflicting parameters, and reports it through a dedicated `UsageError` subclass.

## Public API

### `click.Option(..., mutually_exclusive=None)`

- New keyword-only parameter on `click.core.Option.__init__`: `mutually_exclusive: collections.abc.Sequence[str] | None = None`.
- `@click.option(...)` forwards it like every other `Option` keyword.
- Each entry is the Python identifier of another parameter of the same command, meaning the parameter's `name` (for example `"yaml"` for `--yaml`, `"dry_run"` for `--dry-run`). Entries are not option strings like `"--yaml"`.
- The value is stored on the instance as `Option.mutually_exclusive`, a `tuple[str, ...]`.
  - It keeps the given order, with duplicates removed and the first occurrence kept.
  - When the keyword is omitted or `None`, the attribute is the empty tuple `()`.
- If a plain `str` is passed instead of a sequence of strings, `Option.__init__` raises `TypeError` with exactly:
  `'mutually_exclusive' must be a sequence of parameter names, not a string.`

### `click.MutuallyExclusiveError`

- New exception class defined in `click/exceptions.py`.
- It is exported from the top-level package as `click.MutuallyExclusiveError`, alongside the other exceptions in `click/__init__.py`.
- It subclasses `click.UsageError`, so its exit code is `2`, it shows usage and a help hint, and so on.
- Constructor: `MutuallyExclusiveError(param: Parameter, other: Parameter, ctx: Context | None = None)`.
- Attributes:
  - `param`: the option that declared the constraint.
  - `other`: the conflicting parameter.
  - `ctx`: the context.
- Its message, which is also `str(exc)` and `exc.format_message()`, is exactly:
  `Option {param_hint} cannot be used together with {other_hint}.`
  - `{param_hint}` is `param.get_error_hint(ctx)` and `{other_hint}` is `other.get_error_hint(ctx)`.
  - Example: `Option '--json' cannot be used together with '--yaml'.`
  - The standard, unmodified error hints are used:
    - An option with several primary spellings renders as `'-j' / '--json'`.
    - A boolean flag with secondary opts lists only its primary opts. For example, `--color/--no-color` renders as `'--color'`.
    - An option with `show_envvar=True` includes its `(env var: ...)` suffix.
    - An argument renders as its metavar from `make_metavar(ctx)`. A required argument renders as, for example, `'SRC'`. An optional argument renders bracketed, for example `'[SRC]'`.

## Behavioural rules

1. **Explicit values only.** A parameter counts as "used" only if `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT` after parsing.
   - Values from `ParameterSource.DEFAULT`, `ParameterSource.DEFAULT_MAP`, or `ParameterSource.PROMPT` never count.
   - So a default, a `default_map` entry, or a prompt can never trigger a conflict.
2. **Any explicit value counts.** The check looks at the value's source, not the value itself.
   - A boolean flag set explicitly to its false side counts as used, for example `--no-color` on a `--color/--no-color` option.
   - A value from an `envvar`, or from `auto_envvar_prefix`, also counts.
   - An option passed with a value equal to its default also counts.
3. **When the check runs.** The check runs in `Command.parse_args` (and so also for `Group`):
   - after every parameter has been processed and `UNSET` values have been converted to `None`;
   - before the "Got unexpected extra argument(s)" check;
   - before any command callback is invoked.

   Errors raised while processing individual parameters therefore take precedence. These include `BadParameter`, `MissingParameter`, and eager options such as `--help` and `--version` that exit early.
4. **Resilient parsing.** The check is skipped entirely when `ctx.resilient_parsing` is `True`, for example during shell completion.
5. **Symmetry.** Declaring `mutually_exclusive=["yaml"]` on `--json` alone is enough to reject `--yaml --json` as well as `--json --yaml`. Declaring it on both sides is allowed and does not change behaviour or produce duplicate errors.
6. **Deterministic reporting.** Only one error is raised, for the first conflict found by this procedure:
   - Iterate over the command's `params` in declaration order.
   - For each `Option` with a non-empty `mutually_exclusive` that was itself used (rule 1), iterate its listed names in order.
   - The first listed name that was also used produces the error, with `param` set to the declaring option and `other` set to the named parameter.
   - The order of the options on the command line does not affect which option appears first in the message.
7. **Targets may be any parameter.** A listed name may refer to an `Option` or an `Argument` of the same command.
   - If several parameters share the name (feature-switch options), the source recorded for that name is used.
   - In that case `other` is the first parameter in `Command.params` with that name.
8. **Validation at context creation.** When a `Context` is constructed for a command (including via `Command.make_context` and direct `click.Context(cmd)`), every `Option` in `command.params` is validated. If a listed name does not match the `name` of any parameter in `command.params`, a `TypeError` is raised with exactly:
   `Option {hint} declares 'mutually_exclusive' with unknown parameter {name!r}.`
   - `{hint}` is the option's `get_error_hint(None)`.
   - Example: `Option '--json' declares 'mutually_exclusive' with unknown parameter 'yml'.`

   If a listed name equals the declaring option's own name, a `TypeError` is raised with exactly:
   `Option {hint} cannot be mutually exclusive with itself.`

   These are programming errors. They are raised as `TypeError`, never converted into a `UsageError`, and not caught by standalone mode.
9. **Scope.** Constraints apply only within a single command's context.
   - A group's options are checked when the group's context is parsed.
   - A subcommand's options are checked when the subcommand's context is parsed.
   - Names cannot refer to parameters of a parent or child command; such names are "unknown" under rule 8.
10. **Programmatic invocation.** `Context.invoke(other_command, **kwargs)` and `Context.forward` do not parse arguments and do not perform the conflict check.
11. **Error context.** The raised `MutuallyExclusiveError` has `ctx` set to the command's context.
    - In standalone mode it is shown like any other usage error: usage line, help hint, then `Error: ...` on stderr, with exit code 2.
    - With `standalone_mode=False` it propagates to the caller.
12. **No other changes.** Help output, usage lines, `to_info_dict()` output, parameter sources, error hints, and all parsing behaviour are unchanged. Commands and options that do not use `mutually_exclusive` behave exactly as before.

## Examples

```python
import click

@click.command()
@click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_yaml"])
@click.option("--yaml", "as_yaml", is_flag=True)
def cli(as_json, as_yaml):
    click.echo(f"json={as_json} yaml={as_yaml}")
```

```
$ cli --json
json=True yaml=False

$ cli --yaml --json
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Option '--json' cannot be used together with '--yaml'.
$ echo $?
2
```

Defaults never conflict:

```python
@click.command()
@click.option("--quiet", is_flag=True, mutually_exclusive=["verbose"])
@click.option("--verbose", default=1, envvar="APP_VERBOSE")
def cli(quiet, verbose):
    click.echo(f"quiet={quiet} verbose={verbose}")
```

```
$ cli --quiet
quiet=True verbose=1

$ APP_VERBOSE=3 cli --quiet
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Option '--quiet' cannot be used together with '--verbose'.
```
