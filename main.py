"""Web app for Meal Angel.

This module creates the FastAPI app. For now it holds the /incoming-call
webhook that Twilio calls when someone dials the Meal Angel number. The
webhook checks that the request really came from Twilio, then replies with
TwiML that connects the call to our /ws WebSocket through ConversationRelay.
The /ws WebSocket then carries the conversation: Twilio sends what the
caller said, and we send back what Meal Angel should say. At startup the app
also loads the settings and the food list, and stops with a clear message if
either is bad. Conversation history is kept in memory only, per call.
"""

import json
import logging
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl
from xml.sax.saxutils import quoteattr

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from twilio.request_validator import RequestValidator

import ai_module
import config
import food_search

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

logger = logging.getLogger("meal_angel")

# Each call's conversation so far, keyed by Twilio's callSid. Memory only.
call_histories: dict[str, list] = {}

# What Meal Angel says first when the call connects.
WELCOME_GREETING = (
    "Hello, this is Meal Angel. I can help you find free food that is open "
    "right now. Please tell me your city, neighborhood, or nearby streets."
)

# The webhook path, used both for routing and for signature validation.
INCOMING_CALL_PATH = "/incoming-call"


def get_settings(app: FastAPI) -> config.Settings:
    """Return the app's settings, loading them from .env the first time.

    The settings are kept on app.state so they are only loaded once.
    """
    settings = getattr(app.state, "settings", None)
    if settings is None:
        settings = config.load_settings()
        app.state.settings = settings
    return settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run once when the app starts.

    Loads the settings and the food list. A ConfigError or FoodListError is
    not caught here, so it stops startup and its message is shown. Also logs
    a warning if signature checking has been switched off.
    """
    settings = get_settings(app)
    app.state.food_places = food_search.load_food_places()
    ai_module.set_food_places(app.state.food_places)
    app.state.known_areas = food_search.known_areas(app.state.food_places)
    if settings.skip_signature_validation:
        logger.warning(
            "SKIP_SIGNATURE_VALIDATION is on: Twilio signatures are NOT being "
            "checked. Use this for local testing only."
        )
    yield


app = FastAPI(lifespan=lifespan)


def build_websocket_url(public_base_url: str) -> str:
    """Turn the public https address into the wss:// address of /ws.

    Example: https://abc.ngrok-free.app -> wss://abc.ngrok-free.app/ws
    """
    return "wss://" + public_base_url[len("https://"):] + "/ws"


def build_twiml(public_base_url: str) -> str:
    """Build the TwiML that connects the call to ConversationRelay.

    The attribute values are escaped so the XML is always valid.
    """
    ws_url = quoteattr(build_websocket_url(public_base_url))
    greeting = quoteattr(WELCOME_GREETING)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response><Connect>"
        f"<ConversationRelay url={ws_url} welcomeGreeting={greeting} "
        'ttsProvider="Google" voice="en-US-Chirp3-HD-Aoede" '
        'interruptSensitivity="low"/>'
        "</Connect></Response>"
    )


@app.post(INCOMING_CALL_PATH)
async def incoming_call(request: Request) -> Response:
    """Answer Twilio's call webhook.

    Checks the X-Twilio-Signature header against PUBLIC_BASE_URL plus the
    path (not request.url, which only shows localhost behind ngrok). A bad
    signature gets an empty 403. A good one gets the TwiML reply.
    """
    settings = get_settings(request.app)

    if not settings.skip_signature_validation:
        body = await request.body()
        params = dict(parse_qsl(body.decode("utf-8"), keep_blank_values=True))
        signature = request.headers.get("X-Twilio-Signature", "")
        url = settings.public_base_url + INCOMING_CALL_PATH
        validator = RequestValidator(settings.twilio_auth_token)
        if not validator.validate(url, params, signature):
            logger.warning("Rejected /incoming-call: invalid Twilio signature")
            return Response(status_code=403)

    return Response(
        content=build_twiml(settings.public_base_url),
        media_type="text/xml",
    )


async def handle_message(websocket: WebSocket, raw: str, call_sid: str | None):
    """Handle one message from Twilio and return the (possibly new) callSid.

    Messages are routed by their "type". Anything unexpected is logged and
    ignored. Errors raised here are caught by the caller, one message at a time.
    """
    message = json.loads(raw)
    msg_type = message.get("type")

    if msg_type == "setup":
        call_sid = message["callSid"]
        call_histories[call_sid] = []
        logger.info("Call started: %s", call_sid)
    elif msg_type == "prompt":
        caller_text = message["voicePrompt"]
        history = call_histories.setdefault(call_sid, [])
        reply = await ai_module.get_reply(
            history, caller_text, websocket.app.state.known_areas
        )
        history.append({"role": "user", "content": caller_text})
        history.append({"role": "assistant", "content": reply})
        await websocket.send_json({"type": "text", "token": reply, "last": True})
    elif msg_type == "interrupt":
        logger.info("Caller interrupted the agent (call %s)", call_sid)
        heard = message.get("utteranceUntilInterrupt")
        if heard:
            # Keep only the part of the reply the caller actually heard.
            for entry in reversed(call_histories.get(call_sid, [])):
                if entry.get("role") == "assistant":
                    entry["content"] = heard
                    break
    elif msg_type == "dtmf":
        logger.info("Keypad press ignored (call %s): %s", call_sid, message.get("digit"))
    elif msg_type == "error":
        logger.warning("Twilio reported an error (call %s): %s", call_sid, message.get("description"))
    else:
        logger.warning("Unknown message type ignored: %r", msg_type)
    return call_sid


@app.websocket("/ws")
async def conversation_socket(websocket: WebSocket) -> None:
    """Run one phone call's conversation over the WebSocket.

    Each message gets its own try/except so a bad one is logged and skipped.
    Only a real disconnect ends the loop. On close, the call's history is
    deleted.
    """
    await websocket.accept()
    call_sid = None
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                call_sid = await handle_message(websocket, raw, call_sid)
            except WebSocketDisconnect:
                raise
            except Exception as error:
                logger.warning("Skipped a bad message: %s: %s", type(error).__name__, error)
    except WebSocketDisconnect:
        logger.info("WebSocket closed (call %s)", call_sid)
    finally:
        if call_sid is not None:
            call_histories.pop(call_sid, None)
