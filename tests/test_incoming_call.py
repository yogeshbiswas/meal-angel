"""Tests for the POST /incoming-call webhook.

These tests run offline with fake credentials. They check that Twilio's
signature is validated against PUBLIC_BASE_URL (not the localhost address the
test client uses), that bad signatures get an empty 403, that the reply is
TwiML pointing ConversationRelay at wss://<host>/ws with the Meal Angel
greeting, and that SKIP_SIGNATURE_VALIDATION switches the check off.

Validates: Requirements 1.1, 1.2, 1.6, 12.1, 12.2, 12.3, 12.4, 13.10, 13.11
"""

import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

import main

# Fake values only. No real credentials are used anywhere in these tests.
FAKE_TOKEN = "test-auth-token-not-real"
BASE_URL = "https://abc123.ngrok-free.app"
FORM = {"CallSid": "CA123", "From": "+15550001111", "To": "+15552223333"}


@pytest.fixture
def make_client(monkeypatch):
    """Return a function that builds a TestClient with fake settings.

    The function sets the environment variables, clears any settings the app
    cached earlier, and returns a client. Skip mode is off unless asked for.
    """

    def _make(skip: bool = False) -> TestClient:
        """Set fake environment variables and return a fresh test client."""
        monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACfake")
        monkeypatch.setenv("TWILIO_AUTH_TOKEN", FAKE_TOKEN)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-fake")
        monkeypatch.setenv("PUBLIC_BASE_URL", BASE_URL)
        if skip:
            monkeypatch.setenv("SKIP_SIGNATURE_VALIDATION", "true")
        else:
            monkeypatch.delenv("SKIP_SIGNATURE_VALIDATION", raising=False)
        # Forget settings cached by an earlier test so these env values are used.
        if hasattr(main.app.state, "settings"):
            del main.app.state.settings
        return TestClient(main.app)

    yield _make
    # Do not leak this test's settings into other tests.
    if hasattr(main.app.state, "settings"):
        del main.app.state.settings


def sign(url: str, params: dict) -> str:
    """Compute the Twilio signature for a URL and form values."""
    return RequestValidator(FAKE_TOKEN).compute_signature(url, params)


def parse_connect(xml_text: str) -> ET.Element:
    """Parse TwiML and return its ConversationRelay element."""
    root = ET.fromstring(xml_text)
    relay = root.find("./Connect/ConversationRelay")
    assert relay is not None
    return relay


def test_valid_signature_from_public_base_url_passes(make_client):
    """A signature built from PUBLIC_BASE_URL is accepted, though the request host is localhost."""
    client = make_client()
    signature = sign(BASE_URL + "/incoming-call", FORM)
    response = client.post(
        "/incoming-call", data=FORM, headers={"X-Twilio-Signature": signature}
    )
    assert response.status_code == 200


def test_signature_built_from_localhost_url_is_rejected(make_client):
    """A signature made from the localhost URL is rejected, proving the public URL is used."""
    client = make_client()
    signature = sign("http://testserver/incoming-call", FORM)
    response = client.post(
        "/incoming-call", data=FORM, headers={"X-Twilio-Signature": signature}
    )
    assert response.status_code == 403


def test_invalid_signature_gives_403_with_empty_body(make_client):
    """A wrong signature gets HTTP 403 and nothing in the body."""
    client = make_client()
    response = client.post(
        "/incoming-call", data=FORM, headers={"X-Twilio-Signature": "not-valid"}
    )
    assert response.status_code == 403
    assert response.content == b""


def test_missing_signature_gives_403_with_empty_body(make_client):
    """A request with no signature header is rejected with an empty 403."""
    client = make_client()
    response = client.post("/incoming-call", data=FORM)
    assert response.status_code == 403
    assert response.content == b""


def test_tampered_form_values_are_rejected(make_client):
    """A signature no longer matches if the form values were changed after signing."""
    client = make_client()
    signature = sign(BASE_URL + "/incoming-call", FORM)
    tampered = dict(FORM, From="+15559998888")
    response = client.post(
        "/incoming-call", data=tampered, headers={"X-Twilio-Signature": signature}
    )
    assert response.status_code == 403


def test_twiml_has_conversation_relay_ws_url_and_greeting(make_client):
    """The reply is XML with ConversationRelay, the wss://<host>/ws URL and the greeting."""
    client = make_client()
    signature = sign(BASE_URL + "/incoming-call", FORM)
    response = client.post(
        "/incoming-call", data=FORM, headers={"X-Twilio-Signature": signature}
    )
    assert response.status_code == 200
    assert "xml" in response.headers["content-type"]
    assert "ConversationRelay" in response.text
    relay = parse_connect(response.text)
    assert relay.get("url") == "wss://abc123.ngrok-free.app/ws"
    assert "Meal Angel" in relay.get("welcomeGreeting")


def test_skip_mode_accepts_request_without_signature(make_client):
    """With SKIP_SIGNATURE_VALIDATION on, a request with no signature still works."""
    client = make_client(skip=True)
    response = client.post("/incoming-call", data=FORM)
    assert response.status_code == 200
    relay = parse_connect(response.text)
    assert relay.get("url") == "wss://abc123.ngrok-free.app/ws"


def test_skip_mode_accepts_bad_signature(make_client):
    """With skip mode on, even a wrong signature is accepted."""
    client = make_client(skip=True)
    response = client.post(
        "/incoming-call", data=FORM, headers={"X-Twilio-Signature": "garbage"}
    )
    assert response.status_code == 200
