"""Render a lab format to MP4 (plus a JSON summary next to it). Never touches history/."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import LAB_FORMATS, find_lab_sim
from .audio import build_lab_audio
from .base import render_lab


def make_lab(fmt: str, seed: int, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sim = find_lab_sim(fmt, seed)
    base = out_dir / f"{fmt}_{seed:05d}"
    wav, mp4 = base.with_suffix(".wav"), base.with_suffix(".mp4")
    build_lab_audio(sim, wav)
    render_lab(sim, wav, mp4)
    wav.unlink()
    meta = {
        "format": fmt,
        "seed": seed,
        "attempt": sim.attempt,
        "title": sim.title,
        "hook": sim.hook,
        "description": sim.blurb,
        "duration": round(sim.duration, 2),
        "finish_t": round(sim.finish_t, 2),
        "winner": sim.winner,
    }
    base.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"{mp4}  {sim.duration:.1f}s  (rendered in {time.time() - t0:.0f}s)")
    return mp4


__all__ = ["LAB_FORMATS", "make_lab"]
