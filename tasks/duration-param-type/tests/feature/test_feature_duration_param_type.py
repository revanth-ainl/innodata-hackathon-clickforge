from datetime import timedelta

import pytest

import click
from click.testing import CliRunner


def _fail_message(dtype, value):
    with pytest.raises(click.BadParameter) as exc_info:
        dtype(value)
    return exc_info.value.message


def test_public_attributes_metadata_and_info_dict():
    from click import Duration

    d = Duration()
    assert d.name == "duration"
    assert repr(d) == "Duration"
    assert d.default_unit == "s"
    assert d.min is None
    assert d.max is None
    assert d.to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "default_unit": "s",
        "min": None,
        "max": None,
    }

    lo = timedelta(seconds=1)
    hi = timedelta(hours=1)
    d2 = Duration(default_unit=None, min=lo, max=hi)
    assert d2.default_unit is None
    assert d2.min is lo
    assert d2.max is hi
    info = d2.to_info_dict()
    assert info["default_unit"] is None
    assert info["min"] == lo
    assert info["max"] == hi

    @click.command()
    @click.option("--timeout", type=Duration())
    def cli(timeout):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "--timeout DURATION" in result.output


@pytest.mark.parametrize("unit", ["H", "sec", "", "us", "MS", "x"])
def test_constructor_rejects_invalid_default_unit(unit):
    from click import Duration

    with pytest.raises(ValueError) as exc_info:
        Duration(default_unit=unit)

    assert not isinstance(exc_info.value, click.ClickException)
    assert str(exc_info.value) == (
        f"Invalid default_unit {unit!r}. Valid units are: w, d, h, m, s, ms."
    )


@pytest.mark.parametrize("unit", ["w", "d", "h", "m", "s", "ms", None])
def test_constructor_accepts_valid_default_units(unit):
    from click import Duration

    assert Duration(default_unit=unit).default_unit == unit


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2h", timedelta(hours=2)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("1.5d", timedelta(days=1, hours=12)),
        (" 1.5D ", timedelta(days=1, hours=12)),
        ("1H30M", timedelta(hours=1, minutes=30)),
        (" 1h30m ", timedelta(hours=1, minutes=30)),
        ("2MS", timedelta(milliseconds=2)),
        ("1ms", timedelta(milliseconds=1)),
        ("1m5s", timedelta(minutes=1, seconds=5)),
        ("007s", timedelta(seconds=7)),
        ("3w", timedelta(weeks=3)),
        (
            "1w2d3h4m5s6ms",
            timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5, milliseconds=6),
        ),
    ],
)
def test_parses_valid_durations(value, expected):
    from click import Duration

    result = Duration()(value)
    assert isinstance(result, timedelta)
    assert result == expected


def test_bare_numbers_and_default_unit():
    from click import Duration

    assert Duration()("90") == timedelta(seconds=90)
    assert Duration()("1.5") == timedelta(seconds=1.5)
    assert Duration(default_unit="h")("2") == timedelta(hours=2)
    assert Duration(default_unit="m")("5") == timedelta(seconds=300)
    assert Duration(default_unit="ms")("250") == timedelta(milliseconds=250)
    # non-string input goes through str()
    assert Duration()(30) == timedelta(seconds=30)
    assert Duration(default_unit="m")(2) == timedelta(minutes=2)

    assert _fail_message(Duration(default_unit=None), "5") == (
        "'5' is not a valid duration: a unit is required."
    )
    assert _fail_message(Duration(default_unit=None), " 5 ") == (
        "' 5 ' is not a valid duration: a unit is required."
    )
    # units still work without a default unit
    assert Duration(default_unit=None)("5m") == timedelta(minutes=5)


def test_timedelta_input_passthrough_and_bounds():
    from click import Duration

    td = timedelta(minutes=10)
    assert Duration()(td) is td

    neg = timedelta(seconds=-5)
    assert Duration()(neg) is neg

    class MyDelta(timedelta):
        pass

    sub = MyDelta(seconds=3)
    assert Duration()(sub) is sub

    d = Duration(max=timedelta(hours=1))
    assert _fail_message(d, timedelta(hours=2)) == (
        "2:00:00 is not in the range x<=1:00:00."
    )
    d = Duration(min=timedelta(0))
    assert _fail_message(d, timedelta(seconds=-1)) == (
        "-1 day, 23:59:59 is not in the range x>=0:00:00."
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "h",
        "1h30",
        "1h 30m",
        "1,5h",
        "-1h",
        "1h-",
        "abc",
        "-5",
        "+5",
        "1e3",
        ".5",
        "5.",
        "1_000",
        ".5h",
        "5.h",
    ],
)
def test_invalid_format_message(value):
    from click import Duration

    assert _fail_message(Duration(), value) == f"{value!r} is not a valid duration."


