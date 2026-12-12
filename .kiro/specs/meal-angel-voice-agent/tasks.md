# Implementation Plan: Meal Angel Voice Agent

## Overview

This plan builds Meal Angel Phase 1 in Python 3 with FastAPI, following `design.md`. Where `design.md` and `requirements.md` differ, `design.md` wins: `PUBLIC_BASE_URL` in `.env`, the `anthropic` SDK with `AsyncAnthropic`, model constant `CLAUDE_MODEL_NAME = "claude-haiku-5-5"`, async `get_reply`, and the WebSocket message types `setup`, `prompt`, `interrupt`, `dtmf`, and `error`.

The order is: project setup, pure food search logic (easiest to test), config, the Claude module, the web app that wires everything together, then the README. Each task is small, and every module is used by a later task. Every Python file gets a module-level comment and every function gets a plain-language comment (Requirement 13.2).

Rules for this plan:
- No task installs packages. Task 1.1 asks the user first.
- No task runs `git commit`, `git push`, or any other git command.
- All tests run offline, with no Twilio credentials and no Anthropic API key.

## Tasks

- [x] 1. Project setup
  - [x] 1.1 Create `requirements.txt` and ask the user before installing anything
    - Create `requirements.txt` listing: `fastapi`, `uvicorn`, `twilio`, `anthropic`, `python-dotenv`, `pytest`, `pytest-asyncio`, `hypothesis`, `httpx`.
    - Do NOT list `google-genai`. Do NOT run `pip install`. Before any dependency is installed (including `anthropic`, `hypothesis`, `pytest-asyncio`, `httpx`), ask the user for permission with the user_input tool. List the packages and explain what each is for. Wait for the answer.
    - If the user says no or "later", continue writing code but skip running tests. Tell the user which commands to run themselves.
    - _Requirements: 13.8_

  - [x] 1.2 Create project scaffolding files
    - Create empty folders and files: `data/`, `tests/`, `tests/__init__.py`.
    - Create `.env.example` listing `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `PUBLIC_BASE_URL` (all empty), and the optional `SKIP_SIGNATURE_VALIDATION` with a comment that it is for local testing only. Add a comment that `PUBLIC_BASE_URL` looks like `https://abc123.ngrok-free.app` and changes each time ngrok restarts.
    - Check `.gitignore` and add a `.env` line if it is missing. Edit the file only; do not run git.
    - Create `pytest.ini` with `asyncio_mode = auto` and `testpaths = tests`.
    - _Requirements: 11.1, 11.2, 11.3, 13.8_

