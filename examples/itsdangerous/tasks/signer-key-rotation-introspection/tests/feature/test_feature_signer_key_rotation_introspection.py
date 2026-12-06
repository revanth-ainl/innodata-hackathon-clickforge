import pytest
from freezegun import freeze_time

import itsdangerous


def _rotated():
    from itsdangerous import Signer

    return Signer(["old-key", "new-key"])


def test_unsign_with_key_index_reports_old_key():
    from itsdangerous import Signer

    old = Signer("old-key")
    rotated = _rotated()
    stale = old.sign("hello")
    result = rotated.unsign_with_key_index(stale)
    assert result == (b"hello", 0)
    assert isinstance(result, tuple)
    assert isinstance(result[0], bytes)
    assert isinstance(result[1], int)


def test_unsign_with_key_index_reports_newest_key():
    rotated = _rotated()
    fresh = rotated.sign("hello")
    assert rotated.unsign_with_key_index(fresh) == (b"hello", 1)


def test_middle_key_of_three():
    from itsdangerous import Signer

    middle = Signer("k2")
    s = Signer(["k1", "k2", "k3"])
    signed = middle.sign(b"payload")
    assert s.unsign_with_key_index(signed) == (b"payload", 1)
    assert s.needs_rotation(signed) is True
    assert s.unsign_with_key_index(Signer("k1").sign(b"payload")) == (b"payload", 0)
    newest = s.sign(b"payload")
    assert s.unsign_with_key_index(newest) == (b"payload", 2)
    assert s.needs_rotation(newest) is False


def test_duplicate_keys_report_highest_index():
    from itsdangerous import Signer

    s = Signer([b"a", b"a"])
    signed = Signer(b"a").sign(b"value")
    assert s.unsign_with_key_index(signed) == (b"value", 1)
    assert s.needs_rotation(signed) is False

    s3 = Signer([b"a", b"b", b"a"])
    assert s3.unsign_with_key_index(signed) == (b"value", 2)
    assert s3.needs_rotation(signed) is False


def test_single_key_index_zero_and_no_rotation():
    from itsdangerous import Signer

    s = Signer("only-key")
    signed = s.sign("data")
    assert s.unsign_with_key_index(signed) == (b"data", 0)
    assert s.needs_rotation(signed) is False


def test_needs_rotation_true_for_old_false_for_new():
    from itsdangerous import Signer

    rotated = _rotated()
    stale = Signer("old-key").sign("hello")
    fresh = rotated.sign("hello")
    assert rotated.needs_rotation(stale) is True
    assert rotated.needs_rotation(fresh) is False


def test_accepts_str_and_bytes():
    from itsdangerous import Signer

    rotated = _rotated()
    stale = Signer("old-key").sign("héllo")
    assert isinstance(stale, bytes)
    as_str = stale.decode("utf-8")
    assert rotated.unsign_with_key_index(stale) == ("héllo".encode(), 0)
    assert rotated.unsign_with_key_index(as_str) == ("héllo".encode(), 0)
    assert rotated.needs_rotation(as_str) is True
    assert rotated.needs_rotation(rotated.sign("x").decode()) is False


def test_no_separator_error_message():
    from itsdangerous import BadSignature

    rotated = _rotated()
    with pytest.raises(BadSignature) as exc_info:
        rotated.unsign_with_key_index("no-separator-here")
    assert str(exc_info.value) == "No b'.' found in value"

    with pytest.raises(BadSignature) as exc_info:
        rotated.needs_rotation(b"no-separator-here")
    assert str(exc_info.value) == "No b'.' found in value"


def test_no_separator_custom_sep_message():
    from itsdangerous import BadSignature, Signer

    s = Signer(["a", "b"], sep="|")
    with pytest.raises(BadSignature) as exc_info:
        s.unsign_with_key_index("hello.abc")
    assert str(exc_info.value) == "No b'|' found in value"


def test_bad_signature_message_and_payload():
    from itsdangerous import BadSignature

    rotated = _rotated()
    with pytest.raises(BadSignature) as exc_info:
        rotated.unsign_with_key_index("hello.abc")
    assert str(exc_info.value) == "Signature b'abc' does not match"
    assert exc_info.value.payload == b"hello"

    with pytest.raises(BadSignature) as exc_info:
        rotated.needs_rotation(b"hello.abc")
    assert str(exc_info.value) == "Signature b'abc' does not match"
    assert exc_info.value.payload == b"hello"


def test_invalid_base64_signature_counts_as_no_match():
    from itsdangerous import BadSignature

    rotated = _rotated()
    with pytest.raises(BadSignature) as exc_info:
        rotated.unsign_with_key_index(b"hello.!!!*")
    assert str(exc_info.value) == "Signature b'!!!*' does not match"
    assert exc_info.value.payload == b"hello"
    assert rotated.verify_signature(b"hello", b"!!!*") is False


def test_splits_on_last_separator():
    from itsdangerous import BadSignature, Signer

    rotated = _rotated()
    stale = Signer("old-key").sign(b"a.b.c")
    assert rotated.unsign_with_key_index(stale) == (b"a.b.c", 0)

    with pytest.raises(BadSignature) as exc_info:
        rotated.unsign_with_key_index(b"a.b.xyz")
    assert str(exc_info.value) == "Signature b'xyz' does not match"
    assert exc_info.value.payload == b"a.b"


def test_timestamp_signer_inherits_without_timestamp_check():
    from itsdangerous import TimestampSigner

    old = TimestampSigner("old-key")
    rotated = TimestampSigner(["old-key", "new-key"])
    with freeze_time("2020-01-01 00:00:00"):
        stale = old.sign("hello")
        fresh = rotated.sign("hello")

    with freeze_time("2030-01-01 00:00:00"):
        value, idx = rotated.unsign_with_key_index(stale)
        assert idx == 0
        assert value == stale.rsplit(b".", 1)[0]
        assert value.startswith(b"hello.")
        assert rotated.needs_rotation(stale) is True

        value, idx = rotated.unsign_with_key_index(fresh)
        assert idx == 1
        assert value == fresh.rsplit(b".", 1)[0]
        assert rotated.needs_rotation(fresh) is False


def test_new_methods_have_versionadded_docstrings():
    signer_cls = itsdangerous.Signer
    for name in ("unsign_with_key_index", "needs_rotation"):
        method = getattr(signer_cls, name)
        assert method.__doc__ is not None
        assert ".. versionadded:: 2.3" in method.__doc__
