import re

import pytest

import click


def _json_yaml_cli():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli(as_json, as_yaml):
        click.echo(f"json={as_json} yaml={as_yaml}")

    return cli


def test_attribute_normalization():
    opt = click.Option(["--a"], mutually_exclusive=["b", "c", "b", "d", "c"])
    assert opt.mutually_exclusive == ("b", "c", "d")
    assert isinstance(opt.mutually_exclusive, tuple)

    opt2 = click.Option(["--a"], mutually_exclusive=None)
    assert opt2.mutually_exclusive == ()

    opt3 = click.Option(["--a"])
    assert opt3.mutually_exclusive == ()

    opt4 = click.Option(["--a"], mutually_exclusive=("x",))
    assert opt4.mutually_exclusive == ("x",)


def test_plain_string_rejected():
    with pytest.raises(
        TypeError,
        match=re.escape(
            "'mutually_exclusive' must be a sequence of parameter names,"
            " not a string."
        ),
    ):
        click.Option(["--json"], mutually_exclusive="yaml")


def test_basic_conflict_both_orders(runner):
    cli = _json_yaml_cli()

    result = runner.invoke(cli, ["--json"])
    assert result.exit_code == 0, result.output
    assert result.output == "json=True yaml=False\n"

    result = runner.invoke(cli, ["--yaml"])
    assert result.exit_code == 0, result.output

    expected = "Error: Option '--json' cannot be used together with '--yaml'."
    for args in (["--json", "--yaml"], ["--yaml", "--json"]):
        result = runner.invoke(cli, args)
        assert result.exit_code == 2
        assert expected in result.output
        assert "Usage:" in result.output
        assert "json=" not in result.output


def test_defaults_default_map_and_prompt_do_not_count(runner):
    @click.command()
    @click.option("--quiet", is_flag=True, mutually_exclusive=["verbose", "name"])
    @click.option("--verbose", default=1, envvar="APP_VERBOSE")
    @click.option("--name", prompt=True)
    def cli(quiet, verbose, name):
        click.echo(f"quiet={quiet} verbose={verbose} name={name}")

    result = runner.invoke(cli, ["--quiet"], input="bob\n")
    assert result.exit_code == 0, result.output
    assert "quiet=True verbose=1 name=bob" in result.output

    result = runner.invoke(
        cli, ["--quiet"], input="bob\n", default_map={"verbose": 5}
    )
    assert result.exit_code == 0, result.output
    assert "quiet=True verbose=5 name=bob" in result.output


def test_envvar_and_value_equal_to_default_count(runner):
    @click.command()
    @click.option("--quiet", is_flag=True, mutually_exclusive=["verbose"])
    @click.option("--verbose", default=1, envvar="APP_VERBOSE")
    def cli(quiet, verbose):
        click.echo(f"quiet={quiet} verbose={verbose}")

    expected = "Error: Option '--quiet' cannot be used together with '--verbose'."

    result = runner.invoke(cli, ["--quiet"], env={"APP_VERBOSE": "3"})
    assert result.exit_code == 2
    assert expected in result.output

    result = runner.invoke(cli, ["--quiet", "--verbose", "1"])
    assert result.exit_code == 2
    assert expected in result.output

    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli2(as_json, as_yaml):
        click.echo("ran")

    result = runner.invoke(
        cli2, ["--json"], auto_envvar_prefix="APP", env={"APP_AS_YAML": "1"}
    )
    assert result.exit_code == 2
    assert "cannot be used together with '--yaml'." in result.output


def test_false_side_of_bool_flag_counts(runner):
    @click.command()
    @click.option("--plain", is_flag=True, mutually_exclusive=["color"])
    @click.option("--color/--no-color", default=False)
    def cli(plain, color):
        click.echo(f"plain={plain} color={color}")

    result = runner.invoke(cli, ["--plain"])
    assert result.exit_code == 0, result.output

    result = runner.invoke(cli, ["--no-color", "--plain"])
    assert result.exit_code == 2
    # The standard error hint only lists the primary opts.
    assert (
        "Error: Option '--plain' cannot be used together with '--color'."
        in result.output
    )


def test_deterministic_reporting_order(runner):
    @click.command()
    @click.option("--a", is_flag=True, mutually_exclusive=["c", "b"])
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    def cli(a, b, c):
        click.echo("ran")

    result = runner.invoke(cli, ["--b", "--c", "--a"])
    assert result.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--c'." in result.output

    result = runner.invoke(cli, ["--b", "--a"])
    assert result.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--b'." in result.output

    # Declared on both sides: earliest declared option is reported.
    @click.command()
    @click.option("--x", is_flag=True, mutually_exclusive=["y"])
    @click.option("--y", is_flag=True, mutually_exclusive=["x"])
    def cli2(x, y):
        click.echo("ran")

    result = runner.invoke(cli2, ["--y", "--x"])
    assert result.exit_code == 2
    assert "Error: Option '--x' cannot be used together with '--y'." in result.output
    assert result.output.count("Error:") == 1


