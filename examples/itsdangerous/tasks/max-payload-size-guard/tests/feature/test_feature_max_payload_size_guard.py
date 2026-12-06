import zlib

import pytest
from freezegun import freeze_time

import itsdangerous
from itsdangerous import BadPayload
from itsdangerous import BadSignature
from itsdangerous import Serializer
from itsdangerous import SignatureExpired
from itsdangerous import TimedSerializer
from itsdangerous import URLSafeSerializer
from itsdangerous import URLSafeTimedSerializer
from itsdangerous.encoding import base64_encode

INVALID_MSG = "max_payload_size must be a positive integer or None."


def _exceeds(n):
    return f"Payload exceeds the maximum allowed size of {n} bytes."


def test_exact_limit_accepted_and_one_over_rejected():
    obj = {"a": 1}
    size = len(Serializer("secret-key").dump_payload(obj))
    s = Serializer("secret-key", max_payload_size=size)
    token = s.dumps(obj)
    assert s.max_payload_size == size
    assert s.loads(token) == obj

    strict = Serializer("secret-key", max_payload_size=size - 1)
    with pytest.raises(BadPayload) as exc_info:
        strict.loads(token)
    assert str(exc_info.value) == _exceeds(size - 1)
    assert exc_info.value.original_error is None


@pytest.mark.parametrize("value", [0, -1, -100, True, False, 10.0, "10"])
def test_invalid_max_payload_size_raises_value_error(value):
    for cls in (Serializer, TimedSerializer, URLSafeSerializer, URLSafeTimedSerializer):
        with pytest.raises(ValueError) as exc_info:
            cls("secret-key", max_payload_size=value)
        assert str(exc_info.value) == INVALID_MSG


def test_class_default_used_and_explicit_argument_overrides():
    class Limited(Serializer):
        default_max_payload_size = 5

    assert Serializer.default_max_payload_size is None
    s = Limited("secret-key")
    assert s.max_payload_size == 5
    token = s.dumps("abcdefgh")
    with pytest.raises(BadPayload) as exc_info:
        s.loads(token)
    assert str(exc_info.value) == _exceeds(5)

    bigger = Limited("secret-key", max_payload_size=1000)
    assert bigger.max_payload_size == 1000
    assert bigger.loads(token) == "abcdefgh"

    # None falls back to the class default
    fallback = Limited("secret-key", max_payload_size=None)
    assert fallback.max_payload_size == 5


@pytest.mark.parametrize("value", [0, -3, True, 2.5, "7"])
def test_invalid_class_default_raises_value_error(value):
    class Bad(URLSafeSerializer):
        default_max_payload_size = value

    with pytest.raises(ValueError) as exc_info:
        Bad("secret-key")
    assert str(exc_info.value) == INVALID_MSG


def test_unlimited_by_default():
    for cls in (Serializer, TimedSerializer, URLSafeSerializer, URLSafeTimedSerializer):
        s = cls("secret-key")
        assert s.max_payload_size is None
        explicit = cls("secret-key", max_payload_size=None)
        assert explicit.max_payload_size is None
        big = "a" * 200_000
        with freeze_time("2024-01-01"):
            assert explicit.loads(explicit.dumps(big)) == big


def test_url_safe_compressed_over_limit_rejected_exact_accepted():
    data = "a" * 1000
    s = URLSafeSerializer("secret-key", max_payload_size=100)
    token = s.dumps(data)
    assert token.startswith(".")
    with pytest.raises(BadPayload) as exc_info:
        s.loads(token)
    assert str(exc_info.value) == _exceeds(100)
    assert exc_info.value.original_error is None

    # decompressed JSON is '"' + data + '"'
    exact = URLSafeSerializer("secret-key", max_payload_size=len(data) + 2)
    assert exact.loads(token) == data
    one_less = URLSafeSerializer("secret-key", max_payload_size=len(data) + 1)
    with pytest.raises(BadPayload) as exc_info:
        one_less.loads(token)
    assert str(exc_info.value) == _exceeds(len(data) + 1)


def test_url_safe_large_compression_bomb_rejected():
    s = URLSafeTimedSerializer("secret-key", max_payload_size=1024)
    with freeze_time("2024-01-01"):
        token = s.dumps("a" * 5_000_000)
        assert len(token) < 50_000
        with pytest.raises(BadPayload) as exc_info:
            s.loads(token, max_age=60)
    assert str(exc_info.value) == _exceeds(1024)


