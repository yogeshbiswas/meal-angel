# Design Document

## Overview

Meal Angel Phase 1 is a small Python 3 FastAPI application that lets a caller dial a Twilio phone number, speak with an AI voice agent, and hear 1 to 3 free food places open right now near them. The design favors a handful of small, single-purpose modules over any framework magic, because the project is built and maintained by a beginner developer and must stay easy to read.

At a high level, a call flows like this:

1. Twilio calls the app's `/incoming-call` webhook. The app replies with TwiML that tells Twilio to connect the call to a WebSocket using `<ConversationRelay>`.
2. Twilio opens a WebSocket to the app and sends a `setup` message, then a `prompt` message every time the caller finishes speaking.
3. The app forwards the caller's words to the AI_Module, which calls Claude with `await` (an async call), so one slow AI answer never blocks other calls.
4. Claude decides when to call the `find_open_food` tool. When it does, the AI_Module runs the pure-Python `Food_Search` function and feeds the result back to Claude.
5. Claude's reply text is sent back to Twilio over the WebSocket as a `text` message, which Twilio speaks to the caller.
6. When the call ends, the app forgets that call's conversation history.

Everything that talks to Claude lives in one file (`ai_module.py`). Everything that knows about food places and open hours lives in one file (`food_search.py`). The WebSocket/HTTP plumbing lives in `main.py`. This keeps each file small enough to read in one sitting and makes it possible to swap Claude for another provider later by rewriting only `ai_module.py`.

## Architecture

### Component diagram

```mermaid
graph TD
    Caller["Caller's Phone"] -->|dials number| Twilio["Twilio Voice + ConversationRelay"]
    Twilio -->|"POST /incoming-call (webhook)"| Main["main.py (FastAPI app)"]
    Main -->|TwiML with Connect/ConversationRelay| Twilio
    Twilio <-->|"WebSocket: setup, prompt, interrupt, dtmf, error / text"| Main
    Main -->|"await get_reply(caller text, history)"| AI["ai_module.py (AsyncAnthropic client, anthropic SDK)"]
    AI -->|tool call: find_open_food(area)| Food["food_search.py"]
    Food -->|reads| DataFile["data/food_places.json"]
    AI -->|reply text| Main
    Config["config.py (.env settings incl. PUBLIC_BASE_URL)"] --> Main
    Config --> AI
```

### Call sequence

```mermaid
sequenceDiagram
    participant C as Caller
    participant T as Twilio
    participant M as main.py (FastAPI)
    participant A as ai_module.py
    participant F as food_search.py

    C->>T: Dials Meal Angel number
    T->>M: POST /incoming-call (with X-Twilio-Signature)
    M->>M: Validate signature against PUBLIC_BASE_URL + path (not request.url)
    M->>T: TwiML: Connect + ConversationRelay (welcomeGreeting, wss PUBLIC_BASE_URL/ws)
    T->>M: WebSocket connect
    T->>M: setup message (callSid, from)
    M->>M: Create empty conversation history for callSid
    T->>M: prompt message (voicePrompt: caller speech)
    M->>A: await get_reply(history, caller_text, known_areas)
    A->>A: await client.messages.create (system prompt + Known_Areas + tools)
    alt Claude returns a tool_use block for find_open_food
        A->>F: find_open_food(area, now=None)
        F-->>A: open places or next-opening info
        A->>A: Send tool_result (with the tool_use id) back to Claude
    end
    A-->>M: reply text
    M->>T: text message (reply text, spoken by TTS)
    T->>C: Caller hears Meal Angel's reply
    Note over C,T: Prompt/reply loop repeats until call ends. interrupt, dtmf, and error messages may arrive at any time; unknown types are logged and ignored.
    T->>M: WebSocket closes
    M->>M: Discard conversation history for callSid
```

## Components and Interfaces

### `main.py` — Web app and WebSocket handler

