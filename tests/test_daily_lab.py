"""Lab formats adopted into the daily rotation go through the normal `make` path."""
import json

import pytest

import autoshort.__main__ as cli
from autoshort.schedule import meta_path_for


@pytest.fixture
def no_render(monkeypatch):
    calls = []

    def fake_render(sim, audio, out, only_frames=None):
        calls.append(sim.fmt)
        out.write_bytes(b"mp4")

    monkeypatch.setattr(cli, "render_lab", fake_render)
    return calls


@pytest.mark.parametrize(
    "fmt", ["many_rings", "shrinking_circle", "sword", "elimination", "tank_battle", "jelly_blocks", "ring_drop"]
)
def test_make_renders_an_adopted_lab_format_with_upload_metadata(fmt, tmp_path, no_render):
    mp4 = cli.make(7, tmp_path / "out", fmt, history=tmp_path / "history")
    assert no_render == [fmt]
    assert mp4.name == f"{fmt}_00007.mp4"
    meta = json.loads(meta_path_for(mp4, tmp_path / "history").read_text())
    assert meta["format"] == fmt and meta["seed"] == 7
    assert meta["title"].endswith("#shorts") and len(meta["title"]) <= 100
    assert "#shorts" in meta["description"]
    assert meta["tags"] and meta["hook"]
    assert 15 <= meta["duration"] <= 40 and meta["finish_t"] < meta["duration"]
    assert meta["bounces"] > 0
    assert meta["uploaded"] is None
    assert not mp4.with_suffix(".wav").exists()


def test_rotation_picks_the_adopted_lab_formats():
    assert cli.format_for(10) == "many_rings"
    assert cli.format_for(11) == "shrinking_circle"
    assert cli.format_for(12) == "sword"
    assert cli.format_for(13) == "elimination"


def test_sword_posts_every_other_seed_from_70():
    """sword was the hit (2026-12-14): one of the two daily slots is sword (seeds 70-82)."""
    seeds = range(cli.SWORD_EVERY_OTHER_FROM, cli.SWORD_EVERY_THIRD_FROM)
    fmts = [cli.format_for(s) for s in seeds]
    assert fmts[1::2] == ["sword"] * len(fmts[1::2])
    others = fmts[0::2]
    assert "sword" not in others
    assert others == list(cli.OTHERS_FROM_70[: len(others)])
    # the seeds already posted keep their format
    assert [cli.format_for(s) for s in range(76, 83)] == [
        "ball_grow", "sword", "jelly_blocks", "sword", "plinko", "sword", "many_rings"]


def test_sword_posts_every_third_seed_from_83():
    """2026-12-21: sword views fell to the others' level; owner asked for 1 in 3 again."""
    assert cli.SWORD_EVERY_THIRD_FROM == 83
    n = len(cli.OTHERS_FROM_70)
    seeds = range(cli.SWORD_EVERY_THIRD_FROM, cli.SWORD_EVERY_THIRD_FROM + 6 * n)
    fmts = [cli.format_for(s) for s in seeds]
    assert fmts[2::3] == ["sword"] * (2 * n)
    others = [f for i, f in enumerate(fmts) if i % 3 != 2]
    assert "sword" not in others
    # the other slots cycle evenly, carrying on from seed 82 (many_rings)
    assert sorted(others) == sorted(list(cli.OTHERS_FROM_70) * 4)
    assert all(a != b for a, b in zip(others, others[1:]))
    assert fmts[:4] == ["shrinking_circle", "elimination", "sword", "tank_battle"]
    # no two swords back to back across the switch
    allf = [cli.format_for(s) for s in range(70, 100)]
    assert all(not (a == b == "sword") for a, b in zip(allf, allf[1:]))


def test_the_three_new_formats_join_the_other_slot_from_70():
    """2026-12-15: owner added tank_battle, jelly_blocks and ring_drop to the daily posts."""
    rest = [f for f in cli.FORMATS if f != "sword"]
    assert sorted(cli.OTHERS_FROM_70) == sorted(rest + ["tank_battle", "jelly_blocks", "ring_drop"])
    assert set(cli.OTHERS_FROM_70) <= set(cli.DAILY_FORMATS)
    assert {"tank_battle", "jelly_blocks", "ring_drop"} <= set(cli.LAB_DAILY)
    # each new format posts within the first five days of the new mix
    first = [cli.format_for(s) for s in range(70, 80, 2)]
    assert {"tank_battle", "jelly_blocks", "ring_drop"} <= set(first)
    # the two ring formats never post back to back
    o = cli.OTHERS_FROM_70
    gap = abs(o.index("many_rings") - o.index("ring_drop"))
    assert min(gap, len(o) - gap) >= 2


def test_rotation_before_70_is_unchanged():
    assert cli.SWORD_EVERY_OTHER_FROM == 70
    assert [cli.format_for(s) for s in (63, 64, 65, 66, 67, 68, 69)] == list(cli.FORMATS)


def test_sword_metadata_varies_across_a_week_of_seeds():
    from autoshort.lab import sword

    assert len(sword.TITLES) >= 5 and len(sword.HOOKS) >= 5
    assert all(len(t.format(n=6)) + len(" #shorts") <= 100 for t in sword.TITLES)
