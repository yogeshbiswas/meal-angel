# food_search.py
# This module knows about free food places: how to load them from a JSON file,
# check that the file is correct, and list the areas we cover.
# It does not talk to the internet or to Claude.

import json
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# The most open places we ever return in one answer.
MAX_RESULTS = 3

# How many days ahead we look for the next opening.
NEXT_OPENING_DAYS = 7

# The time zone used for "now" when the caller does not give one.
LOCAL_TIMEZONE = "America/Phoenix"

# The kinds of food place we accept in the data file.
PLACE_TYPES = [
    "food pantry",
    "soup kitchen",
    "gurdwara",
    "temple",
    "church",
    "mosque",
]

# Fields every food place record must have.
REQUIRED_PLACE_FIELDS = ["name", "type", "address", "area", "schedule", "notes"]

# Fields every schedule entry must have.
REQUIRED_SCHEDULE_FIELDS = ["weekdays", "open", "close"]

# A time must look like HH:MM, for example 06:00 or 18:30.
TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


class FoodListError(Exception):
    """Raised when the food list file is missing, unreadable, or has a problem."""


@dataclass(frozen=True)
class ScheduleEntry:
    """One block of opening hours: which weekdays (0=Monday..6=Sunday) and when."""

    weekdays: tuple
    open_time: time
    close_time: time


@dataclass(frozen=True)
class FoodPlace:
    """One place that serves free food."""

    name: str
    place_type: str
    address: str
    area: str
    schedule: tuple
    notes: str
    sample_data: bool = False


@dataclass(frozen=True)
class NextOpening:
    """The next time a place opens, used when nothing is open right now."""

    place: FoodPlace
    opens_at: datetime


@dataclass(frozen=True)
class FoodSearchResult:
    """The answer to a search: places open now, and maybe the next opening."""

    open_places: tuple
    next_opening: "NextOpening | None"
    # Today's hours for each open place (same order as open_places): the
    # schedule entry that covers the search time.
    hours_today: tuple = ()


def _fail(path, problem):
    """Raise a FoodListError that names the file and the problem."""
    raise FoodListError(f"Problem in food list file '{path}': {problem}")


def _parse_time(value, path, where):
    """Turn a 'HH:MM' text into a time object, or raise FoodListError if bad."""
    if not isinstance(value, str) or not TIME_PATTERN.match(value):
        _fail(path, f"{where} must be a time like 'HH:MM', got {value!r}")
    hours = int(value[:2])
    minutes = int(value[3:])
    if hours > 23 or minutes > 59:
        _fail(path, f"{where} is not a real time: {value!r}")
    return time(hours, minutes)


def _parse_schedule_entry(raw, path, where):
    """Check one schedule entry from the file and build a ScheduleEntry."""
    if not isinstance(raw, dict):
        _fail(path, f"{where} must be an object with weekdays, open and close")
    for field in REQUIRED_SCHEDULE_FIELDS:
        if field not in raw:
            _fail(path, f"{where} is missing the field '{field}'")

    weekdays = raw["weekdays"]
    if not isinstance(weekdays, list) or len(weekdays) == 0:
        _fail(path, f"{where} 'weekdays' must be a non-empty list of numbers 0-6")
    for day in weekdays:
        # bool is a kind of int in Python, so reject it explicitly.
        if isinstance(day, bool) or not isinstance(day, int) or not 0 <= day <= 6:
            _fail(path, f"{where} has an invalid weekday {day!r} (use 0=Monday to 6=Sunday)")

    open_time = _parse_time(raw["open"], path, f"{where} 'open'")
    close_time = _parse_time(raw["close"], path, f"{where} 'close'")
    if close_time <= open_time:
        _fail(
            path,
            f"{where} is invalid: close must be later than open; for hours past "
            "midnight, split into two entries (for example 20:00-23:59 and "
            "00:00-02:00 on the next day)",
        )
    return ScheduleEntry(tuple(weekdays), open_time, close_time)


