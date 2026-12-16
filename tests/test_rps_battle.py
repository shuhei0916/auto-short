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


def test_launchers_keep_firing_so_the_field_never_empties_early():
    s = sim().info
    for k in range(3):
        ts = [l["t"] for l in s["launches"] if l["kind"] == k]
        assert len(ts) >= 5
        assert ts[0] < 1.5


def test_a_hand_is_out_when_none_of_its_balls_are_left_and_its_launcher_stops():
    s = sim()
    outs = s.info["outs"]  # [{t, kind}]
    assert len(outs) == 2 and outs[0]["kind"] != outs[1]["kind"]
    for o in outs:
        assert o["t"] >= rps.GRACE
        fi = min(len(s.info["counts"]) - 1, math.ceil(o["t"] * 60))
        assert s.info["counts"][fi][o["kind"]] == 0
        assert not any(l["kind"] == o["kind"] and l["t"] > o["t"] for l in s.info["launches"])
    assert outs[-1]["t"] == s.finish_t
    winner = ({0, 1, 2} - {o["kind"] for o in outs}).pop()
    assert rps.NAMES[winner] == s.info["winner_kind"]


def test_ball_count_is_launches_minus_knockouts_plus_splits():
    s = sim().info
    assert sum(s["counts"][-1]) == len(s["launches"]) - len(s["kills"]) + len(s["splits"])


def test_items_are_picked_up():
    s = sim().info
    assert len(s["pickups"]) >= 1
    assert {p["item"] for p in s["pickups"]} <= {"star", "split"}


def test_balls_stay_in_the_round_field():
    s = sim().info
    for frame in s["frames"][::10]:
        for x, y, kind, alive, star in frame:
            assert math.hypot(x - rps.CX, y - rps.CY) <= rps.R - rps.BR + 1
