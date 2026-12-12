"""Unit tests for config.py (Settings, ConfigError, load_settings).

Every test sets its own environment variables with monkeypatch, and the
.env loader is replaced with a do-nothing function so a real .env file on
this computer can never leak into the tests. No real credentials are used
and nothing touches the network.
"""

import pytest

import config
from config import ConfigError, Settings, load_settings

ALL_VARIABLES = (
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "PUBLIC_BASE_URL",
    "SKIP_SIGNATURE_VALIDATION",
)

FAKE_VALUES = {
    "TWILIO_ACCOUNT_SID": "ACfake-sid-for-tests",
    "TWILIO_AUTH_TOKEN": "fake-twilio-token",
    "ANTHROPIC_API_KEY": "fake-anthropic-key",
    "PUBLIC_BASE_URL": "https://abc123.ngrok-free.app",
}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Start every test with no config variables set and .env loading turned off."""
    for name in ALL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)


def set_all(monkeypatch, **overrides):
    """Set a full set of fake variables, with optional overrides, for a test."""
    values = {**FAKE_VALUES, **overrides}
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_full_set_of_values_loads(monkeypatch):
    """When every variable is set, load_settings returns them all in a Settings object."""
    set_all(monkeypatch)
    settings = load_settings()
    assert isinstance(settings, Settings)
    assert settings.twilio_account_sid == FAKE_VALUES["TWILIO_ACCOUNT_SID"]
    assert settings.twilio_auth_token == FAKE_VALUES["TWILIO_AUTH_TOKEN"]
    assert settings.anthropic_api_key == FAKE_VALUES["ANTHROPIC_API_KEY"]
    assert settings.public_base_url == "https://abc123.ngrok-free.app"
    assert settings.skip_signature_validation is False


@pytest.mark.parametrize("name", config.REQUIRED_VARIABLES)
def test_missing_variable_error_names_it(monkeypatch, name):
    """Leaving out any required variable gives an error that names that variable."""
    set_all(monkeypatch)
    monkeypatch.delenv(name)
    with pytest.raises(ConfigError) as error:
        load_settings()
    assert name in str(error.value)


@pytest.mark.parametrize("name", config.REQUIRED_VARIABLES)
@pytest.mark.parametrize("empty_value", ["", "   "])
def test_empty_variable_error_names_it(monkeypatch, name, empty_value):
    """An empty or blank required variable is treated as missing and named in the error."""
    set_all(monkeypatch)
    monkeypatch.setenv(name, empty_value)
    with pytest.raises(ConfigError) as error:
        load_settings()
    assert name in str(error.value)


def test_trailing_slash_is_removed(monkeypatch):
    """A trailing slash on PUBLIC_BASE_URL is stripped."""
    set_all(monkeypatch, PUBLIC_BASE_URL="https://abc123.ngrok-free.app/")
    assert load_settings().public_base_url == "https://abc123.ngrok-free.app"


@pytest.mark.parametrize(
    "bad_url",
    ["http://abc123.ngrok-free.app", "abc123.ngrok-free.app", "ftp://example.com", "wss://example.com"],
)
def test_non_https_url_is_rejected(monkeypatch, bad_url):
    """A PUBLIC_BASE_URL that does not start with https:// is rejected and named in the error."""
    set_all(monkeypatch, PUBLIC_BASE_URL=bad_url)
    with pytest.raises(ConfigError) as error:
        load_settings()
    assert "PUBLIC_BASE_URL" in str(error.value)


def test_skip_signature_validation_defaults_off_and_can_be_enabled(monkeypatch):
    """The optional skip flag is off when unset and on when set to a true-like value."""
    set_all(monkeypatch)
    assert load_settings().skip_signature_validation is False
    monkeypatch.setenv("SKIP_SIGNATURE_VALIDATION", "true")
    assert load_settings().skip_signature_validation is True


def test_secret_values_are_not_in_errors_or_repr(monkeypatch):
    """Secrets never show up in the Settings text form or in error messages."""
    set_all(monkeypatch)
    text = repr(load_settings())
    for name in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "ANTHROPIC_API_KEY"):
        assert FAKE_VALUES[name] not in text

    monkeypatch.setenv("PUBLIC_BASE_URL", "http://example.com")
    with pytest.raises(ConfigError) as error:
        load_settings()
    for name in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "ANTHROPIC_API_KEY"):
        assert FAKE_VALUES[name] not in str(error.value)
