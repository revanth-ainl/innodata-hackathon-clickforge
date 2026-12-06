import re

import pytest

import click
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def _help(runner, cli, args=None):
    result = runner.invoke(cli, args or ["--help"])
    assert result.exit_code == 0, result.output
    return result.output


def test_option_stores_help_section_attribute():
    opt = click.Option(["--host"], help_section="Network")
    assert opt.help_section == "Network"

    plain = click.Option(["--port"])
    assert plain.help_section is None


def test_argument_stores_help_section_attribute():
    arg = click.Argument(["name"], help_section="Inputs")
    assert arg.help_section == "Inputs"
    assert click.Argument(["other"]).help_section is None


def test_to_info_dict_unchanged():
    opt = click.Option(["--host"], help_section="Network")
    assert "help_section" not in opt.to_info_dict()

    arg = click.Argument(["name"], help_section="Inputs")
    assert "help_section" not in arg.to_info_dict()


def test_spec_example_sections_and_hidden(runner):
    @click.command()
    @click.option("--host", help_section="Network", help="Server host.")
    @click.option("--verbose", is_flag=True, help="Verbose output.")
    @click.option("--port", type=int, help_section="Network", help="Server port.")
    @click.option("--debug-sql", is_flag=True, hidden=True, help_section="Debug")
    @click.option("--log-file", help_section="Logging", help="Log file path.")
    def cli(host, verbose, port, debug_sql, log_file):
        pass

    out = _help(runner, cli)
    assert (
        "Options:\n"
        "  --verbose  Verbose output.\n"
        "  --help     Show this message and exit.\n"
    ) in out
    assert (
        "Network:\n"
        "  --host TEXT     Server host.\n"
        "  --port INTEGER  Server port.\n"
    ) in out
    assert "Logging:\n  --log-file TEXT  Log file path.\n" in out
    assert "Debug" not in out
    assert "--debug-sql" not in out
    assert out.index("Options:") < out.index("Network:") < out.index("Logging:")


def test_default_section_first_even_if_declared_later(runner):
    @click.command()
    @click.option("--alpha", help_section="Zeta", help="Alpha opt.")
    @click.option("--beta", help="Beta opt.")
    def cli(alpha, beta):
        pass

    out = _help(runner, cli)
    assert out.index("Options:") < out.index("Zeta:")
    opts_block = out[out.index("Options:") : out.index("Zeta:")]
    assert "--beta" in opts_block
    assert "--help" in opts_block
    assert "--alpha" not in opts_block
    zeta_block = out[out.index("Zeta:") :]
    assert "--alpha" in zeta_block
    assert "--beta" not in zeta_block


def test_section_order_by_first_visible_option(runner):
    @click.command()
    @click.option("--b-hidden", hidden=True, help_section="Bravo")
    @click.option("--a1", help_section="Alpha", help="a1.")
    @click.option("--b1", help_section="Bravo", help="b1.")
    @click.option("--a2", help_section="Alpha", help="a2.")
    def cli(b_hidden, a1, b1, a2):
        pass

    out = _help(runner, cli)
    assert out.index("Alpha:") < out.index("Bravo:")
    alpha_block = out[out.index("Alpha:") : out.index("Bravo:")]
    # declaration order kept within section
    assert alpha_block.index("--a1") < alpha_block.index("--a2")
    assert "--b1" not in alpha_block
    assert "--b-hidden" not in out


def test_help_option_alone_in_options_when_all_named(runner):
    @click.command()
    @click.option("--config", help_section="Configuration", help="Config file.")
    def cli(config):
        pass

    out = _help(runner, cli)
    assert "Options:\n  --help  Show this message and exit.\n" in out
    assert "Configuration:\n  --config TEXT  Config file.\n" in out
    assert out.index("Options:") < out.index("Configuration:")


def test_no_options_heading_without_default_records(runner):
    @click.command(add_help_option=False)
    @click.option("--config", help_section="Configuration", help="Config file.")
    @click.option("--secret", hidden=True)
    def cli(config, secret):
        pass

    result = runner.invoke(cli, [], catch_exceptions=False)
    assert result.exit_code == 0
    with click.Context(cli, info_name="cli") as ctx:
        out = cli.get_help(ctx)
    assert "Options:" not in out
    assert "--secret" not in out
    # get_help() strips the trailing newline.
    assert out.endswith("Configuration:\n  --config TEXT  Config file.")


