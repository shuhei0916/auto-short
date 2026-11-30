"""The fortune format with the 16 MBTI types instead of the 12 zodiac signs."""
from __future__ import annotations

from . import fortune_war


def simulate(seed: int, attempt: int = 0):
    sim = fortune_war.simulate(seed, attempt, team_set="mbti")
    sim.fmt = "fortune_mbti"
    return sim


quality_ok = fortune_war.quality_ok
