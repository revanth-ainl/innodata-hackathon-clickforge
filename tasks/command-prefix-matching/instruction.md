# Opt-in unambiguous prefix matching for subcommand names

Users of large command-line tools often want to type only as much of a subcommand name as is needed to identify it, for example `tool st` instead of `tool status`. Click documents a recipe for this using a custom `Group` subclass, but every project has to copy it, and the copies differ in how they handle hidden commands, chained groups, and ambiguous input. This feature adds built-in, opt-in support for unambiguous prefix matching of subcommand names on `Group`. It is off by default.

## Public API

- `click.Group.__init__` gains a new keyword parameter `allow_abbreviations: bool = False`.
  - The value is stored on the instance as the public attribute `allow_abbreviations` (type `bool`).
  - Add it to the class-level attribute annotations alongside `chain`.
  - Document it in the `Group` docstring with a `:param allow_abbreviations:` entry and a `.. versionchanged:: 8.6` note.
- `click.CommandCollection` inherits the parameter, because it forwards `**kwargs` to `Group`. No separate change to its signature is needed.
- The decorators pass the parameter through unchanged, because they already forward keyword arguments to the class:
  - `@click.group(allow_abbreviations=True)`
  - `@some_group.group(allow_abbreviations=True)`
- No new names are exported from the `click` package.
- The matching happens in `Group.resolve_command(ctx, args)`, which keeps its existing signature. Its return type stays `tuple[str | None, Command | None, list[str]]`.

## Behaviour

When `allow_abbreviations` is `True`, `Group.resolve_command` resolves the first token in `args` using the rules below. When it is `False`, nothing changes.

1. **Exact match first.** If `self.get_command(ctx, token)` returns a command, use that command. This exact lookup always wins, even when the token is also a prefix of other command names. For example, with commands `st` and `status`, the token `st` resolves to `st`.
2. **Normalized exact match second.** If there is no exact match and `ctx.token_normalize_func` is set, apply it to the token and look up the result with `get_command`, as Click does today. If a command is found, use it.
3. **Prefix matching third.** If neither lookup found a command, perform prefix matching.
   - **Which token is used.** Use the normalized token if a `token_normalize_func` is configured. Otherwise use the raw token.
   - **Which names are candidates.** A candidate is every name returned by `self.list_commands(ctx)` that meets all of these conditions:
     - the name starts with the token, compared case-sensitively;
     - `self.get_command(ctx, name)` returns a command that is not `None`;
     - that command is not `hidden`.
   - Duplicate names are counted once.
4. **Exactly one candidate.** The token resolves to that command. The returned name is the full, canonical command name, not the abbreviation. As a result, all of the following use the full name:
   - the sub-context's `info_name`;
   - `ctx.command_path`;
   - usage and help output of the subcommand;
   - `ctx.invoked_subcommand` (in non-chain mode);
   - `default_map` lookups for the subcommand;
   - the automatic envvar prefix for the subcommand.
5. **More than one candidate.** Raise `click.UsageError` with the group's context attached (`ctx=ctx`). The message lists the candidates sorted alphabetically, each in single quotes and separated by `", "`, using exactly this format:

   ```
   Ambiguous command '{token}': could be '{name1}', '{name2}'
   ```

   - `{token}` is the token exactly as the user typed it.
   - Example: `Ambiguous command 'st': could be 'start', 'status'`.
   - The message is wrapped in `gettext` (`_()`) like Click's other messages.
   - In standalone mode this prints the usual usage line followed by `Error: Ambiguous command 'st': could be 'start', 'status'` and exits with code 2.
6. **No candidates.** Behaviour is exactly the same as today:
   - If the token looks like an option, the group re-parses its arguments, so `--help` and similar still work.
   - Otherwise `click.exceptions.NoSuchCommand` is raised with the same message and "Did you mean" suggestions as before.
7. **Hidden commands.**
   - Hidden commands never take part in prefix matching. They do not count as candidates, so they cannot cause an ambiguity, and they cannot be reached by abbreviation.
   - Hidden commands can still be invoked by their exact full name, through rule 1.
   - Example: with a visible `start` and a hidden `stash`, `st` resolves to `start`, while `stash` still runs the hidden command.
8. **Tokens that are never prefix-matched.** The following tokens skip prefix matching and fall through to rule 6:
   - the empty string;
   - any token that looks like an option, that is, one for which `click.parser._split_opt(token)[0]` is non-empty, such as `--help` or `-x`.
9. **Resilient parsing.** When `ctx.resilient_parsing` is `True`, an ambiguous prefix does not raise. It is treated like an unresolved command, so the return value is `(None, None, args[1:])`, consistent with how unknown commands are handled in that mode today. Shell completion behaviour is unchanged.
10. **Chain mode.** In a group created with `chain=True` and `allow_abbreviations=True`, every chained subcommand token is resolved with these rules. Each sub-context gets the canonical name. Example: `cli bu te` runs `build` and then `test`.
11. **Nested groups.** The setting applies only to the group on which it is set and is not inherited.
    - A subgroup resolves abbreviations only if that subgroup itself was created with `allow_abbreviations=True`.
    - A parent group with abbreviations enabled can resolve an abbreviated subgroup name. Commands inside that subgroup still need full names unless the subgroup also enables the option.
12. **CommandCollection.** Candidates come from `CommandCollection.list_commands(ctx)`, so they include commands from the collection itself and from all of its sources. Resolution through `get_command` follows the usual order: the collection first, then each source in turn.
13. **Default unchanged.** When `allow_abbreviations` is `False`, which is the default, `resolve_command` and every other part of Click must behave exactly as before, including:
    - the `NoSuchCommand` error message and its "Did you mean" suggestions;
    - the handling of option-like tokens;
    - `token_normalize_func` behaviour;
    - chain-mode behaviour;
    - shell completion.

## Examples

```python
import click

@click.group(allow_abbreviations=True)
def cli():
    pass

@cli.command()
def status():
    click.echo("status ok")

@cli.command()
def start():
    click.echo("starting")

@cli.command()
def deploy():
    click.echo("deploying")
```

```
$ cli d
deploying

$ cli stat
status ok

$ cli st
Usage: cli [OPTIONS] COMMAND [ARGS]...
Try 'cli --help' for help.

Error: Ambiguous command 'st': could be 'start', 'status'
```

The sub-context uses the canonical name:

```python
@cli.command()
@click.pass_context
def version(ctx):
    click.echo(ctx.info_name)
    click.echo(ctx.command_path)
```

```
$ cli ver
version
cli version
```
