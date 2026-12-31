import re

import pytest

from password_utils import (
    KID_PASSWORD_DIGITS,
    KID_PASSWORD_STYLE,
    KID_PASSWORD_WORDS,
    KID_WORDS,
    generate_adult_password,
    generate_kid_password,
    generate_legacy_kid_password,
    generate_password,
    kid_password_entropy_bits,
)


def test_wordlist_is_sane():
    assert len(KID_WORDS) >= 1000
    assert len(set(KID_WORDS)) == len(KID_WORDS)
    assert all(re.fullmatch(r"[a-z]{3,6}", word) for word in KID_WORDS)


def test_config_values_are_sane():
    assert KID_PASSWORD_STYLE in {"passphrase", "legacy"}
    assert KID_PASSWORD_WORDS >= 3
    assert KID_PASSWORD_DIGITS >= 1


def test_entropy_floor():
    assert kid_password_entropy_bits(n_words=4, digits=3) >= 50
    assert kid_password_entropy_bits(n_words=3, digits=2) >= 36.9
    assert kid_password_entropy_bits(n_words=3, digits=3) >= 40


def test_generated_shape():
    password = generate_kid_password(n_words=4, digits=3)
    parts = password.split("-")

    assert len(parts) == 5
    assert parts[0][0].isupper()
    assert all(part.islower() for part in parts[1:4])
    assert len(set(parts[:4])) == 4
    assert parts[-1][:3].isdigit()
    assert parts[-1][3] == "?"


def test_complexity():
    password = generate_kid_password(n_words=4, digits=3)

    assert any(char.isupper() for char in password)
    assert any(char.islower() for char in password)
    assert any(char.isdigit() for char in password)
    assert password.endswith("?")


def test_many_generations_are_unique():
    passwords = {generate_kid_password(n_words=4, digits=3) for _ in range(2000)}
    assert len(passwords) == 2000
    assert all(password.endswith("?") for password in passwords)


def test_short_variant():
    password = generate_kid_password(n_words=3, digits=2)
    parts = password.split("-")

    assert len(parts) == 4
    assert parts[-1][:2].isdigit()


def test_legacy_still_works():
    password = generate_legacy_kid_password()

    assert password.endswith("?")
    assert password[-3:-1].isdigit()
    assert password[:-3].isalpha()


def test_kind_mapping():
    assert generate_password("passphrase").count("-") == KID_PASSWORD_WORDS
    assert generate_password("legacy").endswith("?")

    with pytest.raises(ValueError):
        generate_password("nonsense")


def test_kid_uses_configured_style():
    password = generate_password("kid")

    if KID_PASSWORD_STYLE == "legacy":
        assert password.endswith("?")
    else:
        parts = password.split("-")
        assert len(parts) == KID_PASSWORD_WORDS + 1
        assert len(parts[-1]) == KID_PASSWORD_DIGITS + 1
        assert parts[-1][:-1].isdigit()
        assert parts[-1][-1] == "?"


def test_adult_password_format():
    password = generate_adult_password()
    assert len(password) == 16
    assert [len(part) for part in password.split("-")] == [4, 4, 6]
    assert any(char.isupper() for char in password)
    assert any(char.islower() for char in password)
    assert any(char.isdigit() for char in password)
    assert any(char in "?@#%+=_" for char in password)


def test_rejects_bad_parameters():
    with pytest.raises(ValueError):
        generate_kid_password(n_words=2)

    with pytest.raises(ValueError):
        generate_kid_password(n_words=len(KID_WORDS) + 1)

    with pytest.raises(ValueError):
        generate_kid_password(digits=0)
