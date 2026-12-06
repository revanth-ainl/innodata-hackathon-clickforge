# Group options under custom headings in help output (`help_section`)

Commands with many options produce one long, flat "Options" list in `--help`, which makes related settings hard to find. Tools like `pip` or `docker` group options under headings such as "Network" or "Logging". This feature lets click users do the same by tagging each option with a section name. Each named section is then rendered under its own heading in the help page.

## Public API

1. **`click.Parameter.__init__`** gains a new keyword parameter:
   - `help_section: str | None = None`
   - It is stored unchanged on the instance as the public attribute `help_section`.
   - It is documented in the `Parameter` docstring with a `.. versionchanged:: 8.5.1` / "Added the `help_section` parameter." note, or equivalent.
2. **`click.Option`** accepts `help_section` and passes it through to `Parameter`, either explicitly or via `**attrs`. After construction, `Option(...).help_section` holds the given value, or `None` if it was omitted.
3. **`@click.option(...)`** accepts `help_section=` because it forwards keyword arguments to `Option`. The same applies to the preconfigured option decorators that forward `**kwargs` to `option`, such as `version_option`, `confirmation_option`, and `password_option`.
4. **`to_info_dict()`** output is unchanged for both options and arguments. No `"help_section"` key is added, so existing documentation tooling sees identical dictionaries.
5. **`Command.format_options(ctx, formatter)`** keeps its signature and implements the new grouping.
6. **`Group.format_options(ctx, formatter)`** keeps its signature.
7. No new top-level names are exported from `click`.

## Behaviour

1. `Command.format_options` iterates over `self.get_params(ctx)` in declaration order. This order includes the automatic help option, which comes last.
   - It skips `Argument` instances. Arguments are still rendered by `format_arguments` under "Positional arguments", whatever their `help_section`.
   - It skips any parameter whose `get_help_record(ctx)` returns `None`, which covers hidden options.
2. Each collected help record is assigned to a section:
   - If the parameter's `help_section` is `None`, the record goes to the **default section**.
   - Otherwise, the record goes to the section with that exact name. Section names are compared as plain, case-sensitive strings.
3. The default section is always rendered **first**, as `formatter.section(_("Options"))` followed by `formatter.write_dl(records)`. This holds even if options with a named section were declared before any default-section option.
4. Named sections are rendered after the default section, each as its own `formatter.section(name)` block followed by `formatter.write_dl(records)`.
   - Sections appear in the order in which the first visible option of each section was declared.
5. Within every section, including the default one, records keep their declaration order.
6. Hidden options are never displayed. If every option in a named section is hidden, that section produces no heading at all.
7. The automatic help option (`--help`, or the names configured through `help_option_names`) always appears in the default "Options" section. When every other visible option has a named section, the "Options" heading is still emitted, containing only the help option.
8. If no records fall into the default section, the "Options" heading is omitted. This happens, for example, with `add_help_option=False` when every visible option has a named section. A section with no records is never rendered.
9. Column alignment in `write_dl` is computed per section, because each section is a separate `write_dl` call.
10. `Group.format_options` first renders all option sections (the default section, then the named sections) and then renders the "Commands" section through `format_commands`, exactly as today.
11. `help_section` has no effect on parsing, processing order, shell completion, usage line generation, `to_info_dict()`, or any behaviour other than help formatting.
12. No new error cases are introduced, and no new exceptions are raised. Any `str` value is accepted as a section name.
13. **Backward compatibility:** if no parameter on a command sets `help_section`, the help output is byte-for-byte identical to the current output. This means a single "Options" section is rendered only when there is at least one visible option.

## Example

```python
import click

@click.command()
@click.option("--host", help_section="Network", help="Server host.")
@click.option("--verbose", is_flag=True, help="Verbose output.")
@click.option("--port", type=int, help_section="Network", help="Server port.")
@click.option("--debug-sql", is_flag=True, hidden=True, help_section="Debug")
@click.option("--log-file", help_section="Logging", help="Log file path.")
def cli(host, verbose, port, debug_sql, log_file):
    pass
```

`cli --help` prints:

```
Usage: cli [OPTIONS]

Options:
  --verbose  Verbose output.
  --help     Show this message and exit.

Network:
  --host TEXT     Server host.
  --port INTEGER  Server port.

Logging:
  --log-file TEXT  Log file path.
```

There is no "Debug" heading, because its only option is hidden.

When every option has a named section, "Options" is still shown for `--help`:

```python
@click.group()
@click.option("--config", help_section="Configuration", help="Config file.")
def main(config):
    pass

@main.command()
def run():
    """Run the thing."""
```

`main --help` prints:

```
Usage: main [OPTIONS] COMMAND [ARGS]...

Options:
  --help  Show this message and exit.

Configuration:
  --config TEXT  Config file.

Commands:
  run  Run the thing.
```
