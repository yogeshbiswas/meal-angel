# tests/test_food_search.py
# Unit tests for find_open_food in food_search.py.
# Every test passes a fixed "now" (America/Phoenix) so no test depends on the
# real clock. 2025-01-06 is a Monday (weekday 0).

from datetime import datetime, time

from food_search import FoodPlace, ScheduleEntry, _local_timezone, find_open_food

MONDAY = 0
TUESDAY = 1
WEDNESDAY = 2


def make_now(day, hour, minute=0):
    """Build a fixed Phoenix time on Monday 2025-01-06 plus (day - 1) days."""
    return datetime(2025, 1, 5 + day, hour, minute, tzinfo=_local_timezone())


def make_place(name="Test Pantry", area="Phoenix", schedule=None):
    """Build a simple food place; default hours are Monday 09:00-12:00."""
    if schedule is None:
        schedule = (ScheduleEntry((MONDAY,), time(9, 0), time(12, 0)),)
    return FoodPlace(
        name=name,
        place_type="food pantry",
        address="1 Main St",
        area=area,
        schedule=tuple(schedule),
        notes="Bring ID",
    )


def test_open_place_is_returned():
    """A place whose hours cover the time is returned as open, with its hours."""
    place = make_place()
    result = find_open_food("Phoenix", [place], make_now(1, 10, 30))
    assert result.open_places == (place,)
    assert result.next_opening is None
    assert result.hours_today[0].open_time == time(9, 0)
    assert result.hours_today[0].close_time == time(12, 0)


def test_closed_place_is_not_returned():
    """A place outside its hours is not returned as open."""
    result = find_open_food("Phoenix", [make_place()], make_now(1, 13, 0))
    assert result.open_places == ()


def test_exact_open_time_is_open():
    """At exactly the opening time the place counts as open."""
    place = make_place()
    result = find_open_food("Phoenix", [place], make_now(1, 9, 0))
    assert result.open_places == (place,)


def test_exact_close_time_is_closed():
    """At exactly the closing time the place counts as closed."""
    result = find_open_food("Phoenix", [make_place()], make_now(1, 12, 0))
    assert result.open_places == ()


def test_several_schedule_entries():
    """A place with two blocks is open in each block and closed between them."""
    place = make_place(
        schedule=(
            ScheduleEntry((MONDAY,), time(8, 0), time(10, 0)),
            ScheduleEntry((MONDAY,), time(17, 0), time(19, 0)),
        )
    )
    assert find_open_food("Phoenix", [place], make_now(1, 9, 0)).open_places == (place,)
    assert find_open_food("Phoenix", [place], make_now(1, 12, 0)).open_places == ()
    result = find_open_food("Phoenix", [place], make_now(1, 18, 0))
    assert result.open_places == (place,)
    assert result.hours_today[0].open_time == time(17, 0)


def test_area_matching_ignores_case_and_extra_spaces():
    """Area matching ignores capital letters and extra spaces."""
    place = make_place(area="Santa Fe")
    now = make_now(1, 10, 0)
    for text in ["santa fe", "SANTA FE", "  Santa   Fe  "]:
        assert find_open_food(text, [place], now).open_places == (place,)


def test_other_area_is_not_matched():
    """A place in a different area is never returned."""
    place = make_place(area="Tempe")
    result = find_open_food("Phoenix", [place], make_now(1, 10, 0))
    assert result.open_places == ()
    assert result.next_opening is None


def test_at_most_three_places_returned():
    """Only the first 3 open places are returned when more are open."""
    places = [make_place(name=f"Place {i}") for i in range(5)]
    result = find_open_food("Phoenix", places, make_now(1, 10, 0))
    assert len(result.open_places) == 3
    assert result.open_places == tuple(places[:3])


def test_next_opening_later_today():
    """When nothing is open, the next opening can be later the same day."""
    place = make_place()
    result = find_open_food("Phoenix", [place], make_now(1, 7, 0))
    assert result.open_places == ()
    assert result.next_opening.place == place
    assert result.next_opening.opens_at == make_now(1, 9, 0)


def test_next_opening_on_a_later_day():
    """When today is over, the next opening is found on a later day."""
    place = make_place(
        schedule=(ScheduleEntry((WEDNESDAY,), time(14, 0), time(16, 0)),)
    )
    result = find_open_food("Phoenix", [place], make_now(1, 10, 0))
    assert result.open_places == ()
    assert result.next_opening.place == place
    assert result.next_opening.opens_at == make_now(3, 14, 0)


def test_earliest_next_opening_wins_across_places():
    """With several closed places, the one opening soonest is reported."""
    late = make_place(name="Late", schedule=(ScheduleEntry((TUESDAY,), time(9, 0), time(10, 0)),))
    soon = make_place(name="Soon", schedule=(ScheduleEntry((MONDAY,), time(15, 0), time(16, 0)),))
    result = find_open_food("Phoenix", [late, soon], make_now(1, 13, 0))
    assert result.next_opening.place == soon


def test_nothing_at_all():
    """With no places in the area, nothing is open and there is no next opening."""
    result = find_open_food("Nowhere", [make_place()], make_now(1, 10, 0))
    assert result.open_places == ()
    assert result.next_opening is None
    assert result.hours_today == ()