- [x] 2. Food search logic (`food_search.py`) and data file
  - [x] 2.1 Create data classes, loader, and `known_areas`
    - In `food_search.py`, add a module comment, the `PLACE_TYPES` list, frozen dataclasses `ScheduleEntry`, `FoodPlace`, `NextOpening`, `FoodSearchResult`, and `FoodListError`.
    - Write `load_food_places(path="data/food_places.json")`. It checks every required field, every `type` against `PLACE_TYPES`, and the `HH:MM` time format. On any problem it raises `FoodListError` naming the file and the problem.
    - Write `known_areas(food_places)` that returns the distinct `area` values.
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.9, 10.10, 10.11_

  - [x] 2.2 Create `data/food_places.json` with 5 sample places
    - Exactly 5 places in the Phoenix and Scottsdale area, each with `"sample_data": true` and a note saying the data is invented.
    - Include morning, evening, and weekend schedule entries so that every minute of every weekday has at least one place open, except at most 2 hours per day.
    - Include one gurdwara open all 7 days for at least 10 hours a day, with notes saying it serves langar every day and sharing simple etiquette tips.
    - Include at least one place of worship with etiquette tips and one food pantry or soup kitchen.
    - _Requirements: 10.1, 10.5, 10.6, 10.7, 10.8_

  - [x] 2.3 Implement `find_open_food`
    - Add `find_open_food(area, food_places, now=None)` to `food_search.py`.
    - Normalize the area (trim, collapse spaces, lowercase) before comparing.
    - Default `now` to the current time in `America/Phoenix` using `zoneinfo`.
    - A place is open when `open <= time < close` on the current weekday, and any one matching schedule entry is enough.
    - Return at most 3 open places, each with name, type, address, today's hours, and notes.
    - If nothing is open, search the rest of today and then up to 7 more days for the earliest future opening and return it as `next_opening`. If none exists, return an empty list and `None`.
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.10, 6.1, 6.2, 15.2_

  - [ ]* 2.4 Create shared Hypothesis strategies
    - In `tests/strategies.py`, write strategies that generate random `ScheduleEntry`, `FoodPlace`, lists of places, area strings with case and whitespace variants, and `datetime` values in `America/Phoenix`.
    - _Requirements: 13.4_

  - [ ]* 2.5 Write property test for Food_List round trip
    - File: `tests/test_prop_roundtrip.py`.
    - **Property 8: Food_List JSON round-trip**
    - Tag with `# Feature: meal-angel-voice-agent, Property 8: ...`. Use at least 100 examples.
    - **Validates: Requirements 10.12**

  - [ ]* 2.6 Write property test that returned places are open now
    - File: `tests/test_prop_open_now.py`.
    - **Property 1: Returned places are always open now**
    - **Validates: Requirements 3.8**

  - [ ]* 2.7 Write property test for area matching
    - File: `tests/test_prop_area_matching.py`.
    - **Property 2: Area matching ignores case and extra whitespace**
    - **Validates: Requirements 3.2**

  - [ ]* 2.8 Write property test for multiple schedule entries
    - File: `tests/test_prop_multi_schedule.py`.
    - **Property 3: Multiple schedule entries combine with OR**
    - **Validates: Requirements 3.7**

  - [ ]* 2.9 Write property test for the 3-result limit
    - File: `tests/test_prop_max_three.py`.
    - **Property 4: At most 3 results**
    - **Validates: Requirements 3.3**

  - [ ]* 2.10 Write property test for required fields
    - File: `tests/test_prop_required_fields.py`.
    - **Property 5: Returned records carry all required fields**
    - **Validates: Requirements 3.4**

  - [ ]* 2.11 Write property test for next opening
    - File: `tests/test_prop_next_opening.py`.
    - **Property 6: Next opening is the earliest future opening within 7 days**
    - **Validates: Requirements 6.1, 6.2, 6.5**

  - [ ]* 2.12 Write property test for idempotence
    - File: `tests/test_prop_idempotent.py`.
    - **Property 7: Repeated searches are idempotent**
    - **Validates: Requirements 3.9**

  - [x]* 2.13 Write unit tests for `find_open_food`
    - File: `tests/test_food_search.py`.
    - Cover: an open place, a closed place, exact open time (open) and exact close time (closed), several schedule entries, area matching with mixed case and extra spaces, the 3-place limit, the next opening later today, the next opening on a later day, and nothing at all.
    - Pass a fixed `now` so no test depends on the real clock.
    - _Requirements: 3.2, 3.3, 3.5, 3.6, 3.7, 6.1, 6.2, 13.3_

  - [x]* 2.14 Write unit tests for the real data file
    - File: `tests/test_food_data.py`.
    - Load `data/food_places.json`. Check it is valid, has exactly 5 places, all marked as sample data, `known_areas` is correct, weekday coverage meets the rule (at most 2 uncovered hours per day), and the daily gurdwara with langar notes is present.
    - Add a small test that a bad record raises `FoodListError` naming the problem.
    - _Requirements: 10.5, 10.6, 10.7, 10.8, 10.9, 10.11, 13.5_

