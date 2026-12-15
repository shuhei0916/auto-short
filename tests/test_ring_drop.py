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


def test_drop_is_a_break_after_a_trapped_build_up_then_the_flow_takes_every_ring(sim):
    i = sim.info
    drop, breaks = i["t_drop"], i["breaks"]
    assert drop == breaks[-1]
    assert drop - breaks[-2] >= 1.9  # trapped (muffled) during the build-up
    assert i["n"] == 3000
    assert 40 <= i["k_drop"] <= 400  # the verse breaks some rings for real, the flow takes the rest
    rings = sorted({e["ring"] for e in sim.events if e["kind"] == "tick" and e["t"] > drop})
    assert rings[-1] == 2999
    streaks = [e["streak"] for e in sim.events if e["kind"] == "tick" and e["t"] > drop]
    assert streaks == sorted(streaks) and streaks[-1] == 3000 - i["k_drop"]


def test_flow_curve_starts_moving_and_ends_on_the_last_ring():
    from autoshort.lab.ring_drop import flow_curve

    assert flow_curve(0) == 0 and flow_curve(1) == pytest.approx(1)
    us = [k / 100 for k in range(101)]
    vals = [flow_curve(u) for u in us]
    assert vals == sorted(vals) and vals[1] > 0


def test_chorus_spans_exactly_four_bars_from_drop_to_last_ring(sim):
    g = sim.info["grid"]
    assert 110 <= g["bpm"] <= 135
    assert sim.finish_t - g["t_drop"] == pytest.approx(CHORUS_BEATS * 60 / g["bpm"], abs=1e-6)
    ticks = [e["t"] for e in sim.events if e["kind"] == "tick"]
    assert ticks[-1] == pytest.approx(sim.finish_t)
