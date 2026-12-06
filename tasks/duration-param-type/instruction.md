# Add a `click.Duration` parameter type for human-friendly durations

CLI tools often take time spans such as timeouts, intervals, retention periods and TTLs. Today users must either accept a plain number with a fixed unit (`--timeout-seconds 5400`) or write their own `ParamType` to parse strings like `1h30m`. This change adds a built-in `click.Duration` type. It converts strings such as `"2h"`, `"1h30m"` or `"1.5d"` into `datetime.timedelta` objects, with optional lower and upper bounds.

## Public API

Add a new class `Duration` to `src/click/types.py` and export it from the top-level package as `click.Duration`, next to the other types in `src/click/__init__.py`.

```
class Duration(ParamType[datetime.timedelta]):
    name = "duration"

    def __init__(
        self,
        default_unit: str | None = "s",
        min: datetime.timedelta | None = None,
        max: datetime.timedelta | None = None,
    ) -> None: ...
```

- `default_unit`: the unit applied to a bare number with no unit. Must be one of `"w"`, `"d"`, `"h"`, `"m"`, `"s"`, `"ms"`, or `None`. The default is `"s"`. With `None`, bare numbers are rejected.
- `min`: an inclusive lower bound, or `None` for no lower bound.
- `max`: an inclusive upper bound, or `None` for no upper bound.
- The constructor arguments are stored unchanged on the instance as the attributes `default_unit`, `min` and `max`.
- `name` is `"duration"`.
- `get_metavar(param, ctx)` returns `"DURATION"`.
- `to_info_dict()` returns the base info dict plus the keys `"default_unit"`, `"min"` and `"max"`, holding the stored attribute values. Example:
  `{"param_type": "Duration", "name": "duration", "default_unit": "s", "min": None, "max": None}`
- `repr(Duration())` returns `"Duration"`.

## Units

| Unit | Meaning      |
|------|--------------|
| `w`  | weeks        |
| `d`  | days         |
| `h`  | hours        |
| `m`  | minutes      |
| `s`  | seconds      |
| `ms` | milliseconds |

The descending order of units is `w`, `d`, `h`, `m`, `s`, `ms`.

## Behaviour

1. **Constructor validation.** If `default_unit` is not `None` and is not exactly one of the six lowercase unit strings, the constructor raises a plain `ValueError` with this message:
   `Invalid default_unit {default_unit!r}. Valid units are: w, d, h, m, s, ms.`
   This is not a click exception.

2. **`None` input.** `None` is never passed to `convert`. Calling the type with `None` returns `None`, as for every `ParamType`.

3. **`timedelta` input.** If the value is already a `datetime.timedelta` (including subclasses), parsing is skipped. The bounds check in rule 11 still applies. If the value is within bounds, the same object is returned unchanged. Negative timedeltas are allowed unless they violate `min`.

4. **Other non-string input.** Any value that is neither a `str` nor a `timedelta` is first converted with `str()` and then parsed as a string. For example, the integer `30` is parsed as `"30"`.

5. **Normalisation.** Leading and trailing whitespace is stripped. Matching of units is case-insensitive, so `"1H30M"`, `" 1h30m "` and `"2MS"` are all valid. Error messages always show the original value as passed, before stripping or lowercasing.

6. **Number syntax.** A number is one or more ASCII digits, optionally followed by `.` and one or more ASCII digits. Valid examples: `5`, `1.5`, `007`.
   The following are not valid numbers:
   - a sign (`-5`, `+5`);
   - exponent notation (`1e3`);
   - a leading or trailing dot (`.5`, `5.`);
   - underscores (`1_000`).

7. **Empty input.** If the stripped string is empty, conversion fails with the invalid-format message:
   `{value!r} is not a valid duration.`

8. **Bare number.** If the whole stripped string is a single number with no unit:
   - If `default_unit` is not `None`, the number is interpreted in that unit. For example, `"90"` with the default `"s"` is `timedelta(seconds=90)`, and `"2"` with `default_unit="h"` is `timedelta(hours=2)`.
   - If `default_unit` is `None`, conversion fails with:
     `{value!r} is not a valid duration: a unit is required.`

