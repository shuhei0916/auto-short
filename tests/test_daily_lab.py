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


@pytest.mark.parametrize("fmt", ["many_rings", "shrinking_circle", "sword", "elimination"])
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