- [x] 3. Checkpoint - Food search
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 4. Configuration (`config.py`)
  - [ ] 4.1 Implement `config.py`
    - Add a `Settings` class and a `ConfigError`. Load `.env` with `python-dotenv`.
    - Fields: `twilio_account_sid`, `twilio_auth_token`, `anthropic_api_key`, `public_base_url`, `skip_signature_validation`.
    - Raise `ConfigError` naming any missing or empty variable. Require `PUBLIC_BASE_URL` to start with `https://` and strip any trailing `/`.
    - Never log secret values.
    - _Requirements: 11.1, 11.4, 11.5, 11.6, 11.7, 12.3_

  - [ ]* 4.2 Write unit tests for config
    - File: `tests/test_config.py`.
    - Cover: a missing variable gives an error naming it (including `PUBLIC_BASE_URL`), a trailing slash is removed, a non-https URL is rejected, and a full set of values loads. Use `monkeypatch` for environment variables.
    - _Requirements: 11.1, 11.4, 11.6, 11.7, 13.9_

- [ ] 5. Claude module (`ai_module.py`)
  - [ ] 5.1 Implement `ai_module.py`
    - Import only from `anthropic` (`from anthropic import AsyncAnthropic`). This is the only file that imports the Anthropic SDK.
    - Add the constant `CLAUDE_MODEL_NAME = "claude-haiku-5-5"` and create the client with `AsyncAnthropic(api_key=...)`.
    - Build the system prompt as a constant with `known_areas` filled in. Cover: warm and patient tone, short sentences, at most 3 short sentences per reply, answer only from `find_open_food`, area mapping, one clarifying question, place-of-worship welcome and etiquette (langar for gurdwaras), spoken-style times, nothing-open handling, 911 guidance, 988 crisis guidance, and a goodbye. Pass it in the `system` parameter of `client.messages.create`.
    - Declare the `find_open_food` tool with an `input_schema` holding one string property `area`.
    - Keep the conversation as a list of messages whose role is `"user"` or `"assistant"`.
    - Write `async def get_reply(history, caller_text, known_areas) -> str` using `await client.messages.create(...)`. When Claude returns a `tool_use` block for `find_open_food`, call `food_search.find_open_food` (no `await`), append Claude's assistant message, then send a `user` message with a `tool_result` block whose `tool_use_id` matches the `tool_use` block, and call Claude again.
    - For a `tool_use` block with any other tool name, log it and send a `tool_result` block with `is_error: true`.
    - When the response has no `tool_use` block, return the text of its text blocks.
    - Wrap the Claude call in `try/except` and return a fixed kind fallback sentence on any error. Never raise.
    - _Requirements: 2.2, 2.3, 4.1, 4.2, 4.3, 5.1, 5.2, 5.3, 5.4, 5.5, 6.3, 6.4, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.5, 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 9.9, 9.10_

  - [ ]* 5.2 Write unit tests for `ai_module`
    - File: `tests/test_ai_module.py`. Use async tests (`pytest-asyncio`) with a mocked `AsyncAnthropic` client so no network is used.
    - Cover: a plain text reply; a `tool_use` block for `find_open_food` is routed to `food_search.find_open_food`, the `tool_result` references the `tool_use` id, and the final text is returned; a `tool_use` block for an unknown tool returns a `tool_result` with `is_error` true and logs; a client exception returns the fallback text; and the system prompt contains the known areas, "988", and "911".
    - _Requirements: 2.3, 8.4, 9.6, 9.7, 9.8, 9.9, 13.7_

