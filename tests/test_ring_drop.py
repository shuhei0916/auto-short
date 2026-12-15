import numpy as np
import pytest

from autoshort.audio import SR
from autoshort.lab import find_lab_sim
from autoshort.lab.song import CHORUS_BEATS, choose_tempo, clarity, muffle, song_grid


@pytest.fixture(scope="module")
def sim():
    return find_lab_sim("ring_drop", 3)


def test_choose_tempo_makes_the_chorus_exactly_16_beats_near_124_bpm():
    j, bpm = choose_tempo(10.0, [10.5, 14.0, 17.74, 19.0])
    assert j == 2
    assert 60 * CHORUS_BEATS / bpm == pytest.approx(7.74)
    assert choose_tempo(10.0, [10.5, 11.0]) is None  # far too fast


def test_song_grid_puts_the_drop_on_a_bar_line_and_starts_at_or_before_zero():
    g = song_grid(15.3, 124.0)
    assert -g["bar"] < g["t0"] <= 0
    assert g["t0"] + g["verse_bars"] * g["bar"] == pytest.approx(15.3)


def test_clarity_muffled_when_stuck_open_on_breaks_and_after_the_drop():
    t = np.array([0.5, 2.0, 2.2, 3.5, 9.0, 12.0])
    c = clarity(t, [2.0, 9.0], t_drop=9.0, finish_t=15.0)
    assert c[0] == 0.0  # stuck: muffled
    assert c[1] == c[2] == 1.0  # just broke through
    assert c[3] < 0.05  # stuck again
    assert c[4] == c[5] == 1.0  # chorus stays open


def test_clarity_follows_the_latest_break_only():
    t = np.array([1.0, 1.2, 5.0])
    c = clarity(t, [1.1, 0.2, 1.0], t_drop=99.0, finish_t=99.0)  # unsorted input is fine
    assert list(c[:2]) == [1.0, 1.0] and c[2] < 1e-4


def test_muffle_removes_highs_and_keeps_lows():
    t = np.arange(SR) / SR
    lo, hi = np.sin(2 * np.pi * 80 * t), np.sin(2 * np.pi * 3000 * t)
    assert np.std(muffle(lo)) == pytest.approx(np.std(lo), rel=0.05)
    assert np.std(muffle(hi)) < 0.01 * np.std(hi)


def test_pure_physics_breaks_all_3000_rings_with_a_big_streak_after_a_build_up(sim):
    from autoshort.lab.ring_drop import streaks

    i = sim.info
    assert i["n"] == 3000
    rings = [e["ring"] for e in sim.events if e["kind"] == "tick"]
    assert rings == sorted(rings) and rings[-1] == 2999
    runs = streaks(i["breaks"])
    assert len(i["breaks"]) == 3000
    assert (i["t_drop"], i["big_streak"]) == max(runs, key=lambda r: (r[1], -r[0]))
    assert i["big_streak"] >= 500 and i["t_drop"] >= 6.0


def test_gap_layout_does_not_depend_on_the_ball():
    """Nothing is steered: the rings are laid out before the ball moves."""
    from autoshort.lab import ring_drop

    a = ring_drop._physics(3, 0)
    ring_drop.SPEED, keep = 900.0, ring_drop.SPEED
    try:
        b = ring_drop._physics(3, 0)
    finally:
        ring_drop.SPEED = keep
    if a and b:
        assert a[1] == b[1] and a[2] == b[2]


def test_the_song_chorus_lands_on_the_biggest_streak(sim):
    g = sim.info["grid"]
    assert g["t0"] + g["verse_bars"] * g["bar"] == pytest.approx(sim.info["t_drop"])
    ticks = [e["t"] for e in sim.events if e["kind"] == "tick"]
    assert ticks[-1] == pytest.approx(sim.finish_t)
