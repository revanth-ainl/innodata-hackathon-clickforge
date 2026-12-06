import decimal
from datetime import timedelta

import pytest
from freezegun import freeze_time

import itsdangerous
from itsdangerous import SignatureExpired
from itsdangerous import TimestampSigner
from itsdangerous import URLSafeTimedSerializer
from itsdangerous.exc import BadSignature

TYPE_MSG = "max_age must be an int, a datetime.timedelta, or None, not {}"


def test_hook_normalizes_values():
    signer = TimestampSigner("secret-key")
    assert signer.max_age_to_seconds(None) is None
    assert signer.max_age_to_seconds(timedelta(seconds=10, milliseconds=900)) == 10
    assert signer.max_age_to_seconds(timedelta(0)) == 0
    assert signer.max_age_to_seconds(timedelta(milliseconds=500)) == 0
    assert signer.max_age_to_seconds(0) == 0

    class MyInt(int):
        pass

    result = signer.max_age_to_seconds(MyInt(7))
    assert result == 7
    assert type(result) is int

    result = signer.max_age_to_seconds(timedelta(days=7))
    assert result == 7 * 86400
    assert type(result) is int


def test_unsign_accepts_timedelta_within_window():
    with freeze_time("2024-01-01 00:00:00") as frozen:
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        frozen.tick(timedelta(seconds=300))
        assert signer.unsign(token, max_age=timedelta(minutes=5)) == b"hello"
        value, ts = signer.unsign(
            token, max_age=timedelta(minutes=5), return_timestamp=True
        )
        assert value == b"hello"
        assert signer.validate(token, max_age=timedelta(minutes=5)) is True


def test_unsign_timedelta_expired_message_uses_integer_seconds():
    with freeze_time("2024-01-01 00:00:00") as frozen:
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        frozen.tick(timedelta(seconds=301))
        with pytest.raises(SignatureExpired) as exc_info:
            signer.unsign(token, max_age=timedelta(minutes=5))
        assert str(exc_info.value) == "Signature age 301 > 300 seconds"
        assert exc_info.value.payload == b"hello"
        assert exc_info.value.date_signed is not None
        assert signer.validate(token, max_age=timedelta(minutes=5)) is False


def test_timedelta_fraction_truncated_for_expiry():
    with freeze_time("2024-01-01 00:00:00") as frozen:
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        frozen.tick(timedelta(seconds=11))
        with pytest.raises(SignatureExpired) as exc_info:
            signer.unsign(token, max_age=timedelta(seconds=10, milliseconds=900))
        assert str(exc_info.value) == "Signature age 11 > 10 seconds"


def test_negative_int_raises_value_error():
    with freeze_time("2024-01-01 00:00:00"):
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        with pytest.raises(ValueError) as exc_info:
            signer.unsign(token, max_age=-5)
        assert not isinstance(exc_info.value, itsdangerous.BadData)
        assert str(exc_info.value) == "max_age must not be negative, got -5"


def test_negative_timedelta_judged_before_truncation():
    signer = TimestampSigner("secret-key")
    with pytest.raises(ValueError) as exc_info:
        signer.max_age_to_seconds(timedelta(microseconds=-1))
    assert str(exc_info.value) == (
        "max_age must not be negative, got " + repr(timedelta(microseconds=-1))
    )

    with pytest.raises(ValueError) as exc_info:
        signer.max_age_to_seconds(timedelta(seconds=-1))
    assert str(exc_info.value) == (
        "max_age must not be negative, got "
        "datetime.timedelta(days=-1, seconds=86399)"
    )


@pytest.mark.parametrize(
    ("value", "type_name"),
    [
        (True, "bool"),
        (False, "bool"),
        (1.5, "float"),
        ("10", "str"),
        (decimal.Decimal("10"), "Decimal"),
    ],
)
def test_wrong_type_raises_type_error(value, type_name):
    with freeze_time("2024-01-01 00:00:00"):
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        with pytest.raises(TypeError) as exc_info:
            signer.unsign(token, max_age=value)
        assert str(exc_info.value) == TYPE_MSG.format(type_name)


