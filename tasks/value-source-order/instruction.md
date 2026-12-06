# Configurable precedence between environment variables and `default_map`

When the command line supplies no value for a parameter, click currently checks sources in a fixed order. It tries the environment variable first, then `Context.default_map`, then the parameter's own default. Some applications want the reverse. A common case is a configuration file loaded into `default_map` that should override ambient environment variables. Other applications want to switch one of those sources off entirely. This feature adds a context setting to control that order.

## Public API

Add a new keyword argument to `click.Context.__init__` (`click.core.Context`):

```python
value_source_order: cabc.Iterable[ParameterSource] | None = None
```

- Place it after the existing `show_default` parameter.
- It can be passed directly to `Context(...)`.
- It can be passed through `context_settings={"value_source_order": ...}` on any command or group.
- It can be passed as an extra keyword to `Command.main()` / `Command.make_context()`, like every other context argument.
- `ParameterSource` is the existing enum in `click.core`. No new names need to be exported.

The resolved value is stored on the context as a public attribute, `Context.value_source_order`. Its type is `tuple[ParameterSource, ...] | None`:

- `None` means the default behaviour.
- Otherwise, it is a tuple holding the validated entries in the order given.

Document the new parameter in the `Context` class docstring next to the other parameters.

## Behaviour

1. **Default is unchanged.** When `value_source_order` is `None` on the context and on every ancestor, value resolution is exactly as today:
   - command line,
   - then environment variable,
   - then `default_map`,
   - then parameter default / prompt.

   Nothing else in click changes either: help output, prompts, `get_parameter_source`, `Context.invoke`, deprecation warnings and the rest behave as before.
2. **Accepted entries.** The setting is an iterable of `ParameterSource` members. The only allowed members are `ParameterSource.ENVIRONMENT` and `ParameterSource.DEFAULT_MAP`. All of the following are valid:
   - `(ENVIRONMENT, DEFAULT_MAP)`, which behaves like the default order;
   - `(DEFAULT_MAP, ENVIRONMENT)`;
   - `(ENVIRONMENT,)`;
   - `(DEFAULT_MAP,)`;
   - `()`.

   Lists, tuples and other non-string iterables (including generators) are accepted. They are converted to a tuple and stored.
3. **Validation happens in `Context.__init__`.** Any problem raises a built-in `ValueError`, not a click exception. Checks run in the order below, and the first failure raises. The messages must match exactly:
   - The value is a `str` or `bytes`, or it is not iterable:
     `'value_source_order' must be a sequence of ParameterSource members, got {value!r}.`
   - An entry is not an instance of `ParameterSource`. This includes plain integers such as `3`, even though `ParameterSource` is an `IntEnum`. It also includes strings such as `"ENVIRONMENT"`. Message:
     `'value_source_order' entries must be ParameterSource members, got {entry!r}.`
   - An entry is a `ParameterSource` member other than `ENVIRONMENT` or `DEFAULT_MAP` (that is, `PROMPT`, `COMMANDLINE` or `DEFAULT`):
     `'value_source_order' only accepts ParameterSource.ENVIRONMENT and ParameterSource.DEFAULT_MAP, got ParameterSource.{entry.name}.`
   - The same member appears more than once:
     `'value_source_order' contains ParameterSource.{entry.name} more than once.`

   Entries are checked one at a time, in iteration order. For each entry, the non-member check runs first, then the disallowed-member check, then the duplicate check.
4. **The command line always comes first.** A value supplied on the command line always wins, whatever the setting says. Its reported source stays `ParameterSource.COMMANDLINE`.
5. **Configured order.** If the command line supplies no value, click checks the sources listed in `value_source_order` in the given order and uses the first one that provides a value. What counts as "provides a value" is the same as today:
   - **Environment:** a non-empty value from the parameter's `envvar` or from the automatic `auto_envvar_prefix` variable. For non-boolean flags, an unrecognised env value counts as no value, as it does today.
   - **default_map:** the parameter's name is present in `default_map` with a real value. A present key whose value is `None` still counts, as it does today. Callable values are called, and string values are split for parameters with `nargs != 1`, both exactly as today.
