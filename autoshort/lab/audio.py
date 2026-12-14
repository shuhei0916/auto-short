"""Soundtrack for lab formats, built from LabSim.events."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from ..audio import SR, _add, _freq, _tone


def _twang(freq: float, dur: float, amp: float) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    f = freq * (1 + 0.04 * np.exp(-t * 6) * np.sin(2 * np.pi * 7 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)
    return amp * s * np.exp(-t * 4.5) * np.minimum(1.0, t / 0.003)


def _boing(freq: float, dur: float, amp: float) -> np.ndarray:
    """Rubber-band release: pitch drops and wobbles."""
    t = np.arange(int(SR * dur)) / SR
    f = freq * (1.0 - 0.35 * (1 - np.exp(-t * 5))) * (1 + 0.08 * np.exp(-t * 3) * np.sin(2 * np.pi * 9 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) + 0.4 * np.sin(2 * ph)
    return amp * s * np.exp(-t * 3.2) * np.minimum(1.0, t / 0.004)


def _plop(freq: float, dur: float, amp: float) -> np.ndarray:
    """A soft jelly "plop": a short sine whose pitch springs upward."""
    t = np.arange(int(SR * dur)) / SR
    f = freq * (0.55 + 0.45 * (1 - np.exp(-t * 40))) * (1 + 0.06 * np.sin(2 * np.pi * 18 * t) * np.exp(-t * 12))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return amp * np.sin(ph) * np.exp(-t * 16) * np.minimum(1.0, t / 0.002)


def _shot(freq: float, dur: float, amp: float, rng) -> np.ndarray:
    """A tank cannon "thump-pew": a falling chirp over a short noise burst."""
    t = np.arange(int(SR * dur)) / SR
    f = freq * (1.0 + 1.5 * np.exp(-t * 30))
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(ph) * np.exp(-t * 14)
    noise = rng.standard_normal(len(t)) * np.exp(-t * 45) * 0.6
    return amp * (tone + noise) * np.minimum(1.0, t / 0.002)


def build_lab_audio(sim, path: Path) -> None:
    if sim.info.get("song"):
        from .song import build_song_audio

        return build_song_audio(sim, path)
    rng = np.random.default_rng(sim.seed)
    buf = np.zeros(int(SR * sim.duration) + SR, dtype=np.float64)
    span = 14
    walk = 0
    last_hit = -1.0
    for e in sim.events:
        kind, t, amp = e["kind"], e["t"], e.get("amp", 1.0)
        if kind in ("hit", "tick"):
            if t - last_hit < 0.04:
                continue
            last_hit = t
            if "note" in e:
                step = e["note"]
            else:
                pos = walk % (2 * span)
                step = pos if pos <= span else 2 * span - pos
                walk += 1
            dur, decay = (0.45, 11.0) if kind == "hit" else (0.12, 40.0)
            _add(buf, t, _tone(_freq(step), dur, decay, 0.5 * amp))
        elif kind == "twang":
            _add(buf, t, _twang(_freq(e.get("note", 0)) / 2, 0.8, 0.45 * amp))
        elif kind == "boing":
            _add(buf, t, _boing(_freq(e.get("note", 0)) / 2, 0.9, 0.5 * amp))
        elif kind == "plop":
            _add(buf, t, _plop(_freq(e.get("note", 0)), 0.3, 0.45 * amp))
        elif kind == "shot":
            _add(buf, t, _shot(_freq(e.get("note", 0) % 5) / 2, 0.25, 0.4 * amp, rng))
        elif kind == "boom":
            root = e.get("note", 0) % 5
            for off, a in ((0, 0.5), (2, 0.4), (4, 0.35)):
                _add(buf, t, _tone(_freq(root + off) / 2, 0.9, 5.0, a * amp))
            n = int(SR * 0.35)
            _add(buf, t, rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 14) * 0.35 * amp)
    for j in range(6):  # finale arpeggio, the same signature as the main formats
        _add(buf, sim.finish_t + 0.09 * j, _tone(_freq(5 + 2 * j), 1.2, 4.0, 0.45))
    buf = buf[: int(SR * sim.duration)]
    buf = np.tanh(buf * 0.9)
    pcm = (buf / max(1e-9, np.abs(buf).max()) * 0.89 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())
