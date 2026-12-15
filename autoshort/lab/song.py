"""A self-made pop loop for ring_drop, plus the "underwater" muffle.

Everything is synthesised here (no samples, no licensed music). The song has a
verse, a one-bar build and a 4-bar chorus. The chorus downbeat is placed exactly
on the ball's first break of its final run, and the chorus ends on the last ring.
While the ball is stuck inside a ring the music is low-passed (muffled); each
break opens it up for a moment, and from the drop on it stays open.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

from ..audio import SR

CHORUS_BEATS = 16
BPM_LO, BPM_HI, BPM_TARGET = 110.0, 135.0, 124.0
HOLD, TAU = 0.30, 0.22  # clarity: stays open HOLD s after a break, then fades with TAU
MUFFLE_HZ = 260.0
MUFFLE_GAIN = 0.6
MAJOR = [0, 2, 4, 5, 7, 9, 11]
VERSE_PROG = [5, 3, 0, 4]  # vi IV I V (scale degrees, 0-based)
CHORUS_PROG = [0, 4, 5, 3]  # I V vi IV


# ---------------------------------------------------------------- timing

def choose_tempo(t_drop: float, candidates: list[float]) -> tuple[int, float] | None:
    """Pick the candidate end time that makes drop..end exactly CHORUS_BEATS beats at
    the tempo closest to BPM_TARGET inside [BPM_LO, BPM_HI]. Returns (index, bpm)."""
    best = None
    for j, te in enumerate(candidates):
        if te <= t_drop:
            continue
        bpm = 60.0 * CHORUS_BEATS / (te - t_drop)
        if BPM_LO <= bpm <= BPM_HI and (best is None or abs(bpm - BPM_TARGET) < abs(best[1] - BPM_TARGET)):
            best = (j, bpm)
    return best


def song_grid(t_drop: float, bpm: float) -> dict:
    """Verse bars are counted back from the drop, so the song may start just before t=0."""
    bar = 4 * 60.0 / bpm
    verse_bars = math.ceil(t_drop / bar - 1e-9)
    return {"bpm": bpm, "bar": bar, "verse_bars": verse_bars, "t0": t_drop - verse_bars * bar, "t_drop": t_drop}


def clarity(times: np.ndarray, breaks: list[float], t_drop: float, finish_t: float) -> np.ndarray:
    """1 = clear music, 0 = fully muffled. Opens on every break, and for good from t_drop."""
    times = np.asarray(times, dtype=np.float64)
    b = np.asarray(sorted(breaks), dtype=np.float64)
    if len(b):
        idx = np.searchsorted(b, times, side="right") - 1
        age = times - b[np.maximum(idx, 0)]
        c = np.where(idx < 0, 0.0, np.where(age < HOLD, 1.0, np.exp(-(np.maximum(age, HOLD) - HOLD) / TAU)))
    else:
        c = np.zeros_like(times)
    c[times >= t_drop] = 1.0
    c[times >= finish_t] = 1.0
    return c


def muffle(x: np.ndarray, hz: float = MUFFLE_HZ) -> np.ndarray:
    """Zero-phase low-pass (steep), as if heard through water."""
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    spec *= 1.0 / np.sqrt(1.0 + (f / hz) ** 8)
    return np.fft.irfft(spec, n)


# ---------------------------------------------------------------- voices

def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _env(n: int, a: float, d: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t * d)


def _add(buf, at, snd):
    i = int(round(at * SR))
    if i < 0:
        snd, i = snd[-i:], 0
    m = min(len(snd), len(buf) - i)
    if m > 0:
        buf[i:i + m] += snd[:m]


def _saw(freq, dur, harm=10, detune=0.0):
    t = np.arange(int(SR * dur)) / SR
    s = np.zeros_like(t)
    for d in (-detune, detune) if detune else (0.0,):
        f = freq * (1 + d)
        for k in range(1, harm + 1):
            if f * k > 9000:
                break
            s += np.sin(2 * np.pi * f * k * t + k * 0.7) / k
    return s


def _pad(midis, dur, amp):
    n = int(SR * dur)
    s = sum(_saw(_hz(m), dur, harm=6, detune=0.004) for m in midis)
    t = np.arange(n) / SR
    env = np.minimum(1.0, t / 0.25) * np.minimum(1.0, (dur - t) / 0.15).clip(0, 1)
    return amp * s * env / len(midis)


def _pluck(midi, dur, amp, decay=9.0):
    n = int(SR * dur)
    return amp * _saw(_hz(midi), dur, harm=8) * _env(n, 0.002, decay)


def _lead(midi, dur, amp):
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = _hz(midi) * (1 + 0.006 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.2))
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = sum(np.sin(k * ph) / k for k in (1, 3, 5, 7)) + 0.3 * np.sin(2 * ph)
    env = np.minimum(1.0, t / 0.01) * (0.75 + 0.25 * np.exp(-t * 6)) * np.minimum(1.0, (dur - t) / 0.03).clip(0, 1)
    return amp * s * env


def _bass(midi, dur, amp):
    n = int(SR * dur)
    t = np.arange(n) / SR
    ph = 2 * np.pi * _hz(midi) * t
    s = np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph)
    return amp * s * np.minimum(1.0, t / 0.005) * np.minimum(1.0, (dur - t) / 0.02).clip(0, 1)


def _kick(amp):
    n = int(SR * 0.35)
    t = np.arange(n) / SR
    f = 48 + 110 * np.exp(-t * 28)
    return amp * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def _noise(rng, dur, decay, amp, hp=False):
    n = int(SR * dur)
    s = rng.standard_normal(n)
    if hp:
        s = np.diff(s, prepend=0.0)
    return amp * s * np.exp(-np.arange(n) / SR * decay)


def _snare(rng, amp):
    n = int(SR * 0.25)
    t = np.arange(n) / SR
    return amp * (0.6 * _noise(rng, 0.25, 18, 1.0, hp=True) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25))


def _chime(midi, amp):
    """A glassy break sound."""
    n = int(SR * 0.5)
    t = np.arange(n) / SR
    f = _hz(midi)
    s = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 2.01 * f * t) + 0.25 * np.sin(2 * np.pi * 3.98 * f * t)
    return amp * s * np.exp(-t * 11) * np.minimum(1.0, t / 0.001)


def _thud(amp):
    n = int(SR * 0.12)
    t = np.arange(n) / SR
    return amp * np.sin(2 * np.pi * (90 + 60 * np.exp(-t * 40)) * t) * np.exp(-t * 35)


# ---------------------------------------------------------------- song

def _chord(root: int, degree: int) -> list[int]:
    out = []
    for k in (0, 2, 4):
        d = degree + k
        out.append(root + 12 * (d // 7) + MAJOR[d % 7])
    return out


def compose(seed: int, grid: dict, duration: float, finish_t: float) -> np.ndarray:
    rng = np.random.default_rng(seed + 77)
    root = 48 + int(rng.choice([0, 2, 3, 5, 7]))  # C3, D3, Eb3, F3 or G3
    bar, vb, t0 = grid["bar"], grid["verse_bars"], grid["t0"]
    beat, s16 = bar / 4, bar / 16
    buf = np.zeros(int(SR * duration) + SR)
    motif = [int(v) for v in rng.choice([0, 1, 2, 3, 4], size=8)]
    rhythm = [1, 0, 1, 1, 0, 1, 1, 1] if rng.random() < 0.5 else [1, 1, 0, 1, 1, 0, 1, 1]

    for b in range(vb + max(4, math.ceil((finish_t - grid["t_drop"]) / bar))):
        tb = t0 + b * bar
        if tb >= finish_t:
            break
        chorus = b >= vb
        prog = CHORUS_PROG if chorus else VERSE_PROG
        ch = _chord(root, prog[b % 4])
        _add(buf, tb, _pad([m + 12 for m in ch], bar, 0.55 if chorus else 0.45))
        bass_note = ch[0] - 12
        build = b == vb - 1
        if chorus:
            for k in range(4):
                tk = tb + k * beat
                _add(buf, tk, _kick(0.95))
                if k % 2:
                    _add(buf, tk, _snare(rng, 0.45))
                _add(buf, tk + beat / 2, _noise(rng, 0.06, 60, 0.12, hp=True))
            for k in range(8):
                _add(buf, tb + k * beat / 2, _bass(bass_note + (12 if k % 2 else 0), beat / 2 * 0.9, 0.42))
            for k in range(16):
                _add(buf, tb + k * s16, _pluck(ch[k % 3] + 24, s16 * 2, 0.16, decay=14))
            for k in range(8):
                if rhythm[k]:
                    deg = prog[b % 4] + [0, 2, 4, 7, 2][motif[k]]
                    note = root + 24 + 12 * (deg // 7) + MAJOR[deg % 7]
                    _add(buf, tb + k * beat / 2, _lead(note, beat / 2 * 0.92, 0.26))
        else:
            for k in range(8):
                _add(buf, tb + k * beat / 2, _pluck(ch[(k * 2) % 3] + 12 + (12 if k % 4 == 3 else 0), beat, 0.2))
            if b >= 2 and not build:
                _add(buf, tb, _kick(0.6))
                _add(buf, tb + 2 * beat, _kick(0.6))
                _add(buf, tb, _bass(bass_note, bar * 0.95, 0.3))
            if build:  # snare roll 8ths -> 16ths, rising noise
                for k in range(16):
                    if k < 8 and k % 2:
                        continue
                    _add(buf, tb + k * s16, _snare(rng, 0.12 + 0.3 * k / 15))
                n = int(SR * bar)
                t = np.arange(n) / SR
                _add(buf, tb, rng.standard_normal(n) * (t / bar) ** 2 * 0.1)
    # finale: tonic chord + crash on the last ring
    fin = _chord(root, 0)
    for m in fin + [fin[0] + 12, fin[0] - 12]:
        _add(buf, finish_t, _pluck(m + 12, 3.0, 0.3, decay=1.2))
    _add(buf, finish_t, _kick(1.0))
    _add(buf, finish_t, _noise(rng, 2.0, 2.2, 0.25, hp=True))
    return buf[: int(SR * duration)]


def build_song_audio(sim, path: Path) -> None:
    info = sim.info
    grid = info["grid"]
    n = int(SR * sim.duration)
    music = compose(sim.seed, grid, sim.duration, sim.finish_t)
    times = np.arange(n) / SR
    c = clarity(times, info["breaks"], info.get("open_from", grid["t_drop"]), sim.finish_t)
    c = np.where(times < grid["t_drop"], np.minimum(c, info.get("verse_open", 1.0)), c)
    mix = c * music + (1 - c) * MUFFLE_GAIN * muffle(music)
    sfx = np.zeros(n + SR)
    root = 72
    last_hit = last_tick = -1.0
    for e in sim.events:
        if e["kind"] == "tick":
            if e["t"] - last_tick < 0.045:  # a streak is a fast run of chimes, not a buzz
                continue
            last_tick = e["t"]
            step = e["note"]
            deg = step % 5
            _add(sfx, e["t"], _chime(root + 12 * (step // 5) + [0, 2, 4, 7, 9][deg], 0.22))
        elif e["kind"] == "hit" and e["t"] < sim.finish_t and e["t"] - last_hit > 0.05:
            last_hit = e["t"]
            _add(sfx, e["t"], _thud(0.35))
    out = mix + sfx[:n]
    out = np.tanh(out * 1.1)
    pcm = (out / max(1e-9, np.abs(out).max()) * 0.89 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())