6. **Omitted sources are skipped entirely.** If a source is left out of `value_source_order`, it is never consulted for the parameter's value.
   - **`ENVIRONMENT` omitted:** neither `envvar` nor `auto_envvar_prefix` variables are read for the value. Help text that shows env var names (`show_envvar`) is unaffected.
   - **`DEFAULT_MAP` omitted:** `default_map` is not consulted at any stage of value resolution. That means `Parameter.get_default(ctx)`, and therefore `Option.get_default(ctx)`, return the parameter's own default and ignore `default_map`. The fallback default, the default offered by prompts, defaults filled in by `Context.invoke`, and defaults shown in help all follow from this.
   - `Context.lookup_default()` itself is unchanged. It still reads `default_map` directly when called. The `default_map` attribute is still populated and inherited as usual.
7. **The parameter default and prompt always come last.** If none of the configured sources provides a value, the parameter's default is used and the source is `ParameterSource.DEFAULT`. An `Option` with `prompt` set still prompts under the existing rules. A prompt happens when there is no value, or when the source is `DEFAULT_MAP` or `DEFAULT`. For example:
   - With order `(DEFAULT_MAP, ENVIRONMENT)`, a value taken from `default_map` still triggers a prompt, as it does today for `default_map` values.
   - A value taken from the environment does not trigger a prompt.
8. **Reported source.** `Context.get_parameter_source(name)` returns the source that actually supplied the value. For example, with order `(DEFAULT_MAP, ENVIRONMENT)`, if both a `default_map` entry and an env var exist, the result is `ParameterSource.DEFAULT_MAP`. The numeric ordering and comparison semantics of `ParameterSource` members do not change. Behaviour that depends on the source (deprecation warnings for `source < DEFAULT_MAP`, prompting, feature-switch arbitration) keeps using the reported source as it does today.
9. **Inheritance.** If `value_source_order` is `None` and the context has a parent, the parent's resolved `value_source_order` is used. This applies to subcommand contexts, chained subcommands, and contexts made by `_make_sub_context` / `Context.invoke`. A child that passes its own non-`None` value (directly or through its command's `context_settings`) uses that value instead. To restore the default order under a parent that changed it, a child passes `(ParameterSource.ENVIRONMENT, ParameterSource.DEFAULT_MAP)` explicitly.
10. **Arguments and options.** The setting applies to every `Parameter` (both `Option` and `Argument`) that is resolved through the normal parsing path.

## Examples

```python
import click
from click.core import ParameterSource

@click.command(context_settings={
    "default_map": {"port": 8000},
    "value_source_order": (ParameterSource.DEFAULT_MAP, ParameterSource.ENVIRONMENT),
})
@click.option("--port", type=int, envvar="APP_PORT", default=80)
@click.pass_context
def serve(ctx, port):
    click.echo(f"{port} {ctx.get_parameter_source('port').name}")
```

```
$ APP_PORT=9000 serve
8000 DEFAULT_MAP
$ APP_PORT=9000 serve --port 1
1 COMMANDLINE
```

Without the `value_source_order` setting, the first invocation would print `9000 ENVIRONMENT`.

The next example disables environment lookup. It uses `value_source_order=(ParameterSource.DEFAULT_MAP,)` with no `default_map`:

```
$ APP_PORT=9000 serve
80 DEFAULT
```

The last example shows an invalid setting:

```python
>>> click.Context(serve, value_source_order=(ParameterSource.COMMANDLINE,))
ValueError: 'value_source_order' only accepts ParameterSource.ENVIRONMENT and ParameterSource.DEFAULT_MAP, got ParameterSource.COMMANDLINE.
```