Responsibilities:
- `POST /incoming-call`: Validates the `X-Twilio-Signature` header against `TWILIO_AUTH_TOKEN` (Requirement 12). The URL used for validation is built as `PUBLIC_BASE_URL + "/incoming-call"`, never from `request.url`. Behind ngrok the app only sees `localhost`, so using `request.url` would make every validation fail. On success, returns TwiML containing `<Connect><ConversationRelay url="wss://<host from PUBLIC_BASE_URL>/ws" welcomeGreeting="..."/></Connect>`. The `wss://` URL is built by taking `PUBLIC_BASE_URL`, swapping `https://` for `wss://`, and adding `/ws`. On failure, returns HTTP 403 with no body.
- `WS /ws`: Accepts the Twilio ConversationRelay WebSocket. Maintains an in-memory dict `call_histories: dict[str, list]` keyed by `callSid`, holding each call's conversation turns. Each incoming message is parsed as JSON and routed by its `type` field:
  - `setup`: create `call_histories[callSid] = []`.
  - `prompt`: read `voicePrompt`, `await ai_module.get_reply(history, voicePrompt, known_areas)`, append the turn to history, send the reply back as a `{"type": "text", "token": reply, "last": true}` message.
  - `interrupt`: the caller spoke over the agent. Log it and do nothing else (Phase 1 keeps no partial-speech state).
  - `dtmf`: the caller pressed a phone key. Log the key and ignore it (Phase 1 has no keypad menu).
  - `error`: Twilio reports a problem. Log the description and keep the loop running.
  - Any other `type`: log "unknown message type" and ignore it.
  - Each message is handled inside its own `try/except`. Bad JSON, a missing field (such as no `voicePrompt`), or an unexpected message is logged and skipped, so one bad message can never crash the loop. Only a real disconnect ends the loop.
  - On WebSocket close (normal or error): log the event, delete `call_histories[callSid]` if present (Requirement 1.4, 1.5).
- Startup event: load and validate the Food_List once via `food_search.load_food_places()`; store the Known_Areas and the parsed Food_Place list in app state. Stop startup with a clear error if loading fails (Requirement 10.10, 10.11).
- Startup event: validate required `.env` variables are present via `config.py`; stop startup with a clear error naming the missing variable if not (Requirement 11.4).

### `ai_module.py` — Claude isolation layer

This is the only module that imports the Anthropic SDK (Requirement 9.1). It uses the official `anthropic` package (`from anthropic import AsyncAnthropic`).

Public interface:

```python
async def get_reply(history: list[dict], caller_text: str, known_areas: list[str]) -> str:
    """Send the caller's latest text plus history to Claude, run any
    requested find_open_food tool call, and return Meal Angel's reply text."""
```

`get_reply` is `async` (Requirement 9.2) and uses the SDK's async client (`client = AsyncAnthropic(api_key=...)`, then `await client.messages.create(...)`) (Requirement 9.3). While one call waits for Claude, FastAPI can keep serving other callers. `food_search.find_open_food` is a fast pure function, so it is called directly without `await`.

