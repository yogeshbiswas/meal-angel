"""Settings and secrets for Meal Angel.

This is the only module that reads the secret environment variables
(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, ANTHROPIC_API_KEY, PUBLIC_BASE_URL and
the optional SKIP_SIGNATURE_VALIDATION). It loads the local .env file, checks
that every required value is present, and hands back a Settings object.
Secret values are never logged or placed in error messages.
"""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

# Names of the variables that must be set and non-empty.
REQUIRED_VARIABLES = (
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "PUBLIC_BASE_URL",
)

# Values of SKIP_SIGNATURE_VALIDATION that switch the option on.
_TRUE_VALUES = ("1", "true", "yes", "on")


class ConfigError(Exception):
    """Raised when a required setting is missing, empty, or invalid.

    The message names the variable only, never its value.
    """


@dataclass(frozen=True)
class Settings:
    """Holds the app's settings.

    The secret fields are hidden from repr() so that printing a Settings
    object (or logging it by accident) cannot leak them.
    """

    twilio_account_sid: str = field(repr=False)
    twilio_auth_token: str = field(repr=False)
    anthropic_api_key: str = field(repr=False)
    public_base_url: str
    skip_signature_validation: bool = False


def _read_required(name: str) -> str:
    """Return the trimmed value of an environment variable.

    Raises ConfigError naming the variable if it is missing or empty.
    """
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required setting {name}. Add it to your .env file.")
    return value


def load_settings() -> Settings:
    """Load the .env file and build a validated Settings object.

    Real environment variables win over values in .env. Raises ConfigError
    if a required variable is missing or empty, or if PUBLIC_BASE_URL does
    not start with https://. A trailing "/" on PUBLIC_BASE_URL is removed.
    """
    load_dotenv(override=False)

    values = {name: _read_required(name) for name in REQUIRED_VARIABLES}

    base_url = values["PUBLIC_BASE_URL"]
    if not base_url.startswith("https://"):
        raise ConfigError("PUBLIC_BASE_URL must start with https://")
    base_url = base_url.rstrip("/")
    if base_url == "https:":
        raise ConfigError("PUBLIC_BASE_URL must include a host name after https://")

    skip_text = os.environ.get("SKIP_SIGNATURE_VALIDATION", "").strip().lower()

    return Settings(
        twilio_account_sid=values["TWILIO_ACCOUNT_SID"],
        twilio_auth_token=values["TWILIO_AUTH_TOKEN"],
        anthropic_api_key=values["ANTHROPIC_API_KEY"],
        public_base_url=base_url,
        skip_signature_validation=skip_text in _TRUE_VALUES,
    )
