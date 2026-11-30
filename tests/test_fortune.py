import pytest

from autoshort.lab import find_lab_sim
from autoshort.lab.base import FPS
from autoshort.lab.fortune_war import simulate
from autoshort.lab.teams import MBTI, TEAM_SETS, ZODIAC, fortunes_for

SEED = 3
_cache = {}


def sim(team_set="zodiac"):
    if team_set not in _cache:
        _cache[team_set] = find_lab_sim("fortune_war", SEED) if team_set == "zodiac" else _find(team_set)
    return _cache[team_set]


def _find(team_set):
    from autoshort.lab.fortune_war import quality_ok

    for attempt in range(60):
        s = simulate(SEED, attempt, team_set=team_set)
        if quality_ok(s)[0]:
            return s
    raise AssertionError("no run")


def test_team_sets_are_swappable_and_well_formed():
    assert len(ZODIAC.members) == 12 and len(MBTI.members) == 16
    assert TEAM_SETS == {"zodiac": ZODIAC, "mbti": MBTI}
    for ts in TEAM_SETS.values():
        names = [m.name for m in ts.members]
        assert len(set(names)) == len(names)
        assert len({m.color for m in ts.members}) == len(names)
    assert "".join(m.icon for m in ZODIAC.members) == "♈♉♊♋♌♍♎♏♐♑♒♓"


def test_zodiac_icons_render_with_the_symbol_font():
    from autoshort.lab.base import SYMBOL_FONT, _font

    f = _font(40, "♌")
    assert f.path == str(SYMBOL_FONT)
    assert f.getmask("♌").getbbox() is not None


def test_fortunes_are_one_per_rank_unique_and_tiered():
    lines = fortunes_for(12, seed=5)
    assert len(lines) == len(set(lines)) == 12
    assert lines == fortunes_for(12, seed=5)  # deterministic
    from autoshort.lab.teams import FORTUNES_GOOD, FORTUNES_LOW

    assert lines[0] in FORTUNES_GOOD and lines[-1] in FORTUNES_LOW
    assert len(fortunes_for(16, seed=5)) == 16


@pytest.mark.parametrize("team_set,n", [("zodiac", 12), ("mbti", 16)])
def test_ranking_is_final_territory_order_and_cells_add_up(team_set, n):
    s = sim(team_set)
    final = s.info["final"]
    assert len(final) == n and sum(final) == s.info["cells"]
    ranking = s.info["ranking"]
    assert sorted(ranking) == list(range(n))
    assert [final[k] for k in ranking] == sorted(final, reverse=True)
    assert final[ranking[0]] > final[ranking[1]]  # a clear number one
    assert len(s.info["fortunes"]) == n


def test_balls_multiply_during_the_fight():
    s = sim()
    counts = s.info["balls_per_frame"]
    assert counts[0] == 12
    assert counts[-1] > counts[0] + 6
    assert all(b >= a for a, b in zip(counts, counts[1:]))  # never shrinks
    assert len(s.info["splits"]) == counts[-1] - counts[0]


def test_live_ranking_changes_during_the_fight():
    s = sim()
    leaders = {order[0] for order in s.info["order_per_frame"][: int(s.finish_t * FPS)]}
    assert s.info["rank_swaps"] >= 20
    assert len(leaders) >= 2


def test_text_is_japanese_and_result_screen_lasts():
    s = sim()
    assert "運勢" in s.hook and "運勢" in s.title
    assert s.duration - s.finish_t >= 6.0  # time to read the fortunes
    assert s.winner is None
