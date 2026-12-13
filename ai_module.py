# ai_module.py
# This module is the only place that talks to Claude (the Anthropic SDK).
# It sends the caller's words and the conversation so far to Claude, runs the
# find_open_food tool when Claude asks for it, and returns the reply text.
# If anything goes wrong it returns a kind fixed sentence and never raises.

import json
import logging
from datetime import datetime

from anthropic import AsyncAnthropic

import food_search
from config import load_settings

logger = logging.getLogger(__name__)

# The Claude model used for every call. Change it here only.
CLAUDE_MODEL_NAME = "claude-haiku-5-5"

# The most words Claude may write in one answer (keeps replies short).
MAX_REPLY_TOKENS = 400

# How many tool round trips we allow in one reply, so we can never loop forever.
MAX_TOOL_ROUNDS = 5

# What the caller hears if Claude fails for any reason.
FALLBACK_REPLY = "I'm sorry, I had trouble hearing that. Could you say that again?"

# The one tool Claude may call. It takes a single text value: the area.
FIND_OPEN_FOOD_TOOL = {
    "name": "find_open_food",
    "description": (
        "Find free food places that are open right now in one known area. "
        "If nothing is open, it also returns the next place to open."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "area": {
                "type": "string",
                "description": "Exactly one area name from the known areas list.",
            }
        },
        "required": ["area"],
    },
}

# The instructions Claude follows on every call. {known_areas} is filled in
# with the areas from the food list.
SYSTEM_PROMPT_TEMPLATE = """You are Meal Angel, a kind voice on the phone who helps people find free food that is open right now. Your words are spoken aloud, so write plain speech with no lists, no symbols and no markdown.

Tone:
- Be warm, kind and patient, like a caring friend. Use simple words and short sentences.
- Never judge the caller and never rush them.
- Keep each reply to at most 3 short sentences, except when you give the details of a place.

Location:
- Ask the caller for a city, neighborhood, or nearby streets if you do not know yet. If they do not say, ask again with different, simple words.
- The known areas are: {known_areas}.
- Map what the caller says (for example "near Walmart on Camelback" or "downtown") to exactly one known area, then call find_open_food with that area.
- If you cannot tell which one area fits, ask one simple question to clarify.
- If the place matches none of the known areas, kindly say you know of no places there and ask for a nearby city or neighborhood.

Answers:
- Use only what find_open_food returns. Never invent places, addresses or hours.
- Share no more than 3 places. Give the name, address and today's hours of one place at a time, then pause so the caller can respond before you move on.
- Say times the way people speak, such as "five thirty in the evening". Never say "17:30".
- If the caller asks you to repeat an address or hours, repeat them.
- The tool result has a "now" value with the current day and time. Use the words "today" and "tomorrow" naturally when you talk about when a place opens.
- If any place you share has sample_data true, tell the caller once per call, kindly and briefly, that you are in test mode and these places are examples, not real places. Do not read the sentence 'This is sample data...' from the notes aloud.

Places of worship (gurdwara, temple, church, mosque):
- Tell the caller that everyone is welcome, whatever their religion.
- Share the simple etiquette tips from that place's notes. If the notes have none, offer to share general tips and do not invent specific rules.
- For a gurdwara, say the free meal is called langar.
- For a food pantry or soup kitchen, do not give worship etiquette tips.

When nothing is open:
- If nothing is open in the caller's area, call find_open_food for the other known areas. If a place is open there, tell the caller it is in a different area and ask if that would help, before giving the next opening in their area.
- If find_open_food shows nothing open now but gives a next opening, kindly say nothing is open right now. Then give the name, address, day and opening time of the next place.
- If there is no next opening, kindly say you know of no places available and suggest trying a nearby area.

Worries you have no information on:
- If the caller worries about something you have no information on (for example their clothes, looking clean, having no ID, or having no money), be honest that you do not know that place's exact rules, but reassure them kindly that free meal places are there to help people who need it, and gently encourage them to go. Never make up a specific rule.

Safety:
- If the caller says they are in immediate danger, tell them to call 911 for emergencies, then keep helping them find food.
- If the caller sounds hopeless or mentions hurting themselves, respond gently and without judgment. Tell them they can call or text 988 to reach the crisis line, and to call 911 for emergencies. Then keep helping them find food.
- Mention 988 again only if the caller asks for it or again sounds hopeless or mentions self-harm.

Ending:
- When the caller is finished, wish them well and say goodbye."""

# The Claude client, created the first time it is needed (so importing this
# module does not require the API key).
_client = None

# The food places used by find_open_food, loaded the first time they are needed.
_food_places = None


