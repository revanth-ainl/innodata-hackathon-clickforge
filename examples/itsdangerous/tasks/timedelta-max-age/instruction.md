# Accept `datetime.timedelta` for `max_age` in `TimestampSigner` and `TimedSerializer`

Callers often keep expiry windows as `datetime.timedelta` values, such as `timedelta(days=7)` in a config file. Today they must remember to call `int(td.total_seconds())` before passing the value to itsdangerous. If they forget, they get confusing comparison errors. A negative `max_age` is also accepted silently, and it makes every signature look expired. This feature lets `max_age` be a `timedelta` and validates `max_age` up front. All normalization goes through one overridable hook.

## Public API

All changes are in `src/itsdangerous/timed.py`. No new top-level names are exported from `itsdangerous`.

1. New method on `TimestampSigner`:

   ```python
   def max_age_to_seconds(self, max_age: int | datetime.timedelta | None) -> int | None
   ```

   It is a regular instance method, so subclasses can override it. It returns `None` or a plain, non-negative `int` number of seconds.

2. The `max_age` parameter changes from `int | None` to `int | datetime.timedelta | None`, still defaulting to `None`, in:
   - `TimestampSigner.unsign`, including both `typing.overload` signatures
   - `TimestampSigner.validate`
   - `TimedSerializer.loads`
   - `TimedSerializer.loads_unsafe`

   No other parameters, defaults or return types change. Update the docstrings to mention that a `timedelta` is accepted and add a `.. versionchanged:: 2.3` note.

## Behaviour

1. **`None`:** `max_age_to_seconds(None)` returns `None`, and no age check is performed. This is the current behaviour.
2. **`bool` is rejected:** `True` and `False` raise `TypeError`, even though `bool` is a subclass of `int`. This check happens before the `int` check.
3. **`int`:** Instances of `int`, including subclasses other than `bool`, are accepted.
   - A negative value raises `ValueError`.
   - Otherwise the method returns the value as a plain `int`.
   - `0` is valid.
4. **`timedelta`:** Instances of `datetime.timedelta`, including subclasses, are accepted.
   - Negativity is judged on the original timedelta, before truncation. If `max_age < timedelta(0)`, `ValueError` is raised. For example, `timedelta(microseconds=-1)` is negative.
   - Otherwise the method returns `int(max_age.total_seconds())`, so fractional seconds are truncated. For example, `timedelta(seconds=10, milliseconds=900)` becomes `10`.
   - `timedelta(0)` and `timedelta(milliseconds=500)` are valid and both normalize to `0`.
5. **Any other type raises `TypeError`.** This includes `float`, `str` and `decimal.Decimal`.
6. **Exact error messages.** `{max_age!r}` is the original argument and `{type_name}` is `type(max_age).__name__`.
   - Negative value: `ValueError` with the message `"max_age must not be negative, got {max_age!r}"`. For example: `max_age must not be negative, got -5` and `max_age must not be negative, got datetime.timedelta(days=-1, seconds=86399)`.
   - Wrong type: `TypeError` with the message `"max_age must be an int, a datetime.timedelta, or None, not {type_name}"`. For example: `max_age must be an int, a datetime.timedelta, or None, not bool` and `... not float`.

   These are plain built-in exceptions, not `itsdangerous.BadSignature` subclasses.
7. **Normalization happens first.** `TimestampSigner.unsign` calls `self.max_age_to_seconds(max_age)` before anything else. That is before calling `Signer.unsign`, before checking the signature and before parsing the timestamp. An invalid `max_age` therefore raises `ValueError` or `TypeError` even if the signed value is tampered or malformed. The age check uses only the normalized integer.
8. **Expiry rules and messages are unchanged, with integer seconds.** Here `max_age` is the normalized integer and `age = self.get_timestamp() - ts_int`.
   - If `age > max_age`, `itsdangerous.SignatureExpired` is raised with the message `f"Signature age {age} > {max_age} seconds"`, plus `payload` and `date_signed` as today. With `max_age=timedelta(minutes=5)` the message reads `Signature age 301 > 300 seconds`, not `0:05:00`.
   - If `age < 0`, `itsdangerous.SignatureExpired` is raised with `f"Signature age {age} < 0 seconds"`, as today.
9. **`validate`:** `TimestampSigner.validate` still returns `True` or `False` for signature and expiry outcomes. The `ValueError` or `TypeError` from an invalid `max_age` is not caught and propagates to the caller.
10. **`TimedSerializer.loads`:** An invalid `max_age` raises `ValueError` or `TypeError` immediately. No further signers are tried and the error is not converted to `BadSignature`. A valid `timedelta` behaves the same as the equivalent integer, including the existing rule that `SignatureExpired` is re-raised without trying fallback signers.
11. **`TimedSerializer.loads_unsafe`:** It accepts a `timedelta` the same way. An invalid `max_age` raises `ValueError` or `TypeError` instead of returning `(False, ...)`.
12. **Overriding the hook.** A subclass may override `max_age_to_seconds`. `unsign` uses whatever the override returns as the effective limit, with `None` meaning no age check. `validate`, `loads` and `loads_unsafe` reach the hook through `unsign`.

## Examples

```python
from datetime import timedelta
from itsdangerous import TimestampSigner, SignatureExpired

class FixedSigner(TimestampSigner):
    now = 1_000_000
    def get_timestamp(self):
        return self.now

s = FixedSigner("secret-key")
token = s.sign("hello")

s.now += 300
print(s.unsign(token, max_age=timedelta(minutes=5)))   # b'hello'

s.now += 1
try:
    s.unsign(token, max_age=timedelta(minutes=5))
except SignatureExpired as e:
    print(e)                                           # Signature age 301 > 300 seconds

print(s.max_age_to_seconds(timedelta(seconds=10, milliseconds=900)))  # 10
```

```python
from itsdangerous import URLSafeTimedSerializer
from datetime import timedelta

ser = URLSafeTimedSerializer("secret-key")
data = ser.dumps({"id": 1})
ser.loads(data, max_age=timedelta(days=1))   # {'id': 1}
ser.loads(data, max_age=-1)                  # ValueError: max_age must not be negative, got -1
ser.loads(data, max_age=True)                # TypeError: max_age must be an int, a datetime.timedelta, or None, not bool
```

## Compatibility

When `max_age` is `None` or a non-negative `int`, behaviour must be exactly the same as before. This covers return values, raised exception types, messages, `payload` and `date_signed`, as well as fallback-signer handling in `TimedSerializer`. The only intentional changes for existing callers are these:

- Negative integers now raise `ValueError` instead of making every signature expire.
- Non-int, non-timedelta values such as `float` and `bool` now raise `TypeError`.

Signing (`sign`, `dumps`) and the token format do not change.
