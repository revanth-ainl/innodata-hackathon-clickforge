# Limit the size of loaded payloads to prevent decompression bombs

`URLSafeSerializer` and `URLSafeTimedSerializer` zlib-compress large payloads. When loading, they call `zlib.decompress` with no size bound. A signed token that is a few kilobytes long can inflate to hundreds of megabytes or more in memory. This can happen if a secret key leaks, or if an application signs attacker-influenced data that compresses extremely well. Applications that load tokens from untrusted sources need a way to cap how large a payload may become before it reaches the data serializer.

This feature adds an opt-in limit on the size of the raw bytes handed to the data serializer. For compressed tokens, the limit is enforced during decompression, so an oversized payload is never fully inflated in memory.

## Public API

1. `itsdangerous.Serializer.__init__` gains a new keyword argument:

   ```
   max_payload_size: int | None = None
   ```

   - It is added after `fallback_signers` in the real `__init__` signature and in every `@t.overload` of `__init__`.
   - It is inherited unchanged by all subclasses: `TimedSerializer`, `URLSafeSerializer`, `URLSafeTimedSerializer`, and any user subclass.

2. `Serializer` gains a new class attribute:

   ```
   #: The default maximum size, in bytes, of a payload passed to the data
   #: serializer when loading. ``None`` means unlimited.
   default_max_payload_size: int | None = None
   ```

3. Each serializer instance exposes the resolved limit as the instance attribute `max_payload_size: int | None`.

4. No new names are exported from the `itsdangerous` package. The exception used is the existing `itsdangerous.BadPayload` (`itsdangerous.exc.BadPayload`).

5. Document the new parameter in the `Serializer` class docstring. Add a `.. versionchanged:: 2.3` note: "Added the ``max_payload_size`` parameter and ``default_max_payload_size`` attribute."

## Behaviour

1. **Resolution.** If `max_payload_size` is `None` (or not passed), the instance uses the class attribute `default_max_payload_size`. Otherwise it uses the passed value. The resolved value is stored on `self.max_payload_size`. A subclass can therefore set `default_max_payload_size = 4096` to impose a limit on all of its instances. An explicit argument always takes precedence over the class attribute.

2. **Validation at construction.** The resolved value must be either `None` or an `int` that is strictly greater than zero.
   - The following all raise `ValueError` from `__init__`:
     - zero;
     - negative integers;
     - `bool` values (`True`/`False`), even though `bool` subclasses `int`;
     - any non-`int` type, such as `10.0` or `"10"`.
   - The message is exactly:

     ```
     max_payload_size must be a positive integer or None.
     ```

   - The same validation and the same message apply when the invalid value comes from `default_max_payload_size`.

3. **Unlimited by default.** When the resolved limit is `None`, every method must behave exactly as in itsdangerous 2.2.0. This covers:
   - `dumps`, `loads`, `load_payload`, `loads_unsafe`, and the timed and URL-safe variants;
   - return values, exception types, exception messages, and `original_error` values;
   - decompression results for well-formed and malformed tokens.

4. **Check in `Serializer.load_payload`.** When a limit is set:
   - `load_payload` compares `len(payload)` with the limit before calling the data serializer's `loads`. Here `payload` is the bytes argument, before any UTF-8 decoding for text serializers.
   - If `len(payload) > max_payload_size`, it raises `itsdangerous.BadPayload` with exactly this message, where `{max_payload_size}` is the integer limit:

     ```
     Payload exceeds the maximum allowed size of {max_payload_size} bytes.
     ```

   - The `original_error` of this exception is `None`.
   - The data serializer is not called.
   - The check applies even when the `serializer` override argument is passed to `load_payload`.

5. **Exact limit is accepted.** A payload whose length equals `max_payload_size` is accepted and loaded normally. Only payloads strictly larger than the limit are rejected.

6. **URL-safe serializers (`URLSafeSerializerMixin.load_payload`).** When a limit is set, the steps run in this order:
   1. The leading `.` compression marker is stripped as today, and the remainder is base64-decoded. If decoding fails, the existing `BadPayload` is raised as today: message `"Could not base64 decode the payload because of an exception"`, with `original_error` set.
   2. If the base64-decoded bytes are longer than `max_payload_size`, `BadPayload` is raised with the message from rule 4. This applies to both compressed and uncompressed tokens.
   3. For compressed tokens, decompression must use `zlib.decompressobj()` with a `max_length` bound, so that at most `max_payload_size + 1` bytes of output are ever produced.
      - If the stream would decompress to more than `max_payload_size` bytes, `BadPayload` is raised with the message from rule 4. This includes the case where output reached the bound and input remains unconsumed (`unconsumed_tail` is non-empty).
      - The full inflated data must never be materialised.
   4. If the compressed data is malformed, raise `BadPayload` with the existing message `"Could not zlib decompress the payload before decoding the payload"` and the underlying exception as `original_error`. This covers both a `zlib.error` and a stream that ends before the end-of-stream marker (truncated or incomplete).
   5. The resulting bytes are passed to the base `load_payload`, which applies rule 4 again (always satisfied at this point).

   When no limit is set, the URL-safe load path is unchanged from 2.2.0.

7. **Signature checks come first.** In `loads` (and `TimedSerializer.loads`), the signature and `max_age` are verified before `load_payload` runs, exactly as today. As a result:
   - A tampered token raises `BadSignature`, regardless of payload size.
   - An expired token raises `SignatureExpired`, regardless of payload size.
   - The size check only applies to tokens whose signature has been verified.
   - A validly signed token that exceeds the limit raises `BadPayload` from `loads`.

8. **`loads_unsafe` never fails.** `loads_unsafe` and `load_unsafe`, including the `TimedSerializer` variants, must return `(False, None)` instead of raising when the payload exceeds `max_payload_size`. This holds both when the signature is invalid and when the signature is valid but the payload is over the limit. All other `loads_unsafe` behaviour, including the handling of other `BadPayload` errors, is unchanged.

9. **Dumping is not limited.** `dumps`, `dump`, and `dump_payload` never check `max_payload_size`. A serializer may produce tokens that it would itself refuse to load.

## Examples

```python
from itsdangerous import Serializer, BadPayload

s = Serializer("secret-key", max_payload_size=8)
token = s.dumps({"a": 1})       # payload is b'{"a": 1}', exactly 8 bytes
print(s.loads(token))
# {'a': 1}

strict = Serializer("secret-key", max_payload_size=7)
try:
    strict.loads(token)
except BadPayload as e:
    print(e)
# Payload exceeds the maximum allowed size of 7 bytes.

print(strict.loads_unsafe(token))
# (False, None)
```

```python
from itsdangerous import URLSafeSerializer, BadPayload

s = URLSafeSerializer("secret-key", max_payload_size=100)
token = s.dumps("a" * 1000)     # compressed: token starts with "."
try:
    s.loads(token)
except BadPayload as e:
    print(e)
# Payload exceeds the maximum allowed size of 100 bytes.

URLSafeSerializer("secret-key", max_payload_size=0)
# ValueError: max_payload_size must be a positive integer or None.
```