- [ ] 6. Web app (`main.py`)
  - [ ] 6.1 Implement `POST /incoming-call` with signature validation
    - Create the FastAPI app in `main.py`.
    - Validate `X-Twilio-Signature` with the `twilio` `RequestValidator`, using the URL `PUBLIC_BASE_URL + "/incoming-call"` and not `request.url`. Return HTTP 403 with an empty body on failure.
    - Skip validation only when `skip_signature_validation` is set, and log a warning once at startup.
    - On success return TwiML with `<Connect><ConversationRelay url="wss://.../ws" welcomeGreeting="..."/></Connect>`. Build the `wss://` URL from `PUBLIC_BASE_URL` by swapping `https://` for `wss://` and adding `/ws`. The greeting introduces "Meal Angel" and asks for the caller's city, neighborhood, or nearby streets.
    - _Requirements: 1.1, 1.2, 1.6, 2.1, 12.1, 12.2, 12.3, 12.4_

  - [ ] 6.2 Implement startup checks and the `/ws` WebSocket
    - On startup, load settings and the food list. Store the places and `known_areas` in app state. Let `ConfigError` and `FoodListError` stop startup with their message.
    - Keep `call_histories: dict[str, list]` keyed by `callSid`.
    - In the `/ws` loop, parse each message as JSON and route by `type`: `setup` creates an empty history, `prompt` awaits `ai_module.get_reply` and sends `{"type": "text", "token": reply, "last": true}`, `interrupt`, `dtmf`, and `error` are logged and otherwise ignored, and any unknown type is logged and ignored.
    - Wrap each message in its own `try/except` so bad JSON or a missing `voicePrompt` is logged and skipped. Only a real disconnect ends the loop.
    - On close, log the event and delete that call's history.
    - _Requirements: 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.11, 9.2, 9.9, 10.9, 10.10, 10.11, 11.4, 11.6, 15.1_

  - [ ]* 6.3 Write tests for `/incoming-call`
    - File: `tests/test_incoming_call.py`. Use FastAPI `TestClient` and set test environment variables with `monkeypatch`.
    - Cover: a valid signature built from `PUBLIC_BASE_URL` passes even though the request host is `localhost`, an invalid signature gives 403 with an empty body, the TwiML contains `ConversationRelay`, the `wss://.../ws` URL, and the greeting, and skip mode works.
    - _Requirements: 1.1, 1.2, 1.6, 12.1, 12.2, 12.3, 12.4, 13.10, 13.11_

  - [ ]* 6.4 Write tests for the WebSocket
    - File: `tests/test_websocket.py`. Replace `ai_module.get_reply` with an async mock.
    - Cover: `setup` then `prompt` returns a `text` message with `last` true, `interrupt`, `dtmf`, and `error` do not close the socket, an unknown type, invalid JSON, and a `prompt` with no `voicePrompt` are ignored and the next valid prompt still gets a reply, and the history is discarded on close.
    - _Requirements: 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 1.11, 9.2, 13.12_

- [ ] 7. Documentation
  - [ ] 7.1 Write the README
    - Update `README.md` with: prerequisites (Python 3, Twilio account and number, Anthropic API key, ngrok), numbered setup steps (virtual environment, install dependencies, copy `.env.example` to `.env`, fill in keys including `PUBLIC_BASE_URL`), numbered steps to start uvicorn, start ngrok, copy the ngrok https address into `PUBLIC_BASE_URL`, restart the app, and set the Twilio number's incoming-call webhook to `<PUBLIC_BASE_URL>/incoming-call`.
    - Add the test command (`pytest`), a statement that the food places are sample data and not real, a list of what is out of scope for Phase 1, and a warning that `.env` must never be committed.
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 14.8, 14.9, 15.1, 15.3_

- [ ] 8. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster first version.
- Each task references specific requirements for traceability.
- Property tests use Hypothesis with at least 100 examples and a tag comment such as `# Feature: meal-angel-voice-agent, Property 1: ...`.
- Crisis wording, tone, and etiquette phrasing are checked by reading sample conversations, not by automated tests.
- No task runs git commands or installs packages without asking the user first.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["2.1", "4.1"] },
    { "id": 3, "tasks": ["2.2", "2.3", "4.2"] },
    { "id": 4, "tasks": ["2.4", "2.13", "2.14", "5.1", "6.1"] },
    { "id": 5, "tasks": ["2.5", "2.6", "2.7", "2.8", "2.9", "2.10", "2.11", "2.12", "5.2", "6.2"] },
    { "id": 6, "tasks": ["6.3", "6.4", "7.1"] }
  ]
}
```
