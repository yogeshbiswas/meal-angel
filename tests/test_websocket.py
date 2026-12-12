"""Tests for the /ws conversation WebSocket.

These tests run offline with fake credentials, and ai_module.get_reply is
replaced with an async mock so no AI call is made. They check that a setup
message followed by a prompt gets a text reply marked last, that interrupt,
dtmf and error messages keep the socket open, that unknown types, invalid
JSON and prompts with no voicePrompt are ignored without stopping the call,
and that the call's history is discarded when the socket closes.

Validates: Requirements 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.11, 9.2, 13.12
"""

import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import ai_module
import main

CALL_SID = "CA-test-123"


@pytest.fixture
def mock_reply(monkeypatch):
    """Replace ai_module.get_reply with an async mock that returns a fixed reply."""
    mock = AsyncMock(return_value="Here is a free meal.")
    monkeypatch.setattr(ai_module, "get_reply", mock)
    return mock


@pytest.fixture
def client(monkeypatch, mock_reply):
    """Build a TestClient with fake settings, run app startup, and clean up after."""
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACfake")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test-auth-token-not-real")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-fake")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://abc123.ngrok-free.app")
    monkeypatch.delenv("SKIP_SIGNATURE_VALIDATION", raising=False)
    if hasattr(main.app.state, "settings"):
        del main.app.state.settings
    main.call_histories.clear()
    # The with block runs app startup, which sets known_areas.
    with TestClient(main.app) as test_client:
        yield test_client
    main.call_histories.clear()
    if hasattr(main.app.state, "settings"):
        del main.app.state.settings


def send(ws, message: dict) -> None:
    """Send one JSON message to the socket."""
    ws.send_text(json.dumps(message))


def prompt_and_read(ws, text: str = "I need food") -> dict:
    """Send a prompt and return the JSON reply."""
    send(ws, {"type": "prompt", "voicePrompt": text})
    return ws.receive_json()


def test_setup_then_prompt_returns_last_text_message(client, mock_reply):
    """After setup, a prompt gets a text message with the reply and last set to true."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        reply = prompt_and_read(ws)
    assert reply == {"type": "text", "token": "Here is a free meal.", "last": True}
    mock_reply.assert_awaited_once()
    assert mock_reply.await_args.args[1] == "I need food"


def test_history_is_kept_during_call(client):
    """While the call is open, the prompt and reply are stored under its callSid."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        prompt_and_read(ws, "hello")
        assert main.call_histories[CALL_SID] == [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "Here is a free meal."},
        ]


@pytest.mark.parametrize(
    "message",
    [
        {"type": "interrupt"},
        {"type": "dtmf", "digit": "5"},
        {"type": "error", "description": "something went wrong"},
    ],
)
def test_interrupt_dtmf_and_error_do_not_close_socket(client, mock_reply, message):
    """These message types are logged only, and the next prompt still gets a reply."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        send(ws, message)
        reply = prompt_and_read(ws)
    assert reply["last"] is True
    assert mock_reply.await_count == 1


def test_unknown_type_is_ignored(client, mock_reply):
    """A message with an unknown type is skipped and the next prompt works."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        send(ws, {"type": "something-new"})
        reply = prompt_and_read(ws)
    assert reply["token"] == "Here is a free meal."
    assert mock_reply.await_count == 1


def test_invalid_json_is_ignored(client, mock_reply):
    """Text that is not JSON is skipped and the next prompt works."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        ws.send_text("this is {not json")
        reply = prompt_and_read(ws)
    assert reply["token"] == "Here is a free meal."
    assert mock_reply.await_count == 1


def test_prompt_without_voice_prompt_is_ignored(client, mock_reply):
    """A prompt with no voicePrompt gets no reply and the next valid prompt works."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        send(ws, {"type": "prompt"})
        reply = prompt_and_read(ws)
    assert reply["token"] == "Here is a free meal."
    # Only the valid prompt reached the AI.
    assert mock_reply.await_count == 1


def test_history_is_discarded_on_close(client):
    """When the socket closes, the call's history is removed from memory."""
    with client.websocket_connect("/ws") as ws:
        send(ws, {"type": "setup", "callSid": CALL_SID})
        prompt_and_read(ws)
        assert CALL_SID in main.call_histories
    # Leaving the websocket block waits for the server side to finish.
    assert CALL_SID not in main.call_histories