Internals:
- Builds a system prompt (built once, as a constant string, with `known_areas` interpolated) that covers: warm/patient tone (Req 7.1, 7.2), answer only from `find_open_food` results (Req 7.3), reply length limits (Req 7.4), crisis guidance text for 988/911 (Req 8.1–8.4), emergency guidance (Req 7.5), and the area-mapping instruction (Req 2.3). The prompt is passed in the `system` parameter of `client.messages.create`.
- Declares one Claude tool, `find_open_food`, with an `input_schema` holding a single string property `area` (Requirement 9.5). ([Claude tool use docs](https://docs.anthropic.com/en/docs/build-with-claude/tool-use))
- Reads the model name from one module-level constant, `CLAUDE_MODEL_NAME = "claude-haiku-5-5"` (Requirement 9.10), chosen for speed and low cost on a voice call.
- Keeps the conversation as a list of messages with role `"user"` or `"assistant"` (Requirement 9.4).
- When Claude's response contains a `tool_use` content block:
  - If the tool name is `find_open_food`, call `food_search.find_open_food(area)`, append Claude's assistant message to the messages, then append a `user` message holding a `tool_result` block whose `tool_use_id` matches the `tool_use` block's id. Call Claude again (Requirement 9.6).
  - If the tool name is anything else, log the event and send a `tool_result` block with `is_error: true` instead of calling anything (Requirement 9.8).
- When Claude's response has no `tool_use` block, return the text of its text blocks as the reply (Requirement 9.7).
- Wraps the Claude call in a `try/except`. On exception or timeout, returns a fixed, kind fallback string (e.g. "I'm sorry, I had trouble hearing that. Could you say that again?") and logs the error (Requirement 9.9). This fallback never raises, so `main.py` always has text to speak.

### `food_search.py` — Pure food-place search logic

Responsibilities:
- `load_food_places(path="data/food_places.json") -> list[FoodPlace]`: reads and validates the JSON file. Raises a `FoodListError` with a message naming the file and the problem if a record is missing a required field or has an invalid `type` (Requirement 10.11).
- `known_areas(food_places: list[FoodPlace]) -> list[str]`: returns the distinct `area` values (Requirement 10.9, 2.2 support).
- `find_open_food(area: str, food_places: list[FoodPlace], now: datetime | None = None) -> FoodSearchResult`:
  - Normalizes `area` by trimming, collapsing internal whitespace, and lowercasing before comparing against each place's normalized area (Requirement 3.2).
  - Defaults `now` to the current time in `America/Phoenix` when not supplied; accepts a fixed `now` for tests (Requirement 3.1, 3.10).
  - A place is Open_Now if any of its `Schedule_Entry` records covers the current weekday and `entry.open <= now.time() < entry.close` (open-inclusive, close-exclusive, per Requirement 3.5/3.6).
  - Returns up to 3 matching Open_Now places (Requirement 3.3), each with name, type, address, today's hours, and notes (Requirement 3.4).
  - If no place is Open_Now in the area, searches forward (same day first, then up to 7 more days) for the earliest future opening and returns it alongside an empty open-places list (Requirement 6.1, 6.2). If none is found within that window, returns an empty open-places list and no next opening (Requirement 6.4 support).

Data classes (plain `dataclasses`, no ORM):

```python
@dataclass(frozen=True)
class ScheduleEntry:
    weekdays: list[int]   # 0=Monday ... 6=Sunday
    open_time: time
    close_time: time

@dataclass(frozen=True)
class FoodPlace:
    name: str
    place_type: str        # one of PLACE_TYPES
    address: str
    area: str
    schedule: list[ScheduleEntry]
    notes: str

@dataclass(frozen=True)
class FoodSearchResult:
    open_places: list[FoodPlace]
    next_opening: NextOpening | None

@dataclass(frozen=True)
class NextOpening:
    place: FoodPlace
    opens_at: datetime
```

### `config.py` — Settings and secrets

- Loads `.env` (via `python-dotenv`) into a small `Settings` object with fields: `twilio_account_sid`, `twilio_auth_token`, `anthropic_api_key`, `public_base_url`, `skip_signature_validation` (bool, local-testing only).
- `PUBLIC_BASE_URL` is the public https address of the app, for example `https://abc123.ngrok-free.app`. It is listed in both `.env` and `.env.example` (empty in the example). `config.py` strips any trailing `/` and requires it to start with `https://`. Update it in `.env` each time ngrok gives a new address.
- The full list of `.env` variables is: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `PUBLIC_BASE_URL`, plus the optional local-testing skip option.
- Validates required fields (including `PUBLIC_BASE_URL`) are non-empty at import/startup time and raises a clear `ConfigError` naming the missing or invalid variable (Requirement 11.4).
- Never logs secret values (Requirement 11.5); only module that reads `os.environ` for these variables.

### `requirements.txt` — Dependencies

`fastapi`, `uvicorn`, `twilio` (signature validation), `anthropic` (Claude SDK), `python-dotenv`, plus test-only `pytest`, `pytest-asyncio`, `hypothesis`, and `httpx` (needed by FastAPI's `TestClient`).

### `data/food_places.json` — Food_List

A plain JSON array of 5 Food_Place records (per Requirement 10.5–10.8), each marked as sample data with a `"sample_data": true` field and a `notes` or top-level comment-like field stating the data is invented. Example shape:

```json
[
  {
    "name": "Example Gurdwara",
    "type": "gurdwara",
    "address": "123 Example Rd, Phoenix, AZ",
    "area": "Phoenix",
    "schedule": [
      {"weekdays": [0,1,2,3,4,5,6], "open": "06:00", "close": "20:00"}
    ],
    "notes": "Serves langar every day. Everyone is welcome; remove shoes before entering.",
    "sample_data": true
  }
]
```

## Data Models

```mermaid
classDiagram
    class FoodPlace {
      +str name
      +str place_type
      +str address
      +str area
      +ScheduleEntry[] schedule
      +str notes
      +bool sample_data
    }
    class ScheduleEntry {
      +int[] weekdays
      +time open_time
      +time close_time
    }
    class FoodSearchResult {
      +FoodPlace[] open_places
      +NextOpening next_opening
    }
    class NextOpening {
      +FoodPlace place
      +datetime opens_at
    }
    FoodPlace "1" --> "many" ScheduleEntry
    FoodSearchResult --> FoodPlace
    FoodSearchResult --> NextOpening
    NextOpening --> FoodPlace
```

Conversation history held in memory in `main.py` is a plain list of dicts, e.g. `{"role": "user" | "assistant", "content": str}`, scoped per `callSid` and discarded when the call ends (Requirement 1.4). No database and no persistence of call data (Requirement 15.1).

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

`food_search.py` is a pure function module (no I/O, no network, no randomness except the injected clock), which makes it a strong fit for property-based testing. The following properties were derived from the acceptance criteria in Requirements 3, 6, and 10, after a prework analysis and redundancy reflection that combined overlapping criteria (for example, folding the "next opening" criteria 6.1, 6.2, and 6.5 into one property, and keeping the general Open_Now invariant separate from area-string normalization).

### Property 1: Returned places are always open now

For any list of Food_Place records, any area string, and any current time, every Food_Place returned in `open_places` by `find_open_food` SHALL be Open_Now at that current time.

**Validates: Requirements 3.8**

### Property 2: Area matching ignores case and extra whitespace

For any list of Food_Place records and any area string, searching with that area string, or with any version of it that has different letter casing or extra/collapsed whitespace, SHALL return the same set of matching places.

**Validates: Requirements 3.2**

### Property 3: Multiple schedule entries combine with OR

For any Food_Place with two or more Schedule_Entry records covering the current weekday, the place SHALL be treated as Open_Now if the current time falls within at least one of those entries, regardless of the others.

**Validates: Requirements 3.7**

### Property 4: At most 3 results

For any list of Food_Place records and any area, the number of places in `open_places` returned by `find_open_food` SHALL never exceed 3.

**Validates: Requirements 3.3**

### Property 5: Returned records carry all required fields

For any Food_Place returned by `find_open_food`, the record SHALL include a non-empty name, Place_Type, address, today's hours, and notes (notes may be an empty string but the field SHALL be present).

**Validates: Requirements 3.4**

### Property 6: Next opening is the earliest future opening within 7 days

For any list of Food_Place records, any area, and any current time at which no place in that area is Open_Now, if `find_open_food` returns a next opening, its opening time SHALL be strictly later than the current time, SHALL fall within 7 days of the current time, and SHALL be the earliest such opening among all Food_Place records in that area.

**Validates: Requirements 6.1, 6.2, 6.5**

### Property 7: Repeated searches are idempotent

For any list of Food_Place records, any area, and any fixed current time, calling `find_open_food` twice with the same arguments SHALL return equal results both times.

**Validates: Requirements 3.9**

### Property 8: Food_List JSON round-trip

For any valid list of Food_Place records, writing the list to JSON and loading it back SHALL produce a list of Food_Place records equivalent to the original.

**Validates: Requirements 10.12**

## Error Handling

- **Bad or unexpected WebSocket message**: invalid JSON, a missing field, an `error` message from Twilio, or an unknown `type` is logged and skipped inside a per-message `try/except`. The loop keeps running until the socket really disconnects.
- **Invalid Twilio signature** (Requirement 12.2): `main.py` returns HTTP 403 with an empty body; no TwiML or call data is processed. Logged at warning level without logging the signature or auth token.
- **Local testing without signature validation** (Requirement 12.3): when `skip_signature_validation` is set in `.env`, `main.py` skips the check and logs a warning once at startup so it is never silently skipped in production use.
- **Invalid or missing Food_List** (Requirement 10.11): `food_search.load_food_places` raises `FoodListError(message)` naming the file path and the specific problem (missing field, bad type value, bad time format). `main.py`'s startup event lets this exception stop the app with that message printed, rather than starting in a broken state.
- **Missing required `.env` variable** (Requirement 11.4): `config.py` raises `ConfigError(message)` naming the missing variable (including `PUBLIC_BASE_URL`, which must also start with `https://`); `main.py` lets this stop startup with that message.
- **Claude call fails or times out** (Requirement 9.9): `ai_module.get_reply` catches the exception, logs it (without secret values), and returns a fixed kind fallback sentence so the caller always hears something sensible instead of dead air or a crash.
- **Claude requests an unknown tool** (Requirement 9.8): `ai_module.py` logs the event and returns a `tool_result` block marked `is_error` to Claude instead of calling any function, so the AI_Module never attempts to execute an arbitrary or unexpected tool name.
- **WebSocket closes unexpectedly** (Requirement 1.5): `main.py` catches the disconnect in the WebSocket loop, logs the `callSid` and reason, and removes that call's entry from `call_histories` so memory does not grow across calls.
- **Caller in immediate danger or expressing hopelessness** (Requirements 7.5, 7.7, 8.1–8.5): handled entirely through the system prompt sent to Claude; there is no separate code path, since this is conversational behavior rather than a deterministic branch. Reviewed through example-based conversation transcripts rather than automated assertions, because natural-language tone is not mechanically checkable.

## Testing Strategy

**Unit tests** (`pytest`, no network, no real Twilio credentials or Anthropic API key — Requirement 13.6):
- `food_search.py`: open places, closed places, exact open/close boundary times (edge cases per Requirement 3.5/3.6), multiple schedule entries, area matching with mixed case and extra spaces, the 3-place limit, and the next-opening result when nothing is open (Requirement 13.3).
- `food_search.load_food_places` against the real `data/food_places.json`: valid load, correct Known_Areas derivation, the weekly coverage rule from Requirement 10.7 (every weekday minute covered except at most 2 hours/day), and presence of the daily gurdwara with langar notes (Requirement 10.8, 13.5).
- `config.py`: missing-variable error naming the variable (including `PUBLIC_BASE_URL`); trailing slash removed from `PUBLIC_BASE_URL`; successful load with all variables present.
- `main.py`: signature validation success/failure using a constructed signature (no live network call), including a test where the request's own host is `localhost` but the signature was built from `PUBLIC_BASE_URL`, which must pass; TwiML shape of the `/incoming-call` response, including the `wss://.../ws` URL built from `PUBLIC_BASE_URL`; WebSocket handling using FastAPI's `TestClient` WebSocket test support, with `ai_module.get_reply` replaced by an async mock so no real Claude call is made. Cases: `setup`, `prompt`, `interrupt`, `dtmf`, and `error` messages are each handled without closing the socket; an unknown type, invalid JSON, and a `prompt` with no `voicePrompt` are ignored and the next valid message still gets a reply; the call history is discarded on close.
- `ai_module.py`: tests are `async` (using `pytest-asyncio`) and replace the `AsyncAnthropic` client with a mock (Requirement 13.7). Cases: a plain text reply; a `tool_use` block for `find_open_food` followed by a final text reply, checking that `food_search.find_open_food` runs and the `tool_result` references the `tool_use` id; a `tool_use` block for an unknown tool, which produces an `is_error` `tool_result` and a log entry; a client exception, which produces the fixed fallback text. These are example/mock-based tests, not property tests, since they exercise integration with a mocked external SDK rather than a pure function (Requirement 9).

**Property-based tests** (Requirement 13.4), using the `hypothesis` library (chosen because it is the standard, actively maintained property-based testing library for Python and integrates directly with `pytest`):
- Minimum 100 iterations per property test (Hypothesis's default `max_examples=100` or higher, configured explicitly).
- Each test tagged with a comment referencing its design property, in the format:
  `# Feature: meal-angel-voice-agent, Property {number}: {property text}`
- One Hypothesis test per correctness property above, generating random `FoodPlace`/`ScheduleEntry` lists, area strings (including case/whitespace variants), and `datetime` values within `America/Phoenix`:
  - Property 1 → `test_returned_places_are_open_now`
  - Property 2 → `test_area_matching_ignores_case_and_whitespace`
  - Property 3 → `test_multiple_schedule_entries_combine_with_or`
  - Property 4 → `test_at_most_three_results`
  - Property 5 → `test_results_have_required_fields`
  - Property 6 → `test_next_opening_is_earliest_future_opening`
  - Property 7 → `test_repeated_search_is_idempotent`
  - Property 8 → `test_food_list_json_round_trip`

**Balance**: unit tests stay few and example-focused (specific boundary times, one real data file, mocked integration points); property tests carry the weight of covering the wide input space of random schedules, areas, and times, per the project's testing requirements.

**Manual/example checks outside automated tests**: conversational tone, crisis-line wording, and etiquette-tip phrasing (Requirements 5, 7, 8) are verified by reading sample conversation transcripts during development, since they depend on Claude's natural-language output rather than deterministic code.