9. **Segment syntax.** Any other string must consist entirely of one or more segments placed back to back, with nothing between them, not even whitespace.
   - Each segment is a number (rule 6) immediately followed by a *unit token*.
   - The unit token is the maximal run of ASCII letters following the number. For example, `"1ms"` gives the token `ms`, `"1m5s"` gives the tokens `m` and `s`, and `"1hm"` gives the single token `hm`.
   - If the string does not match this shape, conversion fails with `{value!r} is not a valid duration.`
   - Examples that fail this way: `"h"`, `"1h30"`, `"1h 30m"`, `"1,5h"`, `"-1h"`, `"1h-"`, `"abc"`.

10. **Segment validation.** Segments are checked from left to right, and the first problem found is reported. For each segment, the checks below are applied in this order:
    1. **Unknown unit.** If the lowercased token is not a known unit, conversion fails with:
       `{value!r} is not a valid duration: unknown unit {unit!r}. Valid units are: w, d, h, m, s, ms.`
       Here `{unit}` is the token as it appeared in the input, without lowercasing.
    2. **Repeated unit.** If the unit already appeared in an earlier segment, conversion fails with:
       `{value!r} is not a valid duration: unit {unit!r} is used more than once.`
       Here `{unit}` is the lowercased unit.
    3. **Misordered unit.** If the unit is not strictly smaller in the descending order than the unit of the previous segment, conversion fails with:
       `{value!r} is not a valid duration: units must be in descending order (w, d, h, m, s, ms).`

    Examples:
    - `"1h1h"` reports the repeated unit.
    - `"30m1h"` reports misordering.
    - `"1x"` reports unknown unit `'x'`.
    - `"1m1h1m"` reports misordering, which is found at the second segment.

11. **Result.** The result is the sum of all segments, each converted to a `datetime.timedelta` in its unit. Fractional values are allowed in any unit, and `timedelta` rounds the total to microseconds.
    - `"1.5d"` is `timedelta(days=1, hours=12)`.
    - `"1h30m"` is `timedelta(hours=1, minutes=30)`.
    - `"1w2d3h4m5s6ms"` is `timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5, milliseconds=6)`.

    If the value is too large to be represented as a `timedelta`, conversion fails with `{value!r} is not a valid duration.` instead of raising `OverflowError`.

12. **Bounds.** The bounds are checked after parsing, and also for values passed in as `timedelta`.
    - Both bounds are inclusive: a value equal to `min` or `max` is accepted.
    - A value below `min` or above `max` fails with:
      `{value} is not in the range {range}.`
      Here `{value}` is `str()` of the resulting `timedelta`.
    - `{range}` takes one of these forms, where each bound is formatted with `str()`:
      - only `min` is set: `x>={min}`
      - only `max` is set: `x<={max}`
      - both are set: `{min}<=x<={max}`
    - Example: `Duration(min=timedelta(seconds=1), max=timedelta(hours=1))` given `"2h"` fails with `2:00:00 is not in the range 0:00:01<=x<=1:00:00.`

13. **Exception type.** Every conversion failure is raised through `self.fail(...)`, so it is a `click.BadParameter` carrying the given `param` and `ctx`. When used on the command line, click's normal usage-error output applies. For example:
    `Error: Invalid value for '--timeout': '5x' is not a valid duration: unknown unit 'x'. Valid units are: w, d, h, m, s, ms.`
    Only rule 1 raises `ValueError`.

14. **Context-free use.** Conversion must work when `param` and `ctx` are `None`, for example in prompts or when calling `Duration()("1h")` directly.

15. **No changes elsewhere.** Nothing outside `click.Duration` changes:
    - `convert_type` does not map `datetime.timedelta` to `Duration`.
    - Option help-text range rendering is not modified.
    - All existing types, exports and behaviour stay exactly as they are when `Duration` is not used.

## Examples

```python
from datetime import timedelta
import click

@click.command()
@click.option("--timeout", type=click.Duration(max=timedelta(hours=2)), default="30s")
def cli(timeout):
    click.echo(repr(timeout))
```

```
$ cli --timeout 1h30m
datetime.timedelta(seconds=5400)
$ cli
datetime.timedelta(seconds=30)
$ cli --timeout 3h
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--timeout': 3:00:00 is not in the range x<=2:00:00.
```

```python
>>> click.Duration()(" 1.5D ")
datetime.timedelta(days=1, seconds=43200)
>>> click.Duration(default_unit="m")("5")
datetime.timedelta(seconds=300)
>>> click.Duration(default_unit=None)("5")
Traceback (most recent call last):
  ...
click.exceptions.BadParameter: '5' is not a valid duration: a unit is required.
```
