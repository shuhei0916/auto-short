import math
import wave
from collections import Counter

import numpy as np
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


def test_nineteen_lab_formats_and_only_the_adopted_ones_in_the_daily_rotation():
    assert len(LAB_FORMATS) == len(set(LAB_FORMATS)) == 19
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


@pytest.mark.parametrize("fmt", ["sword", "elimination", "merge_drop", "ring_drop"])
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


def test_jelly_blocks_pieces_are_free_soft_bodies_not_grid_slots():
    from autoshort.lab import jelly_blocks as jb

    s = sim_for("jelly_blocks")
    # off the grid: settled pieces end up tilted and bent, not on exact cell positions
    bodies, X = s.info["frames"][-1]
    cen = np.concatenate([X[b.cell_idx + off].mean(1) for b, off in bodies])
    off_grid = np.abs(((cen[:, 0] - jb.LEFT) / jb.CELL - 0.5) % 1 - 0.5)
    assert off_grid.max() > 0.15
    assert s.info["max_squash"] > 0.15  # cells visibly squash under landings and weight


def test_jelly_blocks_bodies_do_not_sink_into_each_other():
    def deep_inside(p, poly, margin=20.0):
        x, y = p
        inside = False
        for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, 0)):
            if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
                inside = not inside
            d, e = np.array([x1 - x0, y1 - y0]), np.array([x - x0, y - y0])
            t = np.clip(d @ e / max(d @ d, 1e-9), 0, 1)
            if np.hypot(*(e - t * d)) < margin:
                return False
        return inside

    s = sim_for("jelly_blocks")
    for bodies, X in s.info["frames"][4::8]:
        for b, off in bodies:
            poly = X[b.loop + off]
            for c, oo in bodies:
                if c is not b:  # a cell centre deep inside another piece = overlap
                    assert not any(deep_inside(p, poly) for p in X[c.cell_idx + oo].mean(1))


def test_jelly_blocks_stay_in_the_box_and_end_with_the_board_filled():
    from autoshort.lab import jelly_blocks as jb

    s = sim_for("jelly_blocks")
    for bodies, X in s.info["frames"]:
        if len(X):
            assert X[:, 0].min() >= jb.LEFT - 1 and X[:, 0].max() <= jb.RIGHT + 1 and X[:, 1].max() <= jb.FLOOR + 1
    fill = s.info["fill"]
    assert min(fill) >= jb.ROW_FULL and sum(fill) / jb.ROWS >= jb.MEAN_FULL
    assert len(s.info["landings"]) >= 8
    assert s.info["landings"][-1] < s.finish_t  # every piece is down before PERFECT FIT
    # nothing sticks out far above the fill line at the end
    bodies, X = s.info["frames"][-1]
    top = min(float(X[b.cell_idx + off].mean(1)[:, 1].min()) for b, off in bodies)
    assert top >= jb.FILL_LINE - 0.9 * jb.CELL


def test_jelly_blocks_gap_measure_sees_holes_under_the_surface():
    from autoshort.lab import jelly_blocks as jb

    flat = jb.World()
    b, X, V = jb.make_piece(jb.orientations("I")[0], 0, 0, 0.0, 0.0)  # flat I on the floor
    flat.add(b, X + (0, jb.FLOOR - X[:, 1].max()), V * 0)
    bridge = jb.World()
    b, X, V = jb.make_piece(jb.orientations("I")[0], 0, 0, 0.0, 0.0)  # the same I, one cell up: a hole under it
    bridge.add(b, X + (0, jb.FLOOR - jb.CELL - X[:, 1].max()), V * 0)
    assert jb.gaps(flat) < 0.3
    assert jb.gaps(bridge) > 3.5


def test_jelly_blocks_pieces_fall_freely():
    from autoshort.lab import jelly_blocks as jb

    s = sim_for("jelly_blocks")
    # the first piece drops onto the empty floor under plain gravity
    fall = s.info["landings"][0] - 0.3
    lo = (-jb.SPAWN_V + (jb.SPAWN_V ** 2 + 2 * jb.GRAVITY * (jb.FLOOR - jb.SPAWN_Y - 2 * jb.CELL)) ** 0.5) / jb.GRAVITY
    hi = (-jb.SPAWN_V + (jb.SPAWN_V ** 2 + 2 * jb.GRAVITY * (jb.FLOOR - jb.SPAWN_Y)) ** 0.5) / jb.GRAVITY
    assert lo - 0.05 <= fall <= hi + 0.05


def test_tank_battle_leaves_exactly_one_tank():
    s = sim_for("tank_battle")
    ko = s.info["ko_order"]
    assert len(ko) == s.info["n_tanks"] - 1
    assert s.winner not in {TEAMS[k][0] for k in ko}


def test_tank_battle_every_knockout_is_a_shell_hit_and_tanks_take_several_hits():
    s = sim_for("tank_battle")
    hits = s.info["hits"]  # (t, victim, shooter)
    for k in s.info["ko_order"]:
        assert sum(v == k for _, v, _ in hits) == s.info["hp"]
    assert len(hits) >= s.info["hp"] * (s.info["n_tanks"] - 1)


def test_tank_battle_shells_ricochet_but_only_a_few_times():
    from autoshort.lab import tank_battle as tb

    s = sim_for("tank_battle")
    assert max(s.info["bounces_per_shell"]) <= tb.MAX_BOUNCES
    assert sum(s.info["bounces_per_shell"]) >= 5  # ricochets are part of the show


def test_tank_battle_shell_reflects_off_a_wall():
    from autoshort.lab import tank_battle as tb

    walls = tb.empty_grid()
    walls[5][6] = True  # a block to the right of cell (5, 5)
    x, y = tb.cell_center(5, 5)
    pts, bounces = tb.trace(walls, x, y, 0.0, max_bounces=1, length=300)
    assert bounces == 1
    assert pts[-1][0] < x  # came back to the left


def test_tank_battle_tanks_never_drive_into_walls():
    from autoshort.lab import tank_battle as tb

    s = sim_for("tank_battle")
    walls = s.info["walls"]
    for tanks in s.info["frames"][:: FPS // 6]:
        for x, y, alive in tanks:
            if alive:
                assert not tb.circle_hits_wall(walls, x, y, tb.TANK_R - 3)
