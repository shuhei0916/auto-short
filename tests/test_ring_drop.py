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


def test_muffle_removes_highs_and_keeps_lows():
    t = np.arange(SR) / SR
    lo, hi = np.sin(2 * np.pi * 110 * t), np.sin(2 * np.pi * 3000 * t)
    assert np.std(muffle(lo)) == pytest.approx(np.std(lo), rel=0.05)
    assert np.std(muffle(hi)) < 0.01 * np.std(hi)


def test_drop_is_a_break_and_the_chorus_is_a_long_run_to_the_last_ring(sim):
    i = sim.info
    drop, breaks = i["t_drop"], i["breaks"]
    assert drop in breaks
    before = [b for b in breaks if b < drop]
    assert drop - before[-1] >= 1.9  # trapped (muffled) during the build-up
    run = [b for b in breaks if b >= drop]
    assert len(run) >= 6 and max(b - a for a, b in zip(run, run[1:])) < 2.5  # bands of 60-150 rings
    assert i["n"] >= 300  # far more rings than many_rings


def test_chorus_spans_exactly_four_bars_from_drop_to_last_ring(sim):
    g = sim.info["grid"]
    assert 110 <= g["bpm"] <= 135
    assert sim.finish_t - g["t_drop"] == pytest.approx(CHORUS_BEATS * 60 / g["bpm"], abs=1e-6)
    ticks = [e["t"] for e in sim.events if e["kind"] == "tick"]
    assert ticks[-1] == pytest.approx(sim.finish_t)
