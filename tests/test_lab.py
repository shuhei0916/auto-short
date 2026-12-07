import math
import wave
from collections import Counter

import pytest

from autoshort.audio import SR
from autoshort.lab import LAB_FORMATS, WINNER_FORMATS, find_lab_sim, module
from autoshort.lab.base import FPS, TEAMS, render_lab
from autoshort.sim import FORMATS

SEED = 3
_cache = {}


def sim_for(fmt):
    if fmt not in _cache:
        _cache[fmt] = find_lab_sim(fmt, SEED)
    return _cache[fmt]


def test_sixteen_lab_formats_and_only_the_adopted_ones_in_the_daily_rotation():
    assert len(LAB_FORMATS) == len(set(LAB_FORMATS)) == 16
    assert set(LAB_FORMATS) & set(FORMATS) == {"many_rings", "shrinking_circle", "sword", "elimination"}
    assert set(WINNER_FORMATS) <= set(LAB_FORMATS)


@pytest.mark.parametrize("fmt", LAB_FORMATS)
def test_deterministic_per_seed(fmt):
    a = sim_for(fmt)
    b = find_lab_sim(fmt, SEED)
    assert (a.attempt, a.n_frames, a.finish_t, a.events) == (b.attempt, b.n_frames, b.finish_t, b.events)
    assert a.hook == b.hook and a.title == b.title


@pytest.mark.parametrize("fmt", LAB_FORMATS)
def test_length_and_clear_ending(fmt):
    s = sim_for(fmt)
    assert module(fmt).quality_ok(s) == (True, "ok")
    assert 15.0 <= s.duration <= 40.0
    assert s.duration - s.finish_t >= 1.5  # time to show the result
    assert any(e["kind"] == "boom" and abs(e["t"] - s.finish_t) < 2 / FPS for e in s.events)


@pytest.mark.parametrize("fmt", LAB_FORMATS)
def test_events_are_sorted_and_inside_the_video(fmt):
    s = sim_for(fmt)
    ts = [e["t"] for e in s.events]
    assert ts == sorted(ts)
    assert 0 <= ts[0] and ts[-1] <= s.duration
    assert sum(e["kind"] != "boom" for e in s.events) >= 10  # plenty of sound


@pytest.mark.parametrize("fmt", LAB_FORMATS)
def test_winner_only_for_bait_formats(fmt):
    s = sim_for(fmt)
    if fmt in WINNER_FORMATS:
        assert s.winner in {name for name, _ in TEAMS}
    else:
        assert s.winner is None


@pytest.mark.parametrize("fmt", LAB_FORMATS)
def test_first_and_last_frames_render(fmt):
    s = sim_for(fmt)
    shots = render_lab(s, None, None, only_frames=[0, int(s.finish_t * FPS), s.n_frames - 1])
    assert [im.size for im in shots] == [(1080, 1920)] * 3


@pytest.mark.parametrize("fmt", ["sword", "elimination", "merge_drop"])
def test_lab_audio_matches_video_length(fmt, tmp_path):
    from autoshort.lab.audio import build_lab_audio

    s = sim_for(fmt)
    path = tmp_path / "a.wav"
    build_lab_audio(s, path)
    with wave.open(str(path)) as f:
        assert f.getnframes() / SR == pytest.approx(s.duration, abs=0.01)


def test_color_sort_moves_are_legal_and_sort_everything():
    from autoshort.lab.color_sort import CAP, apply, solve

    tubes = [[0, 1, 2, 0], [1, 2, 0, 1], [2, 0, 1, 2], [], []]
    moves = solve(tubes)
    final = apply(tubes, moves)  # apply() asserts every move is legal
    assert all(not t or (len(t) == CAP and len(set(t)) == 1) for t in final)
    s = sim_for("color_sort")
    assert apply(s.info["tubes"], s.info["moves"])


def test_race_winner_is_the_only_ball_at_100():
    s = sim_for("race_to_100")
    final = s.info["final"]
    assert final[s.winner] == 100
    assert all(v < 100 for k, v in final.items() if k != s.winner)


def test_elimination_and_battle_royale_leave_exactly_one():
    e = sim_for("elimination")
    assert len(e.info["out_order"]) == 7
    assert e.winner not in {TEAMS[k][0] for k in e.info["out_order"]}
    b = sim_for("battle_royale")
    assert len(b.info["ko_order"]) == 5
    assert b.winner not in {TEAMS[k][0] for k in b.info["ko_order"]}


def test_color_war_winner_has_the_most_cells():
    s = sim_for("color_war")
    final = s.info["final"]
    assert sum(final) == 26 * 26
    assert s.info["teams"][final.index(max(final))] == s.winner


def test_plinko_score_total_is_the_sum_of_the_slots():
    from autoshort.lab.plinko_score import DROPS, VALUES

    s = sim_for("plinko_score")
    assert len(s.info["landed"]) == DROPS
    assert s.info["total"] == sum(VALUES[10][k] for k in s.info["landed"])


def test_sword_cuts_every_band_in_order_and_bounces_on_the_way():
    s = sim_for("sword")
    n = s.info["n"]
    assert [k for _, k, _ in s.info["cuts"]] == list(range(n))
    assert len(s.info["bounces"]) >= 6
    assert Counter(kind for *_, kind in s.info["bounces"])["hilt"] >= 1


def test_sword_tip_first_cuts_and_hilt_first_bounces():
    from autoshort.lab import sword

    def first_contact(theta, vy=1200.0):
        # Drop straight onto the first band from just above it and see what happens.
        return sword.first_contact_outcome(theta, vy)

    import math
    assert first_contact(math.pi / 2) == "cut"  # tip pointing straight down
    assert first_contact(-math.pi / 2) == "bounce"  # hilt down
    assert first_contact(0.0) == "bounce"  # flat


def test_merge_drop_only_merges_equal_pieces_and_conserves_value():
    s = sim_for("merge_drop")
    info = s.info
    # every merge takes two pieces of one tier and makes one of the next tier
    dropped = sum(2 ** (k + 1) for k in info["drops"])
    for m in info["merges"]:
        assert m["into"] == m["tier"] + 1
    # value on the board = value dropped (merging 2+2 -> 4 keeps the sum)
    final = info["final_pieces"]
    assert sum(2 ** (p["tier"] + 1) for p in final) == dropped


def test_merge_drop_ends_when_the_giant_orb_forms():
    s = sim_for("merge_drop")
    info = s.info
    top = info["top_tier"]
    assert max(m["into"] for m in info["merges"]) == top
    first_top = min(m["t"] for m in info["merges"] if m["into"] == top)
    assert first_top == pytest.approx(s.finish_t)
    assert all(m["into"] < top for m in info["merges"] if m["t"] < s.finish_t)


def test_merge_drop_pieces_stay_inside_the_round_flask():
    s = sim_for("merge_drop")
    cx, cy, R, neck = s.info["flask"]
    for frame in s.info["frames"][:: FPS // 4]:
        for x, y, r, tier in frame:
            in_body = math.hypot(x - cx, y - cy) + r <= R + 2
            in_neck = abs(x - cx) + r <= neck + 2 and y < cy
            assert in_body or in_neck


def test_merge_drop_drops_random_small_balls_through_the_neck():
    s = sim_for("merge_drop")
    drops = s.info["drops"]
    assert set(drops) <= {1, 2, 3}  # 4, 8 and 16
    assert len(set(drops)) == 3
