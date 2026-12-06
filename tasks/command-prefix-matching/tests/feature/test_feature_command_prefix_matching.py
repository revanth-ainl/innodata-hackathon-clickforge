import pytest

import click
from click.testing import CliRunner


def _make_basic_cli(**group_kwargs):
    @click.group(allow_abbreviations=True, **group_kwargs)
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

    @cli.command()
    @click.pass_context
    def version(ctx):
        click.echo(ctx.info_name)
        click.echo(ctx.command_path)

    return cli


def test_attribute_default_and_opt_in():
    runner = CliRunner()
    default_group = click.Group("cli")
    assert default_group.allow_abbreviations is False

    enabled = click.Group("cli", allow_abbreviations=True)
    assert enabled.allow_abbreviations is True

    @click.group()
    def cli():
        pass

    @cli.command()
    def status():
        click.echo("status ok")

    @cli.group(allow_abbreviations=True)
    def sub():
        pass

    assert cli.allow_abbreviations is False
    assert sub.allow_abbreviations is True

    # Default: no prefix matching.
    result = runner.invoke(cli, ["stat"])
    assert result.exit_code == 2
    assert "No such command 'stat'" in result.output


def test_unique_prefix_resolves_to_canonical_name():
    runner = CliRunner()
    cli = _make_basic_cli()

    result = runner.invoke(cli, ["d"])
    assert result.exit_code == 0, result.output
    assert result.output == "deploying\n"

    result = runner.invoke(cli, ["stat"])
    assert result.exit_code == 0, result.output
    assert result.output == "status ok\n"

    result = runner.invoke(cli, ["ver"])
    assert result.exit_code == 0, result.output
    assert result.output == "version\ncli version\n"


def test_ambiguous_prefix_error_message():
    runner = CliRunner()
    cli = _make_basic_cli()

    result = runner.invoke(cli, ["st"])
    assert result.exit_code == 2
    assert "Usage: cli" in result.output
    assert "Error: Ambiguous command 'st': could be 'start', 'status'" in result.output

    ctx = click.Context(cli, info_name="cli")
    with pytest.raises(click.UsageError) as exc_info:
        cli.resolve_command(ctx, ["st"])
    assert exc_info.value.ctx is ctx
    assert (
        exc_info.value.format_message()
        == "Ambiguous command 'st': could be 'start', 'status'"
    )


def test_exact_match_wins_over_prefix():
    runner = CliRunner()

    @click.group(allow_abbreviations=True)
    def cli():
        pass

    @cli.command("st")
    def st_cmd():
        click.echo("short st")

    @cli.command()
    def status():
        click.echo("status ok")

    @cli.command()
    def start():
        click.echo("starting")

    result = runner.invoke(cli, ["st"])
    assert result.exit_code == 0, result.output
    assert result.output == "short st\n"

    ctx = click.Context(cli, info_name="cli")
    name, cmd, rest = cli.resolve_command(ctx, ["st", "x"])
    assert name == "st"
    assert cmd is st_cmd
    assert rest == ["x"]

    name, cmd, rest = cli.resolve_command(ctx, ["stat", "x"])
    assert name == "status"
    assert cmd is status
    assert rest == ["x"]


def test_hidden_commands_excluded_from_prefix_matching():
    runner = CliRunner()

    @click.group(allow_abbreviations=True)
    def cli():
        pass

    @cli.command()
    def start():
        click.echo("starting")

    @cli.command(hidden=True)
    def stash():
        click.echo("stashed")

    result = runner.invoke(cli, ["st"])
    assert result.exit_code == 0, result.output
    assert result.output == "starting\n"

    result = runner.invoke(cli, ["stash"])
    assert result.exit_code == 0, result.output
    assert result.output == "stashed\n"

    result = runner.invoke(cli, ["stas"])
    assert result.exit_code == 2
    assert "No such command 'stas'" in result.output


def test_option_like_and_empty_tokens_not_prefix_matched():
    runner = CliRunner()
    cli = _make_basic_cli()

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    assert "Usage: cli" in result.output

    # Empty string would be a prefix of every command; it must not be
    # considered ambiguous.
    result = runner.invoke(cli, [""])
    assert result.exit_code == 2
    assert "Ambiguous command" not in result.output
    assert "No such command ''" in result.output

    result = runner.invoke(cli, ["xyz"])
    assert result.exit_code == 2
    assert "No such command 'xyz'" in result.output


def test_resilient_parsing_ambiguous_does_not_raise():
    cli = _make_basic_cli()
    ctx = cli.make_context("cli", [], resilient_parsing=True)
    assert cli.resolve_command(ctx, ["st", "a", "b"]) == (None, None, ["a", "b"])

    name, cmd, rest = cli.resolve_command(ctx, ["dep", "a"])
    assert name == "deploy"
    assert cmd is not None and cmd.name == "deploy"
    assert rest == ["a"]


def test_chain_mode_resolves_each_token():
    runner = CliRunner()

    @click.group(chain=True, allow_abbreviations=True)
    def cli():
        pass

    @cli.command()
    @click.pass_context
    def build(ctx):
        click.echo(f"build:{ctx.info_name}")

    @cli.command()
    @click.pass_context
    def test(ctx):
        click.echo(f"test:{ctx.info_name}")

    result = runner.invoke(cli, ["bu", "te"])
    assert result.exit_code == 0, result.output
    assert result.output == "build:build\ntest:test\n"


