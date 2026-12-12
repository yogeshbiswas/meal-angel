# test_ai_module.py
# Unit tests for ai_module. A fake Claude client is used, so no network, no
# API key and no real Claude call is ever needed.

import json
import logging
from datetime import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import ai_module
import food_search
from food_search import FoodPlace, ScheduleEntry

AREAS = ["Phoenix", "Scottsdale"]


def text_block(text):
    """Build a fake Claude text block."""
    return SimpleNamespace(type="text", text=text)


def tool_block(tool_id, name, tool_input):
    """Build a fake Claude tool_use block."""
    return SimpleNamespace(type="tool_use", id=tool_id, name=name, input=tool_input)


def response(*blocks):
    """Build a fake Claude response holding the given blocks."""
    return SimpleNamespace(content=list(blocks))


@pytest.fixture
def fake_client(monkeypatch):
    """Install a fake Claude client in ai_module and return it."""
    client = MagicMock()
    client.messages.create = AsyncMock()
    monkeypatch.setattr(ai_module, "_client", client)
    return client


@pytest.fixture
def always_open_places(monkeypatch):
    """Give ai_module one place that is open at every time of every day."""
    place = FoodPlace(
        name="Test Kitchen",
        place_type="soup kitchen",
        address="1 Test Street",
        area="Phoenix",
        schedule=(
            ScheduleEntry(
                weekdays=tuple(range(7)),
                open_time=time(0, 0),
                close_time=time(23, 59),
            ),
        ),
        notes="Invented place for tests.",
        sample_data=True,
    )
    monkeypatch.setattr(ai_module, "_food_places", [place])
    return [place]


async def test_plain_text_reply(fake_client):
    """A reply with only text is returned as it is."""
    fake_client.messages.create.return_value = response(text_block("Hello, friend."))

    reply = await ai_module.get_reply([], "hi", AREAS)

    assert reply == "Hello, friend."
    assert fake_client.messages.create.await_count == 1


async def test_find_open_food_tool_is_routed(fake_client, always_open_places, monkeypatch):
    """A find_open_food request runs the food search and feeds the result back."""
    spy = MagicMock(wraps=food_search.find_open_food)
    monkeypatch.setattr(food_search, "find_open_food", spy)
    fake_client.messages.create.side_effect = [
        response(tool_block("tool_abc", "find_open_food", {"area": "Phoenix"})),
        response(text_block("Test Kitchen is open.")),
    ]

    reply = await ai_module.get_reply([], "food in Phoenix", AREAS)

    assert reply == "Test Kitchen is open."
    spy.assert_called_once()
    assert spy.call_args.args[0] == "Phoenix"

    second_call = fake_client.messages.create.await_args_list[1]
    last_message = second_call.kwargs["messages"][-1]
    assert last_message["role"] == "user"
    result = last_message["content"][0]
    assert result["type"] == "tool_result"
    assert result["tool_use_id"] == "tool_abc"
    assert not result.get("is_error")
    assert "Test Kitchen" in json.loads(result["content"])["open_places"][0]["name"]


async def test_unknown_tool_returns_error_and_logs(fake_client, caplog):
    """An unknown tool gets an is_error tool_result and a log line."""
    fake_client.messages.create.side_effect = [
        response(tool_block("tool_xyz", "launch_rocket", {})),
        response(text_block("Sorry, I can only look up food.")),
    ]

    with caplog.at_level(logging.WARNING, logger="ai_module"):
        reply = await ai_module.get_reply([], "hi", AREAS)

    assert reply == "Sorry, I can only look up food."
    second_call = fake_client.messages.create.await_args_list[1]
    result = second_call.kwargs["messages"][-1]["content"][0]
    assert result["tool_use_id"] == "tool_xyz"
    assert result["is_error"] is True
    assert "launch_rocket" in caplog.text


async def test_client_exception_returns_fallback(fake_client):
    """If Claude fails, the caller hears the fallback sentence and nothing is raised."""
    fake_client.messages.create.side_effect = RuntimeError("boom")

    reply = await ai_module.get_reply([], "hi", AREAS)

    assert reply == ai_module.FALLBACK_REPLY


def test_system_prompt_has_areas_and_crisis_numbers():
    """The system prompt lists the known areas and mentions 988 and 911."""
    prompt = ai_module.build_system_prompt(AREAS)

    for area in AREAS:
        assert area in prompt
    assert "988" in prompt
    assert "911" in prompt


async def test_system_prompt_is_sent_to_claude(fake_client):
    """get_reply passes the system prompt, with areas, in the system parameter."""
    fake_client.messages.create.return_value = response(text_block("Hi."))

    await ai_module.get_reply([], "hi", AREAS)

    system = fake_client.messages.create.await_args.kwargs["system"]
    assert "Phoenix" in system and "Scottsdale" in system
    assert "988" in system and "911" in system
