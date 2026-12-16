import math

from autoshort.lab import find_lab_sim
from autoshort.lab import rps_battle as rps

SEED = 3
_sim = {}


def sim():
    if "s" not in _sim:
        _sim["s"] = find_lab_sim("rps_battle", SEED)
    return _sim["s"]


def test_rules_rock_beats_scissors_beats_paper_beats_rock():
    R, P, S = rps.ROCK, rps.PAPER, rps.SCISSORS
    assert rps.beats(R, S) and rps.beats(S, P) and rps.beats(P, R)
    assert not rps.beats(S, R) and not rps.beats(P, S) and not rps.beats(R, P)
    assert not any(rps.beats(k, k) for k in (R, P, S))


def test_every_knockout_follows_the_rules_unless_the_winner_had_a_star():
    for k in sim().info["kills"]:
        assert k["killer_kind"] != k["victim_kind"]
        assert rps.beats(k["killer_kind"], k["victim_kind"]) or k["star"]
        assert not k["victim_star"]


def test_ends_when_only_one_hand_is_left_and_it_is_the_winner():
    s = sim()
    counts = s.info["counts"]  # per frame: alive per kind
    fin = int(round(s.finish_t * 60))
    assert sum(c > 0 for c in counts[-1]) == 1
    assert sum(c > 0 for c in counts[fin - 2]) == 2
    w = [k for k in range(3) if counts[-1][k] > 0][0]
    assert rps.NAMES[w] == s.info["winner_kind"]
    assert s.info["kills"][-1]["t"] == s.finish_t


def test_ball_count_changes_only_by_knockouts_and_splits():
    s = sim().info
    n0 = sum(s["counts"][0])
    assert n0 == 3 * rps.PER_KIND
    assert sum(s["counts"][-1]) == n0 - len(s["kills"]) + len(s["splits"])


def test_items_are_picked_up():
    s = sim().info
    assert len(s["pickups"]) >= 1
    assert {p["item"] for p in s["pickups"]} <= {"star", "split"}


def test_balls_stay_in_the_box():
    s = sim().info
    for frame in s["frames"][::10]:
        for x, y, kind, alive, star in frame:
            if alive:
                assert rps.LEFT + rps.BR - 1 <= x <= rps.RIGHT - rps.BR + 1
                assert rps.TOP + rps.BR - 1 <= y <= rps.BOTTOM - rps.BR + 1
