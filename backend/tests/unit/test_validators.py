"""Unit tests for input validators (src/utils/validators.py), incl. plan issues T3/T4."""

import logging

import pytest
from fastapi import HTTPException

from src.utils import validators

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "email",
    [
        "a@company.co.uk",
        "name@uni-heidelberg.de",
        "first.last+jobs@sub.example.org",
        "user@gmail.com",
    ],
)
def test_valid_emails_are_accepted(email):
    assert validators.validate_email_format(email) == email


def test_email_domain_is_normalized():
    assert validators.validate_email_format("Person@Company.CO.UK") == "Person@company.co.uk"


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@@b.com", "a@b", "a b@c.com"])
def test_invalid_emails_are_rejected(email):
    with pytest.raises(HTTPException) as error:
        validators.validate_email_format(email)
    assert error.value.status_code == 400


def test_email_address_is_never_logged(caplog):
    caplog.set_level(logging.DEBUG)
    validators.validate_email_format("visible.person@company.co.uk")
    with pytest.raises(HTTPException):
        validators.validate_email_format("broken@@address")
    assert "visible.person" not in caplog.text
    assert "broken@@address" not in caplog.text


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("Sh0rt!", "too short"),
        ("NOLOWER123!", "lowercase"),
        ("noupper123!", "uppercase"),
        ("NoDigits!!", "digit"),
        ("NoSymbol123", "special symbol"),
    ],
)
def test_password_rules(password, fragment):
    with pytest.raises(HTTPException) as error:
        validators.validate_password_format(password)
    assert fragment in error.value.detail


def test_strong_password_passes():
    validators.validate_password_format("Str0ng!Passw0rd")


def test_token_and_uuid_formats():
    validators.validate_access_token_format("aaa.bbb.ccc")
    validators.validate_refresh_token_format("abcdef123456")
    validators.validate_uuid_format("11111111-2222-4333-8444-555555555555")
    for func, value in [
        (validators.validate_access_token_format, "not-a-jwt"),
        (validators.validate_refresh_token_format, "short"),
        (validators.validate_uuid_format, "not-a-uuid"),
    ]:
        with pytest.raises(HTTPException):
            func(value)


def test_is_url():
    assert validators.is_url("https://jobs.example.com/1")
    assert not validators.is_url("ftp://example.com")


def test_phone_validation_without_logging_number(caplog):
    caplog.set_level(logging.DEBUG)
    validators.validate_phone_format("+447911123456")
    for bad in ["", "07911123456", "+44999", "+abc"]:
        with pytest.raises(HTTPException):
            validators.validate_phone_format(bad)
    assert "7911123456" not in caplog.text
