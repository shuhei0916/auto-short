"""Many rings: a ball breaks out of a dense rainbow stack of thin rings.

The gaps line up in a slowly twisting spiral, so the ball can tear through
several rings in one go. The counter counts down; it ends with ESCAPED!
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import FPS, TAU, LabSim, draw_particles, particles_burst, rgb
from .physics import Ball, angle_in_gap, inside_circle

CX, CY = 540.0, 930.0
R0, R1 = 70.0, 500.0
SUB = 8
TAIL = 2.0
HOOKS = ["{n} RINGS. ONE BALL.", "CAN IT BREAK {n} RINGS?", "WATCH THE COUNTER HIT ZERO"]
TITLES = ["Can one ball break {n} rings?", "{n} rings vs 1 ball", "Watch {n} rings disappear"]


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 11_000)
    rng = random.Random(seed * 7919 + attempt + 11)
    n = style.choice([120, 140, 160])
    spacing = (R1 - R0) / (n - 1)
    radii = [R0 + spacing * k for k in range(n)]
    gap = math.radians(style.uniform(45,55))
    twist = math.radians(style.uniform(3,6))
    omega = style.choice([1, -1]) * style.uniform(0.7, 1.1)
    phases, ph = [], rng.uniform(0, TAU)
    for _ in range(n):
        phases.append(ph)
        ph += rng.uniform(-twist, 1.6 * twist)  # drifts one way: a spiral
    hue0 = style.random()
    a = rng.uniform(0, TAU)
    b = Ball(0.0, -10.0, 520 * math.cos(a), 520 * math.sin(a), 11.0)
    gravity = 1500.0
    dt = 1 / (FPS * SUB)
    broken, frames, events = 0, [], []
    finish = None
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append((b.x, b.y, broken))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        b.vy += gravity * dt
        b.x += b.vx * dt
        b.y += b.vy * dt
        if broken >= n:
            continue
        while broken < n:
            R = radii[broken]
            if math.hypot(b.x, b.y) + b.r < R:
                break
            start = phases[broken] + omega * t
            if angle_in_gap(b.x, b.y, start, gap, b.r, R):
                events.append({"t": t, "kind": "tick", "note": 14 - (broken * 15 // n), "ring": broken,
                               "x": b.x, "y": b.y})
                broken += 1
                if broken == n:
                    finish = t
                    events.append({"t": t, "kind": "boom", "note": 0, "x": b.x, "y": b.y})
                continue
            if inside_circle(b, R, min_inward=300):
                b.vx *= 1.01
                b.vy *= 1.01
                if b.speed > 1600:
                    b.set_speed(1600)
                events.append({"t": t, "kind": "hit", "x": b.x, "y": b.y})
            break

    colors = [rgb(hue0 + 0.9 * k / n, 0.8) for k in range(n)]
    prng = random.Random(seed)
    parts = []
    for e in events:
        if e["kind"] == "tick":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], colors[e["ring"]], n=6,
                                     speed=(100, 400), life=(0.3, 0.7), size=(2, 5))
        elif e["kind"] == "boom":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], (255, 255, 255), n=160,
                                     speed=(200, 900), life=(0.8, 1.6))
    hook = random.Random(seed).choice(HOOKS).format(n=n)
    title = random.Random(seed + 1).choice(TITLES).format(n=n)
    nf = len(frames)

    def draw(c, i):
        t = i / FPS
        x, y, k = frames[i]
        w = max(2.0, spacing * 0.62)
        for j in range(k, n):
            st = math.degrees(phases[j] + omega * t + gap)
            c.arc(CX, CY, radii[j], st, st + 360 - math.degrees(gap), colors[j], w)
        draw_particles(c, parts, t)
        tint = colors[min(k, n - 1)]
        for j in range(max(0, i - 20), i):
            f = (j - i + 21) / 21
            c.circle(CX + frames[j][0], CY + frames[j][1], b.r * (0.3 + 0.6 * f), tuple(int(v * 0.5 * f) for v in tint))
        c.ball(CX + x, CY + y, b.r, tint)

    def overlay(txt, i):
        k = frames[i][2]
        if finish is None or i / FPS < finish:
            txt.counter("RINGS LEFT", str(n - k), colors[min(k, n - 1)])
        else:
            txt(540, 930, "ESCAPED!", size=170)
            txt.counter("TIME", f"{finish:.1f}s")

    return LabSim("many_rings", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "A dense stack of thin rings. Every gap it finds destroys a ring.", info={"n": n})


def quality_ok(sim):
    ok = length_ok(sim, 18, 36)
    if not ok[0]:
        return ok
    ticks = [e["t"] for e in sim.events if e["kind"] == "tick"]
    if ticks[0] > 4.5:
        return False, "first break too late"
    if max(b - a for a, b in zip(ticks, ticks[1:])) > 6.5:
        return False, "dull stretch"
    return True, "ok"