def test_normalization_happens_before_signature_check():
    with freeze_time("2024-01-01 00:00:00"):
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        tampered = token.replace(b"hello", b"jello", 1)
        with pytest.raises(ValueError) as exc_info:
            signer.unsign(tampered, max_age=-1)
        assert str(exc_info.value) == "max_age must not be negative, got -1"

        with pytest.raises(TypeError) as exc_info:
            signer.unsign(b"garbage-without-separator", max_age=True)
        assert str(exc_info.value) == TYPE_MSG.format("bool")


def test_validate_propagates_invalid_max_age():
    with freeze_time("2024-01-01 00:00:00"):
        signer = TimestampSigner("secret-key")
        token = signer.sign("hello")
        with pytest.raises(ValueError):
            signer.validate(token, max_age=-1)
        with pytest.raises(TypeError) as exc_info:
            signer.validate(token, max_age=2.0)
        assert str(exc_info.value) == TYPE_MSG.format("float")


def test_serializer_loads_accepts_timedelta():
    with freeze_time("2024-01-01 00:00:00") as frozen:
        ser = URLSafeTimedSerializer("secret-key")
        data = ser.dumps({"id": 1})
        frozen.tick(timedelta(hours=1))
        assert ser.loads(data, max_age=timedelta(days=1)) == {"id": 1}
        frozen.tick(timedelta(days=1))
        with pytest.raises(SignatureExpired) as exc_info:
            ser.loads(data, max_age=timedelta(days=1))
        assert str(exc_info.value) == "Signature age 90000 > 86400 seconds"


def test_serializer_loads_invalid_max_age_not_converted():
    with freeze_time("2024-01-01 00:00:00"):
        ser = URLSafeTimedSerializer(["old-key", "new-key"])
        data = ser.dumps({"id": 1})
        with pytest.raises(ValueError) as exc_info:
            ser.loads(data, max_age=-1)
        assert not isinstance(exc_info.value, BadSignature)
        assert str(exc_info.value) == "max_age must not be negative, got -1"

        with pytest.raises(TypeError) as exc_info:
            ser.loads(data, max_age=True)
        assert str(exc_info.value) == TYPE_MSG.format("bool")


def test_serializer_loads_unsafe_timedelta_and_invalid():
    with freeze_time("2024-01-01 00:00:00") as frozen:
        ser = URLSafeTimedSerializer("secret-key")
        data = ser.dumps({"id": 1})
        frozen.tick(timedelta(seconds=30))
        assert ser.loads_unsafe(data, max_age=timedelta(minutes=1)) == (
            True,
            {"id": 1},
        )
        with pytest.raises(ValueError):
            ser.loads_unsafe(data, max_age=-3)
        with pytest.raises(TypeError) as exc_info:
            ser.loads_unsafe(data, max_age=0.5)
        assert str(exc_info.value) == TYPE_MSG.format("float")


def test_overridden_hook_sets_effective_limit():
    class TenSecondSigner(TimestampSigner):
        def max_age_to_seconds(self, max_age):
            return 10

    class NoLimitSigner(TimestampSigner):
        def max_age_to_seconds(self, max_age):
            return None

    with freeze_time("2024-01-01 00:00:00") as frozen:
        ten = TenSecondSigner("secret-key")
        unlimited = NoLimitSigner("secret-key")
        token = ten.sign("hello")
        frozen.tick(timedelta(seconds=20))

        with pytest.raises(SignatureExpired) as exc_info:
            ten.unsign(token)
        assert str(exc_info.value) == "Signature age 20 > 10 seconds"
        assert ten.validate(token) is False

        assert unlimited.unsign(token, max_age=5) == b"hello"
        assert unlimited.validate(token, max_age=5) is True
