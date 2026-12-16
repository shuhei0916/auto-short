"""Experimental formats for trial videos. Adopted ones are listed in sim.LAB_DAILY and join the daily rotation."""
from __future__ import annotations

import importlib

LAB_FORMATS = (
    "many_rings",
    "vortex",
    "elimination",
    "color_war",
    "plinko_score",
    "piano_roll",
    "mandala",
    "battle_royale",
    "color_sort",
    "shrinking_circle",
    "spirograph",
    "race_to_100",
    "sword",
    "fortune_war",
    "fortune_mbti",
    "merge_drop",
    "jelly_blocks",
    "tank_battle",
    "ring_drop",
    "rps_battle",
)
# Formats that end with "<TEAM> WINS!" (comment bait: viewers guess the winner).
WINNER_FORMATS = ("elimination", "color_war", "battle_royale", "race_to_100", "tank_battle")


def module(fmt: str):
    if fmt not in LAB_FORMATS:
        raise ValueError(f"unknown lab format {fmt!r}")
    return importlib.import_module(f".{fmt}", __name__)


def find_lab_sim(fmt: str, seed: int, max_attempts: int = 60):
    m = module(fmt)
    for attempt in range(max_attempts):
        sim = m.simulate(seed, attempt)
        if sim is not None and m.quality_ok(sim)[0]:
            return sim
    raise RuntimeError(f"{fmt} seed {seed}: no acceptable run in {max_attempts} attempts")


def length_ok(sim, lo: float = 15.0, hi: float = 40.0) -> tuple[bool, str]:
    if not lo <= sim.duration <= hi:
        return False, f"duration={sim.duration:.1f}s outside {lo:.0f}-{hi:.0f}s"
    return True, "ok"