def test_unknown_unit_message_preserves_original_case():
    from click import Duration

    suffix = "Valid units are: w, d, h, m, s, ms."
    assert _fail_message(Duration(), "1x") == (
        f"'1x' is not a valid duration: unknown unit 'x'. {suffix}"
    )
    assert _fail_message(Duration(), " 1X ") == (
        f"' 1X ' is not a valid duration: unknown unit 'X'. {suffix}"
    )
    # maximal run of letters forms the token
    assert _fail_message(Duration(), "1hm") == (
        f"'1hm' is not a valid duration: unknown unit 'hm'. {suffix}"
    )
    # first problem reported, left to right
    assert _fail_message(Duration(), "1h2Sec3x") == (
        f"'1h2Sec3x' is not a valid duration: unknown unit 'Sec'. {suffix}"
    )


def test_repeated_and_misordered_units():
    from click import Duration

    assert _fail_message(Duration(), "1h1h") == (
        "'1h1h' is not a valid duration: unit 'h' is used more than once."
    )
    assert _fail_message(Duration(), "1H1h") == (
        "'1H1h' is not a valid duration: unit 'h' is used more than once."
    )
    order_msg = "units must be in descending order (w, d, h, m, s, ms)."
    assert _fail_message(Duration(), "30m1h") == (
        f"'30m1h' is not a valid duration: {order_msg}"
    )
    assert _fail_message(Duration(), "1m1h1m") == (
        f"'1m1h1m' is not a valid duration: {order_msg}"
    )
    assert _fail_message(Duration(), "1s1ms1m") == (
        f"'1s1ms1m' is not a valid duration: {order_msg}"
    )
    # repeated check comes before ordering check
    assert _fail_message(Duration(), "1h2m1h") == (
        "'1h2m1h' is not a valid duration: unit 'h' is used more than once."
    )


def test_bounds_inclusive_and_range_messages():
    from click import Duration

    lo = timedelta(seconds=1)
    hi = timedelta(hours=1)
    both = Duration(min=lo, max=hi)
    assert both("1s") == lo
    assert both("1h") == hi
    assert both("60m") == hi
    assert _fail_message(both, "2h") == (
        "2:00:00 is not in the range 0:00:01<=x<=1:00:00."
    )
    assert _fail_message(both, "500ms") == (
        "0:00:00.500000 is not in the range 0:00:01<=x<=1:00:00."
    )
    assert _fail_message(Duration(min=lo), "0") == (
        "0:00:00 is not in the range x>=0:00:01."
    )
    assert _fail_message(Duration(max=timedelta(days=1)), "2d") == (
        "2 days, 0:00:00 is not in the range x<=1 day, 0:00:00."
    )


def test_overflow_reports_invalid_duration():
    from click import Duration

    value = "999999999999w"
    assert _fail_message(Duration(), value) == f"{value!r} is not a valid duration."
    assert _fail_message(Duration(default_unit="w"), "999999999999") == (
        "'999999999999' is not a valid duration."
    )


def test_context_free_use_and_none():
    from click import Duration

    d = Duration()
    assert d(None) is None
    assert d("1h") == timedelta(hours=1)
    assert d.convert("1h", None, None) == timedelta(hours=1)
    with pytest.raises(click.BadParameter) as exc_info:
        d.convert("5x", None, None)
    assert exc_info.value.param is None
    assert exc_info.value.ctx is None


def test_command_line_integration(runner):
    from click import Duration

    @click.command()
    @click.option("--timeout", type=Duration(max=timedelta(hours=2)), default="30s")
    def cli(timeout):
        click.echo(repr(timeout))

    result = runner.invoke(cli, ["--timeout", "1h30m"])
    assert result.exit_code == 0, result.output
    assert result.output == "datetime.timedelta(seconds=5400)\n"

    result = runner.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "datetime.timedelta(seconds=30)\n"

    result = runner.invoke(cli, ["--timeout", "3h"])
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--timeout': "
        "3:00:00 is not in the range x<=2:00:00." in result.output
    )

    result = runner.invoke(cli, ["--timeout", "5x"])
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--timeout': '5x' is not a valid duration: "
        "unknown unit 'x'. Valid units are: w, d, h, m, s, ms." in result.output
    )


def test_existing_number_range_types_unchanged():
    from click import Duration

    # Using Duration must not affect existing range types.
    Duration(min=timedelta(seconds=1))

    ir = click.IntRange(min=0, max=5)
    assert ir.min == 0
    assert ir.max == 5
    assert ir("3") == 3
    with pytest.raises(click.BadParameter):
        ir("-1")
    assert ir.to_info_dict()["min"] == 0

    fr = click.FloatRange(min=1.5)
    assert fr.min == 1.5
    assert fr("2.0") == 2.0
    with pytest.raises(click.BadParameter):
        fr("1.0")

    clamped = click.IntRange(min=10, clamp=True)
    assert clamped("3") == 10
