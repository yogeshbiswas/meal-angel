"""Web app for Meal Angel.

This module creates the FastAPI app. For now it holds the /incoming-call
webhook that Twilio calls when someone dials the Meal Angel number. The
webhook checks that the request really came from Twilio, then replies with
TwiML that connects the call to our /ws WebSocket through ConversationRelay.
(The /ws WebSocket itself is added in a later task.)
"""

import logging
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl
from xml.sax.saxutils import quoteattr

from fastapi import FastAPI, Request, Response
from twilio.request_validator import RequestValidator

import config

logger = logging.getLogger("meal_angel")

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

    Loads the settings (stopping with a clear error if one is missing) and
    logs a warning if signature checking has been switched off.
    """
    settings = get_settings(app)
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
        f"<ConversationRelay url={ws_url} welcomeGreeting={greeting}/>"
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
