"""Shrinking circle: every bounce shrinks the ring around the ball.

Each old ring stays behind as a thin coloured outline, so the run leaves a
rainbow of growth rings. The ball speeds up as space runs out; it ends with POP!
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, LabSim, draw_particles, lerp, particles_burst, rgb
from .physics import Ball, inside_circle

CX, CY = 540.0, 930.0
R0 = 470.0
SUB = 8
TAIL = 2.4
HOOKS = ["SMALLER EVERY BOUNCE", "HOW LONG UNTIL IT POPS?", "NO ROOM LEFT IN 3... 2..."]
TITLES = ["The circle shrinks every bounce - until POP", "How many bounces until there is no room?",
          "Smaller every bounce..."]


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 110_000)
    rng = random.Random(seed * 7919 + attempt + 110)
    shrink = style.uniform(0.955, 0.965)  # each bounce keeps this share of the free space
    hue0 = style.random()
    a = rng.uniform(0, TAU)
    b = Ball(0.0, -40.0, 520 * math.cos(a), 520 * math.sin(a), 22.0)
    g = 1600.0
    R = R0
    radii = [R0]  # ring radius after each bounce
    dt = 1 / (FPS * SUB)
    frames, events = [], []
    finish = None
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append((b.x, b.y, len(radii)))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        if finish is not None:
            continue
        b.vy += g * dt * (R / R0) ** 0.5
        b.x += b.vx * dt
        b.y += b.vy * dt
        if inside_circle(b, R, min_inward=260 * (R / R0) ** 0.3):
            R = b.r + (R - b.r) * shrink
            radii.append(R)
            sp = min(1700.0, b.speed * 1.012)
            b.set_speed(sp)
            nb = len(radii) - 1
            events.append({"t": t, "kind": "hit", "x": b.x, "y": b.y})
            d = math.hypot(b.x, b.y)
            if d + b.r > R:
                b.x, b.y = b.x / d * (R - b.r), b.y / d * (R - b.r)
            if R - b.r < 6:
                finish = t
                events.append({"t": t, "kind": "boom", "note": 0, "x": b.x, "y": b.y})
    nf = len(frames)
    n = len(radii)
    cols = [rgb(hue0 + 0.9 * k / n, 0.8) for k in range(n)]
    prng = random.Random(seed)
    e = events[-1]
    parts = particles_burst(prng, finish, CX + e["x"], CY + e["y"], (255, 255, 255), n=220,
                            speed=(300, 1300), life=(0.8, 1.8))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    def draw(c, i):
        t = i / FPS
        x, y, k = frames[i]
        done = t >= finish
        for j in range(k - 1):
            f = 0.55
            if done:
                f = min(1.0, 0.55 + 0.45 * math.sin(min(1.0, (t - finish) * 2) * math.pi / 2 + j * 0.0))
            c.circle(CX, CY, radii[j], outline=lerp(BG, cols[j], f), width=3)
        cur = radii[k - 1]
        if not done:
            c.circle(CX, CY, cur, outline=cols[k - 1], width=10)
            for j in range(max(0, i - 18), i):
                ff = (j - i + 19) / 19
                c.circle(CX + frames[j][0], CY + frames[j][1], b.r * (0.3 + 0.6 * ff), lerp(BG, cols[k - 1], 0.5 * ff))
            c.ball(CX + x, CY + y, b.r, cols[k - 1])
        draw_particles(c, parts, t)

    def overlay(txt, i):
        t = i / FPS
        k = frames[i][2]
        if t < finish:
            room = 100 * (radii[k - 1] - b.r) / (R0 - b.r)
            txt.counter("SPACE LEFT", f"{room:.0f}%", cols[k - 1])
        else:
            txt(540, 930, "POP!", size=200)
            txt.counter("BOUNCES", str(n - 1))

    return LabSim("shrinking_circle", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Every bounce shrinks the circle and leaves a ring behind. It ends when there is no room left.",
                  info={"radii": radii, "ball_r": b.r})


def quality_ok(sim):
    return length_ok(sim, 16, 36)
