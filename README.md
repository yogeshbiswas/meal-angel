# meal-angel
A 24/7 AI phone line that helps hungry people find a free meal near them right now.

A caller dials a Twilio phone number. Twilio's ConversationRelay connects the call to this FastAPI app, and Claude (Anthropic) helps the caller find a nearby place to eat using a small local list of food places.

## Prerequisites

- Python 3
- A Twilio account with a phone number
- An Anthropic API key
- [ngrok](https://ngrok.com/) (gives your local app a public https address)

## Setup

1. Create a virtual environment:
   ```
   python -m venv .venv
   ```
   Activate it. On Windows PowerShell: `.venv\Scripts\Activate.ps1`. On macOS/Linux: `source .venv/bin/activate`.
2. Install the dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env`:
   ```
   copy .env.example .env
   ```
   (On macOS/Linux use `cp .env.example .env`.)
4. Open `.env` and fill in `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `ANTHROPIC_API_KEY` and `PUBLIC_BASE_URL`. You get the value for `PUBLIC_BASE_URL` in the run steps below.

> **Warning:** `.env` holds secret keys. Never commit it to git.

## Run

1. Start the app:
   ```
   python -m uvicorn main:app --port 8000
   ```
2. In a second terminal, start ngrok:
   ```
   ngrok http 8000
   ```
3. Copy the ngrok `https` address (for example `https://abc123.ngrok-free.app`) into `PUBLIC_BASE_URL` in `.env`.
4. Stop the app and start it again so it reads the new value.
5. In the Twilio console, open your phone number and set the incoming-call webhook (A call comes in, HTTP POST) to:
   ```
   <PUBLIC_BASE_URL>/incoming-call
   ```
   For example `https://abc123.ngrok-free.app/incoming-call`.
6. Call your Twilio number.

**Note:** Whenever ngrok restarts and issues a new URL, update `PUBLIC_BASE_URL` in `.env`, restart the app, and update the Twilio webhook to the new address.

## Tests

```
pytest
```

## Sample data

The food places in `data/food_places.json` are sample data. They are not real.

## Out of scope for Phase 1

- Sending SMS
- Morning check calls to food places
- Restaurant and family food sharing
- Helping Hands volunteers
- A database
- Cloud deployment
