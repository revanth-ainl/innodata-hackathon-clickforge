# Report which secret key verified a signature

`Signer` supports key rotation: `secret_keys` lists keys from oldest to newest, the newest key signs, and any key in the list can verify. Today there is no way to find out which key verified a value. To retire an old key safely, an application needs to detect values that are still signed with an old key and re-sign them with the newest key before that old key is removed. This feature adds two methods to `Signer` that report this.

## Public API

Add two public methods to `itsdangerous.signer.Signer`. `Signer` is already exported as `itsdangerous.Signer`, and no new top-level exports are needed.

```python
def unsign_with_key_index(self, signed_value: str | bytes) -> tuple[bytes, int]: ...
def needs_rotation(self, signed_value: str | bytes) -> bool: ...
```

- `unsign_with_key_index(signed_value)` verifies `signed_value` the same way `unsign` does. It returns a tuple `(value, key_index)`:
  - `value` is the unsigned payload as `bytes`.
  - `key_index` is an `int`: the position in `self.secret_keys` of the key that verified the signature. Index `0` is the oldest key and `len(self.secret_keys) - 1` is the newest.
- `needs_rotation(signed_value)` returns `True` if `signed_value` is validly signed by a key other than the newest one. It returns `False` if the value is validly signed by the newest key.

Both methods accept `str` or `bytes`. A `str` argument is encoded the same way as in `unsign`, using `want_bytes`. Both methods should have docstrings that include a `.. versionadded:: 2.3` note.

Refactor the key-matching loop into a single internal helper that returns the index of the matching key, or `None` if no key matches. `verify_signature`, `unsign`, `validate` and `unsign_with_key_index` must all use this helper, so the matching logic exists in only one place.

## Behaviour

1. Keys are tried from newest to oldest, the same order `verify_signature` uses today. The first key that verifies the signature is the one reported.
2. If the same key appears more than once in `secret_keys`, the highest (newest) index among the matching entries is reported. For example, with `secret_keys == [b"a", b"a"]`, a value signed with `b"a"` reports `key_index == 1`.
3. If there is only one key, a valid value always reports `key_index == 0`, and `needs_rotation` returns `False`.
4. `needs_rotation(signed_value)` is equivalent to `unsign_with_key_index(signed_value)[1] != len(self.secret_keys) - 1`.
5. If `signed_value` does not contain `self.sep`, `unsign_with_key_index` raises `itsdangerous.BadSignature` with the message `f"No {self.sep!r} found in value"`. With the default separator, the message is exactly `No b'.' found in value`.
6. The value is split on the last occurrence of `self.sep` (`rsplit(self.sep, 1)`), exactly as in `unsign`.
7. If no key verifies the signature, `unsign_with_key_index` raises `itsdangerous.BadSignature` with the message `f"Signature {sig!r} does not match"`. Here `sig` is the raw signature bytes after the separator, for example `Signature b'abc' does not match`. The exception's `payload` attribute must be set to the unsigned `value` bytes. This error is also raised when the signature is not valid base64, because that case counts as "no key matches".
8. `needs_rotation` does not catch errors. Any `BadSignature` raised by rule 5 or rule 7 propagates to the caller with the same message and payload. `needs_rotation` never returns a bool for an invalid or unsigned value.
9. `verify_signature(value, sig)` still returns `bool`. It returns `True` if some key matches, and `False` if no key matches or the signature cannot be base64-decoded. It never raises for a bad signature.
10. `unsign` still returns only `bytes`, and `validate` still returns only `bool`. Their error messages, exception types and `payload` values are unchanged.
11. Subclasses inherit both methods unchanged. The new methods use the base `Signer` separator and signature check. They do not perform any additional subclass-specific parsing, such as timestamp checking in `TimestampSigner`.

## Examples

```python
from itsdangerous import Signer

old = Signer("old-key")
rotated = Signer(["old-key", "new-key"])

stale = old.sign("hello")
rotated.unsign_with_key_index(stale)
# (b'hello', 0)
rotated.needs_rotation(stale)
# True

fresh = rotated.sign("hello")
rotated.unsign_with_key_index(fresh)
# (b'hello', 1)
rotated.needs_rotation(fresh)
# False
```

```python
from itsdangerous import BadSignature, Signer

s = Signer(["old-key", "new-key"])

s.needs_rotation("no-separator-here")
# raises BadSignature: No b'.' found in value

s.unsign_with_key_index("hello.abc")
# raises BadSignature: Signature b'abc' does not match   (exc.payload == b'hello')
```

## Compatibility

Code that does not call the new methods must see no change. Signing output, `sign`, `get_signature`, `derive_key`, `verify_signature`, `unsign` and `validate` must keep their current signatures, return types, return values, exception types and exception messages. The same applies to all subclasses and serializers built on `Signer`.
