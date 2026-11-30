"""Piano roll: a ball hops across piano keys and plays a melody.

Upcoming notes scroll down toward the keys like a piano roll; the ball lands on
each one exactly on time. Ends on a final chord with every key lit.
"""
from __future__ import annotations

import random

from . import length_ok
from .base import BG, FPS, LabSim, draw_particles, lerp, particles_burst, rgb

KEYS = 15  # three octaves of the pentatonic scale used by audio._freq
KW = 64.0
KX0 = (1080 - KEYS * KW) / 2
KEY_Y = 1300.0  # top edge of the keys
KEY_H = 150.0
BR = 16.0
SCROLL = 420.0  # px/s of the falling notes
TAIL = 2.6
HOOKS = ["EVERY BOUNCE IS A NOTE", "IT PLAYS A SONG", "LISTEN TILL THE LAST NOTE"]
TITLES = ["Every bounce is a note - it plays a whole song", "A bouncing ball plays the piano",
          "This ball plays a melody (sound on)"]
RHYTHMS = [[1, 1, 1, 1], [1, 0.5, 0.5, 1, 1], [0.5, 0.5, 0.5, 0.5, 1, 1], [1.5, 0.5, 1, 1], [2, 1, 1]]


def key_x(k: int) -> float:
    return KX0 + KW * (k + 0.5)


def melody(style: random.Random, beat: float, bars: int):
    """Phrase-based melody: A A' B A'' over a chord-ish root walk. Returns [(t, key)]."""
    roots = style.choice([[5, 8, 6, 7], [5, 3, 6, 4], [7, 5, 8, 6]])
    phrases = []
    for p in range(4):
        notes = []
        for bar in range(bars // 4):
            rhythm = style.choice(RHYTHMS)
            k = roots[(p + bar) % 4]
            for dur in rhythm:
                k = max(0, min(KEYS - 1, k + style.choice([-2, -1, -1, 1, 1, 2, 3, -3])))
                notes.append((dur, k))
        phrases.append(notes)
    order = [0, 1, 0, 2, 0, 3]
    out, t = [], 1.0
    for p in order:
        for dur, k in phrases[p]:
            out.append((t, k))
            t += dur * beat
    return out, t


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 66_000 + 1000 * attempt)
    beat = style.choice([0.36, 0.4, 0.44])
    notes, end_t = melody(style, beat, 8)
    hue0 = style.random()
    finish = notes[-1][0]
    events = [{"t": t, "kind": "hit", "note": k, "amp": 0.9} for t, k in notes]
    events.append({"t": finish + beat, "kind": "boom", "note": notes[-1][1]})
    nf = int((finish + beat + TAIL) * FPS)
    # ball path: parabolic hop between consecutive landings
    hops = []
    prev_t, prev_x = 0.0, key_x(notes[0][1])
    for t, k in notes:
        hops.append((prev_t, t, prev_x, key_x(k)))
        prev_t, prev_x = t, key_x(k)

    def ball_at(t):
        if t >= finish:
            return key_x(notes[-1][1]), KEY_Y - BR
        for t0, t1, x0, x1 in hops:
            if t0 <= t < t1:
                f = (t - t0) / (t1 - t0)
                h = 90 + 380 * (t1 - t0)
                return x0 + (x1 - x0) * f, KEY_Y - BR - 4 * h * f * (1 - f)
        return hops[0][2], KEY_Y - BR

    key_col = [rgb(hue0 + 0.8 * k / KEYS, 0.7) for k in range(KEYS)]
    prng = random.Random(seed)
    parts = []
    for t, k in notes:
        parts += particles_burst(prng, t, key_x(k), KEY_Y, key_col[k], n=10, speed=(120, 380), life=(0.3, 0.6))
    for k in range(KEYS):
        parts += particles_burst(prng, finish + beat + 0.03 * k, key_x(k), KEY_Y, key_col[k], n=20,
                                 speed=(200, 800), life=(0.8, 1.5))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    def draw(c, i):
        t = i / FPS
        # piano-roll lane guides
        for k in range(KEYS):
            x0 = KX0 + KW * k
            c.rect(x0 + 2, 460, x0 + KW - 2, KEY_Y - 8, fill=(16, 16, 28) if k % 2 else (20, 20, 34))
        # falling note blocks: block bottom reaches the keys at its time
        for nt, k in notes:
            dy = (nt - t) * SCROLL
            if -30 < dy < KEY_Y - 460:
                y1 = KEY_Y - 8 - dy
                y0 = max(460, y1 - 70)
                if y1 > 460:
                    c.rect(KX0 + KW * k + 6, y0, KX0 + KW * (k + 1) - 6, min(y1, KEY_Y - 8), fill=lerp(BG, key_col[k], 0.8), radius=8)
        # keys
        final = t >= finish + beat
        for k in range(KEYS):
            lit = 0.0
            for nt, kk in notes:
                if kk == k and 0 <= t - nt < 0.35:
                    lit = max(lit, 1 - (t - nt) / 0.35)
            if final:
                lit = max(lit, 0.6 + 0.4 * ((i // 6 + k) % 2))
            x0 = KX0 + KW * k
            c.rect(x0 + 3, KEY_Y, x0 + KW - 3, KEY_Y + KEY_H, fill=lerp((235, 235, 240), key_col[k], 0.25 + 0.75 * lit), radius=10)
        draw_particles(c, parts, t, gravity=1200)
        bx, by = ball_at(t)
        col = (255, 255, 255)
        for j in range(1, 12):
            px, py = ball_at(t - j / FPS)
            c.circle(px, py, BR * (0.9 - j * 0.06), lerp(BG, (255, 255, 255), 0.4 * (1 - j / 12)))
        c.ball(bx, by, BR, (255, 230, 120))

    def overlay(txt, i):
        t = i / FPS
        played = sum(1 for nt, _ in notes if nt <= t)
        if t < finish + beat:
            txt(540, 1620, f"{played} / {len(notes)}", size=110)
            txt(540, 1525, "NOTES", size=48, fill=(200, 200, 210))
        else:
            txt(540, 1590, "FIN", size=170)

    return LabSim("piano_roll", seed, attempt, nf, finish + beat, events, draw, overlay, hook, title + " #shorts",
                  "A ball hops across the keys and plays a melody, one note per bounce.",
                  info={"notes": notes})


def quality_ok(sim):
    return length_ok(sim, 18, 38)