def test_group_sections_then_commands(runner):
    @click.group()
    @click.option("--config", help_section="Configuration", help="Config file.")
    def main(config):
        pass

    @main.command()
    def run():
        """Run the thing."""

    out = _help(runner, main)
    assert "Options:\n  --help  Show this message and exit.\n" in out
    assert "Configuration:\n  --config TEXT  Config file.\n" in out
    assert "Commands:\n  run  Run the thing.\n" in out
    assert (
        out.index("Options:")
        < out.index("Configuration:")
        < out.index("Commands:")
    )


def test_section_names_case_sensitive(runner):
    @click.command()
    @click.option("--one", help_section="net", help="One.")
    @click.option("--two", help_section="Net", help="Two.")
    def cli(one, two):
        pass

    out = _help(runner, cli)
    assert "net:\n  --one TEXT  One.\n" in out
    assert "Net:\n  --two TEXT  Two.\n" in out
    assert out.index("net:") < out.index("Net:")


def test_alignment_computed_per_section(runner):
    @click.command()
    @click.option(
        "--a-very-long-option-name", help_section="Long", help="Long one."
    )
    def cli(a_very_long_option_name):
        pass

    out = _help(runner, cli)
    # The default section only contains --help, so it is not padded to the
    # width of the long option in the other section.
    assert "\n  --help  Show this message and exit.\n" in out
    assert re.search(r"Long:\n  --a-very-long-option-name TEXT  Long one\.\n", out)


def test_argument_help_section_does_not_create_heading(runner):
    @click.command()
    @click.argument("name", help_section="Inputs")
    @click.option("--flag", is_flag=True, help_section="Switches", help="A flag.")
    def cli(name, flag):
        click.echo(f"{name}:{flag}")

    out = _help(runner, cli)
    assert "Inputs:" not in out
    assert "Switches:\n  --flag  A flag.\n" in out

    result = runner.invoke(cli, ["bob", "--flag"])
    assert result.exit_code == 0
    assert result.output == "bob:True\n"


def test_parsing_unaffected_by_help_section(runner):
    @click.command()
    @click.option("--host", help_section="Network", default="localhost")
    @click.option("--port", type=int, help_section="Network", default=80)
    @click.option("--verbose", is_flag=True)
    def cli(host, port, verbose):
        click.echo(f"{host}:{port}:{verbose}")

    result = runner.invoke(cli, ["--port", "8080", "--verbose", "--host", "h"])
    assert result.exit_code == 0
    assert result.output == "h:8080:True\n"

    result = runner.invoke(cli, ["--port", "notanint"])
    assert result.exit_code == 2
    assert "Invalid value for '--port'" in result.output


def test_no_help_section_output_unchanged(runner):
    @click.command()
    @click.option("--name", help="The name.")
    @click.option("--count", type=int, help="A count.")
    def cli(name, count):
        pass

    out = _help(runner, cli)
    assert out == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --name TEXT      The name.\n"
        "  --count INTEGER  A count.\n"
        "  --help           Show this message and exit.\n"
    )


def test_preconfigured_decorators_accept_help_section(runner):
    @click.command()
    @click.version_option("1.0", help_section="Meta")
    @click.password_option(help_section="Auth")
    def cli(password):
        pass

    out = _help(runner, cli)
    assert "Meta:\n  --version" in out
    assert "Auth:\n  --password TEXT" in out
    assert out.index("Options:") < out.index("Meta:") < out.index("Auth:")
    opts_block = out[out.index("Options:") : out.index("Meta:")]
    assert "--help" in opts_block
    assert "--version" not in opts_block


def test_help_section_attribute_on_custom_help_option_names(runner):
    @click.command(context_settings={"help_option_names": ["-h", "--halp"]})
    @click.option("--x", help_section="Extra", help="X.")
    def cli(x):
        pass

    out = _help(runner, cli, ["-h"])
    assert out.index("Options:") < out.index("Extra:")
    opts_block = out[out.index("Options:") : out.index("Extra:")]
    assert "-h, --halp" in opts_block
    assert "--x" not in opts_block