def test_url_safe_uncompressed_over_limit_rejected():
    s = URLSafeSerializer("secret-key", max_payload_size=5)
    token = s.dumps("abcdef")
    assert not token.startswith(".")
    with pytest.raises(BadPayload) as exc_info:
        s.loads(token)
    assert str(exc_info.value) == _exceeds(5)

    ok = URLSafeSerializer("secret-key", max_payload_size=8)
    assert ok.loads(token) == "abcdef"


@pytest.mark.parametrize("kind", ["truncated", "garbage"])
def test_url_safe_malformed_compressed_with_limit(kind):
    s = URLSafeSerializer("secret-key", max_payload_size=10_000)
    full = zlib.compress(b'"' + b"a" * 1000 + b'"')
    if kind == "truncated":
        raw = full[: len(full) // 2]
    else:
        raw = b"this is not zlib data at all"
    signed = s.make_signer().sign(b"." + base64_encode(raw))
    with pytest.raises(BadPayload) as exc_info:
        s.loads(signed)
    assert str(exc_info.value) == (
        "Could not zlib decompress the payload before decoding the payload"
    )
    assert isinstance(exc_info.value.original_error, Exception)


def test_signature_and_expiry_checked_before_size():
    s = URLSafeTimedSerializer("secret-key", max_payload_size=10)
    with freeze_time("2024-01-01 00:00:00"):
        token = s.dumps("a" * 1000)
        tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
        with pytest.raises(BadSignature) as exc_info:
            s.loads(tampered)
        assert not isinstance(exc_info.value, SignatureExpired)
        with pytest.raises(BadPayload):
            s.loads(token, max_age=60)

    with freeze_time("2024-01-01 01:00:00"):
        with pytest.raises(SignatureExpired):
            s.loads(token, max_age=60)

    plain = Serializer("secret-key", max_payload_size=3)
    ptoken = plain.dumps("a" * 100)
    with pytest.raises(BadSignature):
        plain.loads(ptoken + "x")


def test_loads_unsafe_returns_false_none_when_over_limit():
    s = Serializer("secret-key", max_payload_size=3)
    token = s.dumps("abcdef")
    assert s.loads_unsafe(token) == (False, None)
    assert s.loads_unsafe(token + "x") == (False, None)

    u = URLSafeSerializer("secret-key", max_payload_size=50)
    assert u.loads_unsafe(u.dumps("a" * 1000)) == (False, None)

    t_s = URLSafeTimedSerializer("secret-key", max_payload_size=50)
    with freeze_time("2024-01-01"):
        ttoken = t_s.dumps("a" * 1000)
        assert t_s.loads_unsafe(ttoken) == (False, None)
        assert t_s.loads_unsafe(ttoken, max_age=60) == (False, None)


def test_dumping_is_not_limited():
    s = Serializer("secret-key", max_payload_size=1)
    token = s.dumps({"a": "b" * 100})
    assert isinstance(token, str)
    assert len(s.dump_payload({"a": "b" * 100})) > 1

    u = URLSafeTimedSerializer("secret-key", max_payload_size=1)
    with freeze_time("2024-01-01"):
        utoken = u.dumps("x" * 1000)
    assert isinstance(utoken, str)
    assert URLSafeTimedSerializer("secret-key").loads(utoken) == "x" * 1000


def test_load_payload_override_serializer_checked_and_not_called():
    calls = []

    class Recorder:
        def dumps(self, obj):
            return b"x"

        def loads(self, payload):
            calls.append(payload)
            return "loaded"

    s = Serializer("secret-key", max_payload_size=4)
    with pytest.raises(BadPayload) as exc_info:
        s.load_payload(b"12345", serializer=Recorder())
    assert str(exc_info.value) == _exceeds(4)
    assert exc_info.value.original_error is None
    assert calls == []

    assert s.load_payload(b"1234", serializer=Recorder()) == "loaded"
    assert calls == [b"1234"]


def test_text_serializer_length_measured_in_bytes():
    s = Serializer("secret-key", max_payload_size=3)
    payload = '"é"'.encode()  # 4 bytes, 3 characters
    assert len(payload) == 4
    with pytest.raises(BadPayload) as exc_info:
        s.load_payload(payload)
    assert str(exc_info.value) == _exceeds(3)

    ok = Serializer("secret-key", max_payload_size=4)
    assert ok.load_payload(payload) == "é"
    assert not hasattr(itsdangerous, "default_max_payload_size")