def _parse_place(raw, path, index):
    """Check one food place record from the file and build a FoodPlace."""
    where = f"place #{index + 1}"
    if not isinstance(raw, dict):
        _fail(path, f"{where} must be an object")
    for field in REQUIRED_PLACE_FIELDS:
        if field not in raw:
            _fail(path, f"{where} is missing the field '{field}'")

    for field in ["name", "type", "address", "area", "notes"]:
        if not isinstance(raw[field], str):
            _fail(path, f"{where} field '{field}' must be text")
    for field in ["name", "type", "address", "area"]:
        if raw[field].strip() == "":
            _fail(path, f"{where} field '{field}' must not be empty")

    where = f"place #{index + 1} ('{raw['name']}')"
    if raw["type"] not in PLACE_TYPES:
        _fail(path, f"{where} has an unknown type {raw['type']!r}; allowed: {', '.join(PLACE_TYPES)}")

    if not isinstance(raw["schedule"], list) or len(raw["schedule"]) == 0:
        _fail(path, f"{where} 'schedule' must be a non-empty list")
    schedule = tuple(
        _parse_schedule_entry(entry, path, f"{where} schedule entry #{i + 1}")
        for i, entry in enumerate(raw["schedule"])
    )

    sample_data = raw.get("sample_data", False)
    if not isinstance(sample_data, bool):
        _fail(path, f"{where} 'sample_data' must be true or false")

    return FoodPlace(
        name=raw["name"],
        place_type=raw["type"],
        address=raw["address"],
        area=raw["area"],
        schedule=schedule,
        notes=raw["notes"],
        sample_data=sample_data,
    )


def load_food_places(path="data/food_places.json"):
    """Read the JSON file, check every record, and return a list of FoodPlace.

    Raises FoodListError (naming the file and the problem) if anything is wrong.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as file:
            data = json.load(file)
    except FileNotFoundError:
        _fail(path, "the file was not found")
    except json.JSONDecodeError as error:
        _fail(path, f"the file is not valid JSON ({error})")
    except (OSError, UnicodeDecodeError) as error:
        _fail(path, f"the file could not be read ({error})")

    if not isinstance(data, list):
        _fail(path, "the file must contain a JSON list of food places")

    return [_parse_place(raw, path, index) for index, raw in enumerate(data)]


def known_areas(food_places):
    """Return the distinct area names, in the order they first appear."""
    areas = []
    for place in food_places:
        if place.area not in areas:
            areas.append(place.area)
    return areas


def _local_timezone():
    """Return the America/Phoenix time zone.

    If the system has no time zone database (common on Windows without the
    'tzdata' package), use a fixed UTC-7 offset, which is correct for Arizona
    because it does not use daylight saving time.
    """
    try:
        return ZoneInfo(LOCAL_TIMEZONE)
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=-7), LOCAL_TIMEZONE)


def _normalize_area(area):
    """Trim, collapse repeated spaces, and lowercase an area name."""
    return " ".join(str(area).split()).lower()


def _entry_covering(place, now):
    """Return the schedule entry that has the place open at 'now', or None."""
    current = now.time().replace(tzinfo=None)
    for entry in place.schedule:
        if now.weekday() in entry.weekdays and entry.open_time <= current < entry.close_time:
            return entry
    return None


def _earliest_opening_after(place, now):
    """Return the earliest datetime within 7 days, strictly after 'now', when the place opens."""
    limit = now + timedelta(days=NEXT_OPENING_DAYS)
    best = None
    for offset in range(NEXT_OPENING_DAYS + 1):
        day = now + timedelta(days=offset)
        for entry in place.schedule:
            if day.weekday() not in entry.weekdays:
                continue
            opens_at = datetime.combine(day.date(), entry.open_time, tzinfo=now.tzinfo)
            if now < opens_at <= limit and (best is None or opens_at < best):
                best = opens_at
    return best


def find_open_food(area, food_places, now=None):
    """Find up to 3 places in the area that are open now.

    If none are open, also report the earliest opening within the next 7 days.
    'now' defaults to the current time in Arizona (America/Phoenix).
    """
    if now is None:
        now = datetime.now(_local_timezone())

    wanted = _normalize_area(area)
    in_area = [p for p in food_places if _normalize_area(p.area) == wanted]

    open_places = []
    hours = []
    for place in in_area:
        entry = _entry_covering(place, now)
        if entry is not None:
            open_places.append(place)
            hours.append(entry)
            if len(open_places) == MAX_RESULTS:
                break

    if open_places:
        return FoodSearchResult(tuple(open_places), None, tuple(hours))

    next_opening = None
    for place in in_area:
        opens_at = _earliest_opening_after(place, now)
        if opens_at is not None and (next_opening is None or opens_at < next_opening.opens_at):
            next_opening = NextOpening(place, opens_at)
    return FoodSearchResult((), next_opening, ())
