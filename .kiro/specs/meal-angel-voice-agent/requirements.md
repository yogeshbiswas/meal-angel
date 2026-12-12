# Requirements Document

## Introduction

Meal Angel is a free 24/7 phone line that helps hungry people find a free meal near them right now. In Phase 1, a caller dials a Twilio phone number and talks with an AI voice agent named "Meal Angel". The agent greets the caller warmly, asks where they are, and names 1 to 3 free food places that are open at that moment, with name, address, and today's hours. For places of worship, the agent explains that everyone is welcome and shares simple etiquette tips. If nothing is open, the agent says so kindly and names the next place that opens.

The system is a small Python 3 FastAPI application. Twilio ConversationRelay connects the call to the application over a WebSocket. Anthropic Claude is called from one small module so the provider can be switched later. Callers rarely say an exact area name, so Claude receives the list of known areas and maps what the Caller says (for example "near Walmart on Camelback" or "downtown") to one known area before it calls the find_open_food(area) tool to search a JSON food list. If the Caller sounds hopeless or mentions self-harm, the agent gently shares the 988 Suicide & Crisis Lifeline and then keeps helping find food. The code is kept simple, small, and well-commented because the author is a beginner.

Out of scope for Phase 1: sending SMS, morning check calls to food places, restaurants or families sharing food, "Helping Hands" volunteers, a database, and cloud deployment.

## Glossary

