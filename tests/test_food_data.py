# test_food_data.py
# Tests for the real data file data/food_places.json: it must load, hold exactly
# 5 invented places, cover the week well, and include the daily gurdwara.
# Also checks that a bad record gives a clear FoodListError.

import json
from pathlib import Path

import pytest

from food_search import FoodListError, known_areas, load_food_places

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "food_places.json"

# Most minutes in one day that may have no place open (2 hours).
MAX_UNCOVERED_MINUTES = 120


@pytest.fixture(scope="module")
def places():
    """Load the real food list once and share it with the tests."""
    return load_food_places(str(DATA_FILE))


def uncovered_minutes(places, weekday):
    """Count the minutes of one weekday when no place at all is open."""
    covered = [False] * 1440
    for place in places:
        for entry in place.schedule:
            if weekday in entry.weekdays:
                start = entry.open_time.hour * 60 + entry.open_time.minute
                end = entry.close_time.hour * 60 + entry.close_time.minute
                for minute in range(start, end):
                    covered[minute] = True
    return covered.count(False)


def test_file_loads_and_is_valid(places):
    """The real file loads without error and gives a list of places."""
    assert isinstance(places, list)
    assert len(places) > 0


def test_file_has_no_byte_order_mark():
    """The file is saved as plain UTF-8 without a BOM."""
    assert not DATA_FILE.read_bytes().startswith(b"\xef\xbb\xbf")


def test_exactly_five_places(places):
    """The file holds exactly 5 places."""
    assert len(places) == 5


def test_all_marked_sample_data(places):
    """Every place is marked as sample data and the notes say it is invented."""
    for place in places:
        assert place.sample_data is True
        assert "invented" in place.notes.lower()


def test_known_areas_are_correct(places):
    """known_areas gives exactly Phoenix and Scottsdale, each once."""
    assert known_areas(places) == ["Phoenix", "Scottsdale"]


@pytest.mark.parametrize("weekday", range(7))
def test_weekday_coverage(places, weekday):
    """Each weekday has at most 2 hours with no place open."""
    assert uncovered_minutes(places, weekday) <= MAX_UNCOVERED_MINUTES


def test_daily_gurdwara_with_langar(places):
    """A gurdwara is open all 7 days, 10+ hours a day, and notes mention langar."""
    gurdwaras = [p for p in places if p.place_type == "gurdwara"]
    assert gurdwaras
    found = False
    for place in gurdwaras:
        for day in range(7):
            minutes = 0
            for entry in place.schedule:
                if day in entry.weekdays:
                    start = entry.open_time.hour * 60 + entry.open_time.minute
                    end = entry.close_time.hour * 60 + entry.close_time.minute
                    minutes += end - start
            if minutes < 600:
                break
        else:
            if "langar" in place.notes.lower():
                found = True
    assert found


def test_has_worship_place_with_etiquette_and_a_pantry_or_kitchen(places):
    """There is a place of worship with etiquette tips and a pantry or soup kitchen."""
    worship = {"gurdwara", "temple", "church", "mosque"}
    assert any(p.place_type in worship and "etiquette" in p.notes.lower() for p in places)
    assert any(p.place_type in {"food pantry", "soup kitchen"} for p in places)


def test_bad_record_raises_error_naming_problem(tmp_path):
    """A record with an unknown type raises FoodListError naming the file and problem."""
    bad = [
        {
            "name": "Bad Place",
            "type": "restaurant",
            "address": "1 Nowhere St",
            "area": "Phoenix",
            "schedule": [{"weekdays": [0], "open": "08:00", "close": "09:00"}],
            "notes": "x",
        }
    ]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(FoodListError) as error:
        load_food_places(str(path))
    message = str(error.value)
    assert "bad.json" in message
    assert "unknown type" in message
    assert "Bad Place" in message
