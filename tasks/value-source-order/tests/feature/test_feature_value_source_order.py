import pytest

import click


def _make_serve(context_settings=None):
    @click.command(context_settings=context_settings or {})
    @click.option("--port", type=int, envvar="APP_PORT", default=80)
    @click.pass_context
    def serve(ctx, port):
        click.echo(f"{port} {ctx.get_parameter_source('port').name}")

    return serve


def test_default_map_before_environment_and_commandline_wins(runner):
    from click.core import ParameterSource

    serve = _make_serve(
        {
            "default_map": {"port": 8000},
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    result = runner.invoke(serve, [], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "8000 DEFAULT_MAP" in result.output

    result = runner.invoke(serve, ["--port", "1"], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "1 COMMANDLINE" in result.output

    # With no default_map entry the environment is still consulted next.
    serve2 = _make_serve(
        {
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    result = runner.invoke(serve2, [], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "9000 ENVIRONMENT" in result.output


def test_environment_omitted_ignores_envvar_and_auto_prefix(runner):
    from click.core import ParameterSource

    serve = _make_serve({"value_source_order": (ParameterSource.DEFAULT_MAP,)})
    result = runner.invoke(serve, [], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "80 DEFAULT" in result.output

    @click.command(
        context_settings={
            "auto_envvar_prefix": "MYAPP",
            "value_source_order": (ParameterSource.DEFAULT_MAP,),
        }
    )
    @click.option("--name", default="d0")
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name} {ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli, [], env={"MYAPP_NAME": "fromenv"})
    assert result.exit_code == 0, result.output
    assert "d0 DEFAULT" in result.output


def test_default_map_omitted_ignored_including_get_default(runner):
    from click.core import ParameterSource

    serve = _make_serve(
        {
            "default_map": {"port": 8000},
            "value_source_order": (ParameterSource.ENVIRONMENT,),
        }
    )
    result = runner.invoke(serve, [])
    assert result.exit_code == 0, result.output
    assert "80 DEFAULT" in result.output

    result = runner.invoke(serve, [], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "9000 ENVIRONMENT" in result.output

    opt = click.Option(["--port"], type=int, default=80)
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(
        cmd,
        default_map={"port": 8000},
        value_source_order=(ParameterSource.ENVIRONMENT,),
    )
    assert opt.get_default(ctx) == 80
    # lookup_default itself is unchanged
    assert ctx.lookup_default("port") == 8000
    assert ctx.default_map == {"port": 8000}


def test_empty_order_uses_parameter_default(runner):
    serve = _make_serve(
        {"default_map": {"port": 8000}, "value_source_order": ()}
    )
    result = runner.invoke(serve, [], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "80 DEFAULT" in result.output


def test_attribute_stored_as_tuple():
    from click.core import ParameterSource

    cmd = click.Command("cmd")
    ctx = click.Context(cmd)
    assert ctx.value_source_order is None

    ctx = click.Context(
        cmd,
        value_source_order=[ParameterSource.DEFAULT_MAP, ParameterSource.ENVIRONMENT],
    )
    assert ctx.value_source_order == (
        ParameterSource.DEFAULT_MAP,
        ParameterSource.ENVIRONMENT,
    )
    assert isinstance(ctx.value_source_order, tuple)

    gen = (s for s in [ParameterSource.ENVIRONMENT])
    ctx = click.Context(cmd, value_source_order=gen)
    assert ctx.value_source_order == (ParameterSource.ENVIRONMENT,)

    ctx = click.Context(cmd, value_source_order=())
    assert ctx.value_source_order == ()


@pytest.mark.parametrize("value", ["ENVIRONMENT", b"x", 5])
def test_invalid_container_message(value):
    cmd = click.Command("cmd")
    with pytest.raises(ValueError) as exc_info:
        click.Context(cmd, value_source_order=value)
    assert str(exc_info.value) == (
        "'value_source_order' must be a sequence of ParameterSource members,"
        f" got {value!r}."
    )


@pytest.mark.parametrize("entry", [3, "ENVIRONMENT"])
def test_non_member_entry_message(entry):
    from click.core import ParameterSource

    cmd = click.Command("cmd")
    with pytest.raises(ValueError) as exc_info:
        click.Context(
            cmd, value_source_order=(ParameterSource.ENVIRONMENT, entry)
        )
    assert str(exc_info.value) == (
        "'value_source_order' entries must be ParameterSource members,"
        f" got {entry!r}."
    )


@pytest.mark.parametrize("name", ["COMMANDLINE", "PROMPT", "DEFAULT"])
def test_disallowed_member_message(name):
    from click.core import ParameterSource

    cmd = click.Command("cmd")
    with pytest.raises(ValueError) as exc_info:
        click.Context(cmd, value_source_order=(ParameterSource[name],))
    assert str(exc_info.value) == (
        "'value_source_order' only accepts ParameterSource.ENVIRONMENT and"
        f" ParameterSource.DEFAULT_MAP, got ParameterSource.{name}."
    )


def test_duplicate_and_check_ordering():
    from click.core import ParameterSource

    cmd = click.Command("cmd")
    with pytest.raises(ValueError) as exc_info:
        click.Context(
            cmd,
            value_source_order=(
                ParameterSource.DEFAULT_MAP,
                ParameterSource.DEFAULT_MAP,
                ParameterSource.PROMPT,
            ),
        )
    assert str(exc_info.value) == (
        "'value_source_order' contains ParameterSource.DEFAULT_MAP more than once."
    )

    # Entries checked in iteration order: the disallowed member comes first.
    with pytest.raises(ValueError) as exc_info:
        click.Context(
            cmd,
            value_source_order=(ParameterSource.COMMANDLINE, 3),
        )
    assert "got ParameterSource.COMMANDLINE." in str(exc_info.value)

    with pytest.raises(ValueError) as exc_info:
        click.Context(
            cmd,
            value_source_order=(3, ParameterSource.COMMANDLINE),
        )
    assert "entries must be ParameterSource members, got 3." in str(exc_info.value)


def test_inheritance_and_child_override(runner):
    from click.core import ParameterSource

    @click.group(
        context_settings={
            "default_map": {"a": {"port": 8000}, "b": {"port": 8000}},
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    def cli():
        pass

    @cli.command()
    @click.option("--port", type=int, envvar="APP_PORT", default=80)
    @click.pass_context
    def a(ctx, port):
        assert ctx.value_source_order == (
            ParameterSource.DEFAULT_MAP,
            ParameterSource.ENVIRONMENT,
        )
        click.echo(f"{port} {ctx.get_parameter_source('port').name}")

    @cli.command(
        context_settings={
            "value_source_order": (
                ParameterSource.ENVIRONMENT,
                ParameterSource.DEFAULT_MAP,
            )
        }
    )
    @click.option("--port", type=int, envvar="APP_PORT", default=80)
    @click.pass_context
    def b(ctx, port):
        click.echo(f"{port} {ctx.get_parameter_source('port').name}")

    result = runner.invoke(cli, ["a"], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "8000 DEFAULT_MAP" in result.output

    result = runner.invoke(cli, ["b"], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "9000 ENVIRONMENT" in result.output


def test_main_extra_kwarg(monkeypatch):
    from click.core import ParameterSource

    @click.command()
    @click.option("--port", type=int, envvar="APP_PORT", default=80)
    @click.pass_context
    def serve(ctx, port):
        return port, ctx.get_parameter_source("port")

    monkeypatch.setenv("APP_PORT", "9000")
    rv = serve.main(
        [],
        standalone_mode=False,
        default_map={"port": 8000},
        value_source_order=(ParameterSource.DEFAULT_MAP, ParameterSource.ENVIRONMENT),
    )
    assert rv == (8000, ParameterSource.DEFAULT_MAP)


def test_argument_respects_order(runner):
    from click.core import ParameterSource

    @click.command(
        context_settings={
            "default_map": {"name": lambda: "dm"},
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    @click.argument("name", envvar="NAME", required=False, default="d0")
    @click.pass_context
    def cli(ctx, name):
        click.echo(f"{name} {ctx.get_parameter_source('name').name}")

    result = runner.invoke(cli, [], env={"NAME": "fromenv"})
    assert result.exit_code == 0, result.output
    assert "dm DEFAULT_MAP" in result.output

    result = runner.invoke(cli, ["given"], env={"NAME": "fromenv"})
    assert result.exit_code == 0, result.output
    assert "given COMMANDLINE" in result.output


def test_prompt_with_default_map_first(runner):
    from click.core import ParameterSource

    @click.command(
        context_settings={
            "default_map": {"name": "dm"},
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    @click.option("--name", prompt=True, envvar="NAME", default="d0")
    def cli(name):
        click.echo(f"value={name}")

    result = runner.invoke(cli, [], input="\n", env={"NAME": "fromenv"})
    assert result.exit_code == 0, result.output
    assert "[dm]" in result.output
    assert "value=dm" in result.output


def test_prompt_default_ignores_omitted_default_map(runner):
    from click.core import ParameterSource

    @click.command(
        context_settings={
            "default_map": {"name": "dm"},
            "value_source_order": (ParameterSource.ENVIRONMENT,),
        }
    )
    @click.option("--name", prompt=True, envvar="NAME", default="d0")
    def cli(name):
        click.echo(f"value={name}")

    result = runner.invoke(cli, [], input="\n")
    assert result.exit_code == 0, result.output
    assert "[d0]" in result.output
    assert "[dm]" not in result.output
    assert "value=d0" in result.output

    result = runner.invoke(cli, [], env={"NAME": "fromenv"})
    assert result.exit_code == 0, result.output
    assert "value=fromenv" in result.output


def test_get_default_call_false_returns_callable_from_default_map():
    from click.core import ParameterSource

    def factory():
        return "dm"

    opt = click.Option(["--name"], default="d0")
    cmd = click.Command("cmd", params=[opt])

    ctx = click.Context(cmd, default_map={"name": factory})
    assert opt.get_default(ctx, call=False) is factory
    assert opt.get_default(ctx) == "dm"

    ctx = click.Context(
        cmd,
        default_map={"name": factory},
        value_source_order=(ParameterSource.DEFAULT_MAP,),
    )
    assert opt.get_default(ctx, call=False) is factory
    assert opt.get_default(ctx) == "dm"


def test_default_map_none_value_counts_before_environment(runner):
    from click.core import ParameterSource

    @click.command(
        context_settings={
            "default_map": {"port": None},
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    @click.option("--port", type=int, envvar="APP_PORT", default=80)
    @click.pass_context
    def serve(ctx, port):
        click.echo(f"value={port!r}")
        click.echo(f"source={ctx.get_parameter_source('port').name}")

    result = runner.invoke(serve, [], env={"APP_PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert "source=DEFAULT_MAP" in result.output
    assert "9000" not in result.output


def test_get_default_keeps_none_value_from_default_map():
    from click.core import ParameterSource

    opt = click.Option(["--port"], type=int, default=80)
    cmd = click.Command("cmd", params=[opt])

    ctx = click.Context(cmd, default_map={"port": None})
    assert opt.get_default(ctx) is None

    ctx = click.Context(
        cmd,
        default_map={"port": None},
        value_source_order=(ParameterSource.DEFAULT_MAP, ParameterSource.ENVIRONMENT),
    )
    assert opt.get_default(ctx) is None


def test_default_map_string_split_for_multi_value_with_order(runner):
    from click.core import ParameterSource

    @click.command(
        context_settings={
            "default_map": {"pair": "a b"},
            "value_source_order": (
                ParameterSource.DEFAULT_MAP,
                ParameterSource.ENVIRONMENT,
            ),
        }
    )
    @click.option("--pair", nargs=2, envvar="PAIR")
    @click.pass_context
    def cli(ctx, pair):
        click.echo(f"{','.join(pair)} {ctx.get_parameter_source('pair').name}")

    result = runner.invoke(cli, [], env={"PAIR": "x y"})
    assert result.exit_code == 0, result.output
    assert "a,b DEFAULT_MAP" in result.output