- **Meal_Angel_App**: The FastAPI application that answers Twilio webhooks and runs the ConversationRelay WebSocket.
- **Caller**: A person who phones the Twilio number.
- **Voice_Agent**: The conversational behavior of Meal Angel, driven by the AI_Module and its system prompt.
- **AI_Module**: The single Python module (ai_module.py) that calls Anthropic Claude. It is the only module that imports the Anthropic_SDK.
- **Claude**: The Anthropic generative AI model used in Phase 1, identified by the constant CLAUDE_MODEL_NAME with the value "claude-haiku-5-5".
- **Anthropic_SDK**: The official "anthropic" Python package, used through its asynchronous client AsyncAnthropic.
- **Tool_Use_Block**: A tool_use content block in a Claude response, requesting a call to a named tool with arguments.
- **Tool_Result_Block**: A tool_result content block that the AI_Module sends back to Claude with the outcome of a requested tool call.
- **Food_Place**: One record in the Food_List describing a free food location.
- **Food_List**: The file data/food_places.json containing Food_Place records.
- **Known_Areas**: The list of distinct area values found in the Food_List, derived from the Food_Place records.
- **Crisis_Line**: The 988 Suicide & Crisis Lifeline, reachable by calling or texting 988.
- **Place_Type**: One of: food pantry, soup kitchen, gurdwara, temple, church, mosque.
- **Place_Of_Worship**: A Food_Place whose Place_Type is gurdwara, temple, church, or mosque.
- **Schedule_Entry**: A pair of weekdays and an opening and closing time, stored inside a Food_Place.
- **Food_Search**: The Python function that implements find_open_food(area) over the Food_List.
- **Open_Now**: A state in which the current time in America/Phoenix falls within a Schedule_Entry for the current weekday of a Food_Place.
- **Incoming_Call_Webhook**: The HTTP endpoint Twilio calls when a call arrives.
- **ConversationRelay**: The Twilio service that streams speech-to-text and text-to-speech between the call and the WebSocket.
- **TwiML**: The XML instructions Twilio reads to control a call.
- **Public_Base_URL**: The public https address of the Meal_Angel_App, set in the PUBLIC_BASE_URL variable (for example https://abc123.ngrok-free.app), without a trailing slash.
- **Env_File**: The local .env file holding TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, ANTHROPIC_API_KEY, and PUBLIC_BASE_URL.
- **Env_Example_File**: The file .env.example listing the same variable names with empty values.
- **WebSocket_Message**: A JSON message that ConversationRelay sends over the WebSocket, identified by its type field: setup, prompt, interrupt, dtmf, or error.
- **Sample_Data**: Invented Food_Place records that are not real places.
- **README**: The README.md file in the project root.

## Requirements

### Requirement 1: Answer Incoming Calls

**User Story:** As a Caller, I want to phone a number and reach Meal Angel, so that I can get help finding food without needing a smartphone or internet.

#### Acceptance Criteria

1. WHEN Twilio sends a request to the Incoming_Call_Webhook, THE Meal_Angel_App SHALL respond with TwiML containing a Connect element with a ConversationRelay element that points to the Meal_Angel_App WebSocket URL.
2. THE Meal_Angel_App SHALL set the ConversationRelay welcome greeting to a warm greeting that introduces the Voice_Agent as "Meal Angel".
3. WHEN ConversationRelay sends a WebSocket connection to the Meal_Angel_App, THE Meal_Angel_App SHALL accept the connection and process messages for that call.
4. WHEN the call ends, THE Meal_Angel_App SHALL discard the conversation history for that call.
5. IF the WebSocket connection closes unexpectedly, THEN THE Meal_Angel_App SHALL log the event and release the resources for that call.
6. THE Meal_Angel_App SHALL build the ConversationRelay WebSocket URL by replacing "https://" in the Public_Base_URL with "wss://" and appending "/ws".
7. WHEN the Meal_Angel_App receives a WebSocket_Message of type setup, THE Meal_Angel_App SHALL create an empty conversation history for the call.
8. WHEN the Meal_Angel_App receives a WebSocket_Message of type prompt, THE Meal_Angel_App SHALL pass the Caller's spoken text to the AI_Module, add the turn to the conversation history, and send the reply text back over the WebSocket as a text message.
9. WHEN the Meal_Angel_App receives a WebSocket_Message of type interrupt, dtmf, or error, THE Meal_Angel_App SHALL log the message and continue processing further messages.
10. IF the Meal_Angel_App receives a WebSocket_Message with an unknown type, THEN THE Meal_Angel_App SHALL log an unknown-message-type entry and ignore the message.
11. IF the Meal_Angel_App receives a WebSocket_Message that contains invalid JSON or lacks a required field, THEN THE Meal_Angel_App SHALL log the problem, skip that message, and keep the WebSocket loop running.

### Requirement 2: Ask for Location

**User Story:** As a Caller, I want Meal Angel to ask where I am, so that she can find food near me.

#### Acceptance Criteria

1. WHEN the call begins, THE Voice_Agent SHALL ask the Caller for a city, neighborhood, or nearby streets.
2. WHEN the Caller states a location, THE Voice_Agent SHALL map the location to exactly one area from the Known_Areas before calling find_open_food with that area as the argument.
3. THE AI_Module SHALL include the Known_Areas in the system prompt sent to Claude, together with an instruction to map informal descriptions such as "near Walmart on Camelback" or "downtown" to one known area.
4. IF the Voice_Agent cannot determine which one area from the Known_Areas matches the Caller's location, THEN THE Voice_Agent SHALL ask the Caller one simple follow-up question to clarify the location.
5. IF the Caller does not state a location, THEN THE Voice_Agent SHALL ask again using different, simple words.
6. WHEN the Caller gives a location that matches none of the Known_Areas, THE Voice_Agent SHALL tell the Caller that no places are known for that location and ask for a nearby city or neighborhood.

### Requirement 3: Find Places Open Now

**User Story:** As a Caller, I want to hear only places that are open right now, so that I do not travel to a closed door.

#### Acceptance Criteria

1. WHEN Food_Search receives an area, THE Food_Search SHALL read the current date and time in the America/Phoenix time zone.
2. WHEN Food_Search receives an area, THE Food_Search SHALL return the Food_Place records whose area matches the requested area, ignoring letter case, surrounding whitespace, and repeated whitespace between words, and that are Open_Now.
3. THE Food_Search SHALL return at most 3 Food_Place records per call.
4. THE Food_Search SHALL include name, Place_Type, address, today's hours, and notes for each returned Food_Place.
5. WHERE the current time equals a Schedule_Entry opening time, THE Food_Search SHALL treat the Food_Place as Open_Now.
6. WHERE the current time equals a Schedule_Entry closing time, THE Food_Search SHALL treat the Food_Place as not Open_Now.
7. WHERE a Food_Place has multiple Schedule_Entry records for the current weekday, THE Food_Search SHALL treat the Food_Place as Open_Now if any one of them contains the current time.
8. FOR ALL Food_Place records returned by Food_Search, each returned record SHALL be Open_Now at the time of the search (invariant property).
9. FOR ALL repeated calls to Food_Search with the same area and the same current time, THE Food_Search SHALL return the same result (idempotence property).
10. THE Food_Search SHALL accept the current time as an optional parameter so that tests can supply a fixed time.

### Requirement 4: Share Place Details

**User Story:** As a Caller, I want to hear the name, address, and today's hours of each place, so that I can find it and know how long it is open.

#### Acceptance Criteria

1. WHEN Food_Search returns one or more Food_Place records, THE Voice_Agent SHALL speak the name, address, and today's hours of each place.
2. THE Voice_Agent SHALL present no more than 3 places in one answer.
3. WHEN the Voice_Agent speaks a time, THE Voice_Agent SHALL use spoken-style times such as "five thirty in the evening".
4. WHEN the Caller asks for an address or hours to be repeated, THE Voice_Agent SHALL repeat the requested details.
5. THE Voice_Agent SHALL give details for one place at a time and pause for the Caller before moving to the next place.

### Requirement 5: Welcome at Places of Worship

**User Story:** As a Caller visiting a place of worship for the first time, I want to know I am welcome and what to expect, so that I feel comfortable going.

#### Acceptance Criteria

1. WHEN the Voice_Agent presents a Place_Of_Worship, THE Voice_Agent SHALL tell the Caller that everyone is welcome regardless of religion.
2. WHEN the Voice_Agent presents a Place_Of_Worship, THE Voice_Agent SHALL share simple etiquette tips taken from the notes field of that Food_Place.
3. WHEN the Voice_Agent presents a gurdwara, THE Voice_Agent SHALL mention that the free meal is called langar.
4. WHERE the notes field of a Place_Of_Worship contains no etiquette tips, THE Voice_Agent SHALL offer to share general etiquette tips and avoid inventing specific rules.
5. WHEN the Voice_Agent presents a food pantry or soup kitchen, THE Voice_Agent SHALL omit etiquette tips for places of worship.

### Requirement 6: Handle Nothing Open

**User Story:** As a Caller, I want a kind answer when nothing is open, so that I know what to do next.

#### Acceptance Criteria

1. IF Food_Search finds no Open_Now Food_Place in the requested area, THEN THE Food_Search SHALL return an empty list of open places together with the next Food_Place in that area that opens later today.
2. IF no Food_Place in the requested area opens later today, THEN THE Food_Search SHALL return the next Food_Place in that area that opens on the following days, searching up to 7 days ahead.
3. WHEN Food_Search returns no open places and a next opening, THE Voice_Agent SHALL kindly tell the Caller that nothing is open now and give the name, address, day, and opening time of the next place.
4. IF Food_Search returns no open places and no next opening, THEN THE Voice_Agent SHALL kindly tell the Caller that no known places are available and suggest the Caller try a nearby area.
5. FOR ALL Food_Search results with no open places, the next opening time SHALL be later than the current time (invariant property).

### Requirement 7: Warm Voice and Tone

**User Story:** As a Caller, I want Meal Angel to speak like a caring friend, so that I feel respected and unhurried.

#### Acceptance Criteria

1. THE AI_Module SHALL send Claude a system prompt that defines a warm, kind, patient tone, simple words, and short sentences.
2. THE AI_Module SHALL send Claude a system prompt that instructs the Voice_Agent to avoid judging the Caller and to avoid rushing the Caller.
3. THE AI_Module SHALL send Claude a system prompt that instructs the Voice_Agent to answer only with information returned by find_open_food and to avoid inventing places, addresses, or hours.
4. THE AI_Module SHALL send Claude a system prompt that instructs the Voice_Agent to keep each spoken reply to at most 3 short sentences, except when listing place details.
5. WHEN the Caller says they are in immediate danger, THE Voice_Agent SHALL tell the Caller to call 911 for emergencies and then continue helping find food.
6. WHEN the Caller finishes, THE Voice_Agent SHALL wish the Caller well and say goodbye.
7. THE AI_Module SHALL send Claude a system prompt that instructs the Voice_Agent to respond to hopelessness or mentions of self-harm with a gentle, caring tone and without judgment.

### Requirement 8: Crisis Support

**User Story:** As a Caller who feels hopeless or may hurt myself, I want Meal Angel to gently point me to crisis help, so that I know where to turn while still getting food.

#### Acceptance Criteria

1. WHEN the Caller sounds hopeless or mentions hurting themselves, THE Voice_Agent SHALL gently tell the Caller that the Crisis_Line is available by calling or texting 988.
2. WHEN the Voice_Agent shares the Crisis_Line, THE Voice_Agent SHALL tell the Caller to call 911 for emergencies.
3. WHEN the Voice_Agent has shared the Crisis_Line and 911 guidance, THE Voice_Agent SHALL continue helping the Caller find food.
4. THE AI_Module SHALL send Claude a system prompt that contains the Crisis_Line guidance from criteria 1 to 3.
5. WHILE the Caller remains in the same call after hearing the Crisis_Line, THE Voice_Agent SHALL share the Crisis_Line again only when the Caller asks for it or again expresses hopelessness or self-harm.

### Requirement 9: Isolated AI Provider

**User Story:** As a developer, I want the AI provider isolated in one small module, so that I can switch providers later by changing one file.

#### Acceptance Criteria

1. THE AI_Module SHALL be the only module in the Meal_Angel_App that imports or calls the Anthropic_SDK.
2. THE AI_Module SHALL expose one asynchronous function named get_reply that accepts the conversation history, the latest Caller text, and the Known_Areas, and returns the reply text, so that a slow Claude response does not block other calls.
3. THE AI_Module SHALL call Claude through the AsyncAnthropic client of the Anthropic_SDK.
4. THE AI_Module SHALL store the conversation history as a list of messages whose role is either "user" or "assistant".
5. THE AI_Module SHALL declare the find_open_food tool to Claude using Claude tool use, with one string input parameter named area.
6. WHEN Claude returns a Tool_Use_Block for find_open_food, THE AI_Module SHALL run Food_Search with the supplied area and send the result back to Claude as a Tool_Result_Block that references the id of the Tool_Use_Block.
7. WHEN Claude returns a final reply that contains no Tool_Use_Block, THE AI_Module SHALL return the text of that reply as the reply text.
8. IF Claude returns a Tool_Use_Block for a tool that is not find_open_food, THEN THE AI_Module SHALL send Claude a Tool_Result_Block that marks an error and log the event.
9. IF the Claude call fails or times out, THEN THE Meal_Angel_App SHALL speak a kind fallback message asking the Caller to try again and log the error.
10. THE AI_Module SHALL read the model name from a single named constant CLAUDE_MODEL_NAME with the value "claude-haiku-5-5".

### Requirement 10: Food Places Data File

**User Story:** As a developer, I want the food places stored in a simple JSON file, so that I can read and edit them without a database.

#### Acceptance Criteria

1. THE Food_List SHALL be stored at data/food_places.json.
2. THE Food_List SHALL contain, for each Food_Place, the fields name, type, address, area, schedule, and notes.
3. THE Food_List SHALL store schedule as a list of Schedule_Entry records, each with a list of weekdays, an opening time, and a closing time in 24-hour HH:MM format.
4. THE Food_List SHALL restrict the type field to a Place_Type value.
5. THE Food_List SHALL contain exactly 5 Food_Place records in the Phoenix and Scottsdale area.
6. THE Food_List SHALL mark every Food_Place as Sample_Data using a visible field or label, including a statement that the data is not real.
7. THE Food_List SHALL spread the Schedule_Entry records of the 5 Food_Place records across the week, including morning, evening, and weekend entries, so that for every minute of every weekday at least one Food_Place is Open_Now, except for at most 2 hours per day.
8. THE Food_List SHALL include one gurdwara with a Schedule_Entry that covers all 7 weekdays and is open for at least 10 hours each day, and the notes of that gurdwara SHALL state that it serves langar every day.
9. THE Meal_Angel_App SHALL provide the Known_Areas by deriving the distinct area values from the Food_List, so that no separate area list needs to be maintained.
10. WHEN the Meal_Angel_App starts, THE Meal_Angel_App SHALL load the Food_List and validate that every Food_Place has all required fields.
11. IF the Food_List is missing or contains an invalid Food_Place, THEN THE Meal_Angel_App SHALL stop startup with an error message naming the file and the problem.
12. FOR ALL valid Food_List files, loading the file, writing it back as JSON, and loading it again SHALL produce an equivalent list of Food_Place records (round-trip property).

### Requirement 11: Secrets Handling

**User Story:** As a developer, I want all secrets kept in a .env file that is never committed, so that my keys stay private.

#### Acceptance Criteria

1. THE Meal_Angel_App SHALL read TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, ANTHROPIC_API_KEY, and PUBLIC_BASE_URL from the Env_File.
2. THE Env_Example_File SHALL list TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, ANTHROPIC_API_KEY, and PUBLIC_BASE_URL with empty values.
3. THE .gitignore file SHALL list the Env_File so that git ignores it.
4. IF a required variable is missing or empty at startup, THEN THE Meal_Angel_App SHALL stop startup with an error message naming the missing variable.
5. THE Meal_Angel_App SHALL exclude secret values from all log output and all source files.
6. IF PUBLIC_BASE_URL does not start with "https://" at startup, THEN THE Meal_Angel_App SHALL stop startup with an error message naming PUBLIC_BASE_URL.
7. WHEN the Meal_Angel_App loads PUBLIC_BASE_URL, THE Meal_Angel_App SHALL remove any trailing "/" from the value.

### Requirement 12: Twilio Request Validation

**User Story:** As a developer, I want to confirm that calls really come from Twilio, so that strangers cannot use my AI quota.

#### Acceptance Criteria

1. WHEN the Incoming_Call_Webhook receives a request, THE Meal_Angel_App SHALL validate the X-Twilio-Signature header using TWILIO_AUTH_TOKEN.
2. IF the X-Twilio-Signature validation fails, THEN THE Meal_Angel_App SHALL respond with HTTP status 403 and return no TwiML.
3. WHERE the developer sets a local-testing option in the Env_File to skip signature validation, THE Meal_Angel_App SHALL skip the validation and log a warning at startup.
4. WHEN the Meal_Angel_App validates the X-Twilio-Signature header, THE Meal_Angel_App SHALL build the validation URL from the Public_Base_URL followed by "/incoming-call" and avoid using the URL of the received request, because the application sees a localhost URL behind ngrok.

### Requirement 13: Simple Code and Tests

**User Story:** As a beginner developer, I want small, well-commented code and clear tests, so that I can understand, run, and trust it.

#### Acceptance Criteria

1. THE Meal_Angel_App SHALL place code in a small set of modules, each with a single purpose: web app, AI_Module, Food_Search, and configuration.
2. THE Meal_Angel_App SHALL include a plain-language comment on every function and a module-level comment in every Python file.
3. THE project SHALL include pytest tests for Food_Search covering open places, closed places, boundary times, multiple Schedule_Entry records, area matching (including letter case and extra spaces), the 3-place limit, and the next-opening result.
4. THE project SHALL include property-based pytest tests for the invariant and idempotence properties of Food_Search.
5. THE project SHALL include a pytest test that loads the real data/food_places.json and checks that it is valid, that the Known_Areas are derived correctly, that the schedules meet the coverage rule in Requirement 10 criterion 7, and that the daily gurdwara is present.
6. THE project SHALL run all tests without network access, Twilio credentials, or an Anthropic API key.
7. THE project SHALL include asynchronous pytest tests for the AI_Module, run with pytest-asyncio, that replace the AsyncAnthropic client with a mock and cover a plain text reply, a Tool_Use_Block for find_open_food followed by a final reply, a Tool_Use_Block for an unknown tool, and a client error that produces the fallback message.
8. THE project SHALL list its Python dependencies in a requirements.txt file that includes fastapi, uvicorn, twilio, anthropic, python-dotenv, pytest, pytest-asyncio, hypothesis, and httpx, and excludes the google-genai package.
9. THE project SHALL include pytest tests for the configuration module covering a missing variable error that names the variable (including PUBLIC_BASE_URL), a PUBLIC_BASE_URL that does not start with "https://", removal of a trailing "/" from PUBLIC_BASE_URL, and a successful load with all variables present.
10. THE project SHALL include pytest tests for signature validation covering a valid signature, an invalid signature, and a request whose own host is localhost but whose signature was built from the Public_Base_URL and "/incoming-call", which must pass.
11. THE project SHALL include a pytest test that checks the TwiML from the Incoming_Call_Webhook contains a ConversationRelay URL of the form wss:// plus the Public_Base_URL host plus /ws.
12. THE project SHALL include pytest tests for the WebSocket handler that replace get_reply with an asynchronous mock and cover setup, prompt, interrupt, dtmf, and error messages, an unknown message type, invalid JSON, a prompt without voicePrompt followed by a valid prompt that still receives a reply, and discarding the call history on close.

### Requirement 14: Run Instructions

**User Story:** As a beginner developer, I want step-by-step instructions, so that I can run Meal Angel locally and test it by phone.

#### Acceptance Criteria

1. THE README SHALL include a section that lists the prerequisites: Python 3, a Twilio account with a phone number, an Anthropic API key, and ngrok.
2. THE README SHALL include numbered steps for creating a virtual environment, installing dependencies, copying .env.example to .env, and filling in the keys.
3. THE README SHALL include numbered steps for starting the app with uvicorn, starting ngrok, and setting the Twilio phone number's incoming-call webhook to the ngrok URL.
4. THE README SHALL include the command to run the tests.
5. THE README SHALL state that the food places in Phase 1 are Sample_Data and not real.
6. THE README SHALL list what is out of scope for Phase 1.
7. THE README SHALL state that the Env_File must never be committed.
8. THE README SHALL include a step that sets PUBLIC_BASE_URL in the Env_File to the ngrok https URL.
9. THE README SHALL state that the developer must update PUBLIC_BASE_URL in the Env_File, restart the app, and update the Twilio webhook whenever ngrok restarts and issues a new URL.

### Requirement 15: Phase 1 Scope

**User Story:** As the project owner, I want Phase 1 limited to the voice lookup, so that the hackathon scope stays achievable.

#### Acceptance Criteria

1. THE Meal_Angel_App SHALL omit SMS sending, morning check calls to food places, restaurant or family food sharing, Helping Hands volunteer features, a database, and cloud deployment.
2. THE Meal_Angel_App SHALL use the time zone America/Phoenix for all open-now decisions.
3. THE Meal_Angel_App SHALL run locally with Python 3, FastAPI, and uvicorn, and receive Twilio traffic through ngrok.