def test_nested_groups_do_not_inherit_setting():
    runner = CliRunner()

    @click.group(allow_abbreviations=True)
    def cli():
        pass

    @cli.group()
    def remote():
        pass

    @remote.command()
    def add():
        click.echo("added")

    @cli.group(allow_abbreviations=True)
    def config():
        pass

    @config.command()
    def show():
        click.echo("shown")

    result = runner.invoke(cli, ["rem", "add"])
    assert result.exit_code == 0, result.output
    assert result.output == "added\n"

    result = runner.invoke(cli, ["rem", "ad"])
    assert result.exit_code == 2
    assert "No such command 'ad'" in result.output

    result = runner.invoke(cli, ["con", "sh"])
    assert result.exit_code == 0, result.output
    assert result.output == "shown\n"


def test_command_collection_uses_all_sources():
    runner = CliRunner()

    @click.group()
    def s1():
        pass

    @s1.command()
    def status():
        click.echo("status ok")

    @click.group()
    def s2():
        pass

    @s2.command()
    def start():
        click.echo("starting")

    cli = click.CommandCollection(
        name="cli", sources=[s1, s2], allow_abbreviations=True
    )
    assert cli.allow_abbreviations is True

    @cli.command()
    def deploy():
        click.echo("deploying")

    result = runner.invoke(cli, ["stat"])
    assert result.exit_code == 0, result.output
    assert result.output == "status ok\n"

    result = runner.invoke(cli, ["star"])
    assert result.exit_code == 0, result.output
    assert result.output == "starting\n"

    result = runner.invoke(cli, ["d"])
    assert result.exit_code == 0, result.output
    assert result.output == "deploying\n"

    result = runner.invoke(cli, ["st"])
    assert result.exit_code == 2
    assert "Error: Ambiguous command 'st': could be 'start', 'status'" in result.output


def test_token_normalize_func_with_prefix_and_raw_token_in_error():
    runner = CliRunner()
    cli = _make_basic_cli(context_settings={"token_normalize_func": str.lower})

    result = runner.invoke(cli, ["STAT"])
    assert result.exit_code == 0, result.output
    assert result.output == "status ok\n"

    result = runner.invoke(cli, ["ST"])
    assert result.exit_code == 2
    assert "Error: Ambiguous command 'ST': could be 'start', 'status'" in result.output


def test_invoked_subcommand_and_default_map_use_canonical_name():
    runner = CliRunner()

    @click.group(allow_abbreviations=True)
    @click.pass_context
    def cli(ctx):
        click.echo(f"invoked:{ctx.invoked_subcommand}")

    @cli.command()
    @click.option("--name", default="none")
    def status(name):
        click.echo(f"name:{name}")

    @cli.command()
    def deploy():
        click.echo("deploying")

    result = runner.invoke(
        cli, ["sta"], default_map={"status": {"name": "from-map"}}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "invoked:status\nname:from-map\n"


def test_auto_envvar_prefix_uses_canonical_name():
    runner = CliRunner()

    @click.group(allow_abbreviations=True)
    def cli():
        pass

    @cli.command()
    @click.option("--name", default="none")
    def status(name):
        click.echo(f"name:{name}")

    @cli.command()
    def deploy():
        click.echo("deploying")

    result = runner.invoke(
        cli,
        ["stat"],
        auto_envvar_prefix="APP",
        env={"APP_STATUS_NAME": "from-env", "APP_STAT_NAME": "wrong"},
    )
    assert result.exit_code == 0, result.output
    assert result.output == "name:from-env\n"


def test_listed_names_without_command_are_not_candidates():
    class LazyGroup(click.Group):
        def list_commands(self, ctx):
            # "stale" entries are listed but cannot be loaded.
            return sorted(list(super().list_commands(ctx)) + ["stale", "stub"])

        def get_command(self, ctx, cmd_name):
            if cmd_name in ("stale", "stub"):
                return None
            return super().get_command(ctx, cmd_name)

    @click.group(cls=LazyGroup, allow_abbreviations=True)
    def cli():
        pass

    @cli.command()
    def start():
        click.echo("starting")

    @cli.command()
    def deploy():
        click.echo("deploying")

    runner = CliRunner()
    result = runner.invoke(cli, ["st"])
    assert result.exit_code == 0, result.output
    assert result.output == "starting\n"

    ctx = click.Context(cli, info_name="cli")
    name, cmd, rest = cli.resolve_command(ctx, ["s", "x"])
    assert name == "start"
    assert cmd is start
    assert rest == ["x"]

    from click.exceptions import NoSuchCommand

    with pytest.raises(NoSuchCommand):
        cli.resolve_command(ctx, ["stal"])


def test_hidden_commands_not_candidates_via_resolve_command():
    @click.group(allow_abbreviations=True)
    def cli():
        pass

    @cli.command()
    def start():
        click.echo("starting")

    @cli.command(hidden=True)
    def stash():
        click.echo("stashed")

    @cli.command(hidden=True)
    def secret():
        click.echo("secret")

    ctx = click.Context(cli, info_name="cli")

    name, cmd, rest = cli.resolve_command(ctx, ["st", "a"])
    assert name == "start"
    assert cmd is start
    assert rest == ["a"]

    name, cmd, rest = cli.resolve_command(ctx, ["stash"])
    assert name == "stash"
    assert cmd is stash

    from click.exceptions import NoSuchCommand

    with pytest.raises(NoSuchCommand):
        cli.resolve_command(ctx, ["sec"])

    with pytest.raises(NoSuchCommand):
        cli.resolve_command(ctx, ["stas"])

    runner = CliRunner()
    result = runner.invoke(cli, ["se"])
    assert result.exit_code == 2
    assert "Ambiguous command" not in result.output
    assert "No such command 'se'" in result.output