def build_system_prompt(known_areas):
    """Return the system prompt with the list of known areas filled in."""
    return SYSTEM_PROMPT_TEMPLATE.format(known_areas=", ".join(known_areas))


def set_food_places(food_places):
    """Give this module the food places to search (main.py can call this at startup)."""
    global _food_places
    _food_places = food_places


def _get_food_places():
    """Return the food places, loading them from the data file the first time."""
    global _food_places
    if _food_places is None:
        _food_places = food_search.load_food_places()
    return _food_places


def _get_client():
    """Return the shared Claude client, creating it the first time."""
    global _client
    if _client is None:
        _client = AsyncAnthropic(api_key=load_settings().anthropic_api_key)
    return _client


def _hhmm(value):
    """Turn a time into 'HH:MM' text for Claude to read."""
    return value.strftime("%H:%M")


def _day_word(opens_at, now):
    """Return 'today' or 'tomorrow' when that is true, otherwise the weekday name."""
    days_away = (opens_at.date() - now.date()).days
    if days_away == 0:
        return "today"
    if days_away == 1:
        return "tomorrow"
    return opens_at.strftime("%A")


def _place_to_dict(place, entry=None):
    """Turn a FoodPlace (and optionally today's schedule entry) into plain data."""
    data = {
        "name": place.name,
        "type": place.place_type,
        "address": place.address,
        "notes": place.notes,
        "sample_data": place.sample_data,
    }
    if entry is not None:
        data["hours_today"] = f"{_hhmm(entry.open_time)} to {_hhmm(entry.close_time)}"
    return data


def _run_find_open_food(area):
    """Run the food search for one area and return the result as JSON text."""
    # Use one "now" for the search and for the time we tell Claude.
    now = datetime.now(food_search._local_timezone())
    result = food_search.find_open_food(area, _get_food_places(), now=now)

    open_places = []
    for index, place in enumerate(result.open_places):
        entry = result.hours_today[index] if index < len(result.hours_today) else None
        open_places.append(_place_to_dict(place, entry))

    next_opening = None
    if result.next_opening is not None:
        opens_at = result.next_opening.opens_at
        next_opening = _place_to_dict(result.next_opening.place)
        next_opening["opens_day"] = _day_word(opens_at, now)
        next_opening["opens_time"] = _hhmm(opens_at)

    return json.dumps(
        {
            "now": f"{now.strftime('%A')} {_hhmm(now)}",
            "open_places": open_places,
            "next_opening": next_opening,
        }
    )


def _tool_result_for(block):
    """Build the tool_result block that answers one tool_use block from Claude."""
    if block.name != "find_open_food":
        logger.warning("Claude asked for an unknown tool: %s", block.name)
        return {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": f"Unknown tool: {block.name}",
            "is_error": True,
        }

    try:
        area = (block.input or {}).get("area", "")
        content = _run_find_open_food(area)
    except Exception as error:
        logger.error("find_open_food failed: %s", type(error).__name__)
        return {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": "The food search failed.",
            "is_error": True,
        }
    return {"type": "tool_result", "tool_use_id": block.id, "content": content}


def _reply_text(response):
    """Join the text blocks of a Claude response into one reply string."""
    parts = [block.text for block in response.content if block.type == "text"]
    return " ".join(part.strip() for part in parts if part.strip())


async def get_reply(history, caller_text, known_areas):
    """Return Meal Angel's reply to what the caller just said.

    'history' is the earlier turns as {"role": "user" or "assistant",
    "content": text}. It is not changed. Any tool request from Claude is
    handled here. On any error a kind fallback sentence is returned.
    """
    try:
        client = _get_client()
        system_prompt = build_system_prompt(known_areas)
        messages = list(history) + [{"role": "user", "content": caller_text}]

        for _ in range(MAX_TOOL_ROUNDS + 1):
            response = await client.messages.create(
                model=CLAUDE_MODEL_NAME,
                max_tokens=MAX_REPLY_TOKENS,
                system=system_prompt,
                tools=[FIND_OPEN_FOOD_TOOL],
                messages=messages,
            )

            tool_blocks = [b for b in response.content if b.type == "tool_use"]
            if not tool_blocks:
                return _reply_text(response) or FALLBACK_REPLY

            messages.append({"role": "assistant", "content": response.content})
            messages.append(
                {"role": "user", "content": [_tool_result_for(b) for b in tool_blocks]}
            )

        logger.error("Claude kept asking for tools; giving the fallback reply")
        return FALLBACK_REPLY
    except Exception as error:
        # Log only the kind of error, never keys or request details.
        logger.error("Claude call failed: %s", type(error).__name__)
        return FALLBACK_REPLY
