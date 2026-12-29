import pytest

from app.chat_history.infrastructure import seal, unseal


def test_seal_plaintext_output_excludes_plaintext_bytes():
    plaintext = b"confidential chat payload"

    sealed = seal(plaintext)

    assert isinstance(sealed, str)
    assert plaintext.decode() not in sealed
    assert plaintext not in sealed.encode()


def test_seal_same_plaintext_twice_returns_different_values():
    plaintext = b"repeated chat payload"

    first = seal(plaintext)
    second = seal(plaintext)

    assert first != second


def test_unseal_sealed_value_returns_original_plaintext():
    plaintext = b"round trip chat payload"

    sealed = seal(plaintext)

    assert unseal(sealed) == plaintext


def test_unseal_tampered_sealed_value_raises_value_error():
    sealed = seal(b"tamper target payload")
    index = len(sealed) // 2
    replacement = "A" if sealed[index] != "A" else "B"
    tampered = sealed[:index] + replacement + sealed[index + 1:]

    with pytest.raises(ValueError):
        unseal(tampered)
