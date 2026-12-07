from datetime import datetime, timezone

from autoshort.__main__ import due_slots


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def test_first_run_takes_the_next_two_free_slots():
    assert due_slots(at(3, 12), 2) == [at(3, 15), at(3, 23)]


def test_backup_runs_add_nothing_when_the_queue_is_full():
    taken = {at(3, 15), at(3, 23), at(4, 15), at(4, 23)}
    assert due_slots(at(3, 20), 2, taken=taken) == []


def test_a_late_run_fills_ahead_instead_of_losing_a_slot():
    # 12/3: the run landed at 14:19 UTC, too close to 15:00, and the slot was lost.
    # With the queue kept ~40 h ahead, the previous day's run already filled it.
    taken = set()
    for now in (at(2, 9, 57), at(2, 20), at(3, 14, 19), at(3, 20), at(4, 20, 11)):
        new = due_slots(now, 2, taken=taken)
        taken |= set(new)
    expected = {at(d, h) for d in (2, 3, 4, 5) for h in (15, 23)}
    assert expected <= taken


def test_never_more_than_two_posts_a_day_even_with_many_runs():
    taken = set()
    for day in range(1, 8):
        for hour in (2, 12, 19):
            taken |= set(due_slots(at(day, hour), 2, taken=taken))
    for day in range(1, 8):
        assert len([s for s in taken if s.day == day]) <= 2