def test_argument_target_and_multi_spelling_hint(runner):
    @click.command()
    @click.option(
        "-j", "--json", "as_json", is_flag=True, mutually_exclusive=["src"]
    )
    @click.argument("src", required=False)
    def cli(as_json, src):
        click.echo(f"json={as_json} src={src}")

    result = runner.invoke(cli, ["-j"])
    assert result.exit_code == 0, result.output

    result = runner.invoke(cli, ["file.txt"])
    assert result.exit_code == 0, result.output

    result = runner.invoke(cli, ["file.txt", "--json"])
    assert result.exit_code == 2
    # An optional argument's error hint is its bracketed metavar.
    assert (
        "Error: Option '-j' / '--json' cannot be used together with '[SRC]'."
        in result.output
    )


def test_required_argument_target_hint(runner):
    @click.command()
    @click.option("--stdin", is_flag=True, mutually_exclusive=["src"])
    @click.argument("src")
    def cli(stdin, src):
        click.echo("ran")

    result = runner.invoke(cli, ["--stdin", "file.txt"])
    assert result.exit_code == 2
    assert (
        "Error: Option '--stdin' cannot be used together with 'SRC'."
        in result.output
    )


def test_exception_class_and_propagation():
    from click import MutuallyExclusiveError

    assert issubclass(MutuallyExclusiveError, click.UsageError)
    cli = _json_yaml_cli()

    with pytest.raises(MutuallyExclusiveError) as exc_info:
        cli.main(["--yaml", "--json"], prog_name="cli", standalone_mode=False)

    exc = exc_info.value
    assert exc.exit_code == 2
    assert exc.param.name == "as_json"
    assert exc.other.name == "as_yaml"
    assert exc.ctx is not None
    assert exc.ctx.command is cli
    msg = "Option '--json' cannot be used together with '--yaml'."
    assert str(exc) == msg
    assert exc.format_message() == msg

    # direct construction
    ctx = click.Context(cli)
    p, o = cli.params[0], cli.params[1]
    err = MutuallyExclusiveError(p, o, ctx)
    assert err.param is p and err.other is o and err.ctx is ctx
    assert err.format_message() == msg


def test_validation_unknown_and_self():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["yml"])
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli(as_json, as_yaml):
        pass

    msg = "Option '--json' declares 'mutually_exclusive' with unknown parameter 'yml'."
    with pytest.raises(TypeError, match=re.escape(msg)):
        click.Context(cli)
    with pytest.raises(TypeError, match=re.escape(msg)):
        cli.make_context("cli", [])
    with pytest.raises(TypeError, match=re.escape(msg)):
        cli.main([], standalone_mode=True)

    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_json"])
    def cli2(as_json):
        pass

    with pytest.raises(
        TypeError,
        match=re.escape("Option '--json' cannot be mutually exclusive with itself."),
    ):
        cli2.make_context("cli2", [])


def test_resilient_parsing_skips_check():
    cli = _json_yaml_cli()
    ctx = cli.make_context("cli", ["--json", "--yaml"], resilient_parsing=True)
    assert ctx.params["as_json"] is True
    assert ctx.params["as_yaml"] is True


def test_check_timing_and_precedence(runner):
    called = []

    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True)
    @click.option("--count", type=int, default=0)
    def cli(as_json, as_yaml, count):
        called.append(True)

    # Conflict reported before "unexpected extra argument".
    result = runner.invoke(cli, ["--json", "--yaml", "extra"])
    assert result.exit_code == 2
    assert "cannot be used together with '--yaml'." in result.output
    assert "unexpected extra argument" not in result.output

    # BadParameter during processing takes precedence.
    result = runner.invoke(cli, ["--json", "--yaml", "--count", "abc"])
    assert result.exit_code == 2
    assert "cannot be used together" not in result.output
    assert "'--count'" in result.output

    # --help exits early.
    result = runner.invoke(cli, ["--json", "--yaml", "--help"])
    assert result.exit_code == 0
    assert "cannot be used together" not in result.output
    assert called == []


def test_group_and_subcommand_scope(runner):
    invoked = []

    @click.group()
    @click.option("--a", is_flag=True, mutually_exclusive=["b"])
    @click.option("--b", is_flag=True)
    def grp(a, b):
        invoked.append("grp")

    @grp.command()
    @click.option("--x", is_flag=True, mutually_exclusive=["y"])
    @click.option("--y", is_flag=True)
    def sub(x, y):
        invoked.append("sub")

    result = runner.invoke(grp, ["--a", "--b", "sub"])
    assert result.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--b'." in result.output
    assert invoked == []

    result = runner.invoke(grp, ["--a", "sub", "--y", "--x"])
    assert result.exit_code == 2
    assert "Error: Option '--x' cannot be used together with '--y'." in result.output
    assert "Usage: grp sub" in result.output
    assert invoked == ["grp"]

    invoked.clear()
    result = runner.invoke(grp, ["--a", "sub", "--y"])
    assert result.exit_code == 0, result.output
    assert invoked == ["grp", "sub"]


def test_context_invoke_skips_check(runner):
    cli = _json_yaml_cli()

    @click.command()
    @click.pass_context
    def caller(ctx):
        ctx.invoke(cli, as_json=True, as_yaml=True)

    result = runner.invoke(caller, [])
    assert result.exit_code == 0, result.output
    assert "json=True yaml=True" in result.output
