"""Elimination: 8 coloured balls in a spinning ring with one gap.

The gap is a real hole in the ring: whoever falls out through it is eliminated
and takes the lowest open place in the ranking. Last ball inside wins: "<COLOUR> WINS!".
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, TEAMS, LabSim, draw_particles, lerp, particles_burst
from .physics import Ball, angle_in_gap, collide, inside_circle

CX, CY = 540.0, 930.0
R = 430.0
SUB = 8
TAIL = 2.6
BR = 30.0
# Solid, high-contrast colours (team names from TEAMS, so comments still say "RED", "BLUE"...)
COLORS = {
    "RED": (235, 35, 45), "BLUE": (30, 95, 255), "GREEN": (30, 200, 60), "YELLOW": (255, 225, 0),
    "PURPLE": (145, 55, 225), "ORANGE": (255, 135, 0), "PINK": (255, 110, 225), "CYAN": (0, 225, 255),
}
HOOKS = ["LAST ONE INSIDE WINS", "PICK YOUR COLOUR", "WHO SURVIVES?"]
TITLES = ["Last ball inside wins - pick your colour", "8 balls, 1 gap - who survives?",
          "Comment your colour before it ends"]


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 33_000)
    rng = random.Random(seed * 7919 + attempt + 33)
    n = 8
    gap0 = math.radians(style.uniform(18, 22))
    omega = style.choice([1, -1]) * style.uniform(0.8, 1.2)
    phase = rng.uniform(0, TAU)
    balls = []
    for k in range(n):
        a = TAU * k / n + rng.uniform(-0.2, 0.2)
        rr = rng.uniform(120, 260)
        va = rng.uniform(0, TAU)
        balls.append(Ball(rr * math.cos(a), rr * math.sin(a), 450 * math.cos(va), 450 * math.sin(va), BR, k))
    g = 1300.0
    dt = 1 / (FPS * SUB)
    frames, events, out_t = [], [], {}
    closed_until = 0.0
    gaps = []  # gap width per frame
    finish = winner = None
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append([(b.x, b.y, b.alive) for b in balls])
            gaps.append(gap0 + math.radians(4) * sum(not b.alive for b in balls))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        live = [b for b in balls if b.alive]
        for b in balls:
            b.vy += g * dt
            b.x += b.vx * dt
            b.y += b.vy * dt
        if finish is not None:
            for b in live:  # winner keeps bouncing, gap shut
                if inside_circle(b, R, min_inward=420):
                    pass
            continue
        for i in range(len(live)):
            for j in range(i + 1, len(live)):
                if collide(live[i], live[j]) > 250:
                    events.append({"t": t, "kind": "tick", "note": 7 + live[i].id % 5})
        gap = gap0 + math.radians(4) * (n - len(live))  # fewer balls, wider gap
        for b in live:
            d = math.hypot(b.x, b.y)
            if d + b.r < R:
                continue
            if angle_in_gap(b.x, b.y, phase + omega * t, gap, b.r, R):
                if d - b.r > R + 4:  # fully outside: eliminated
                    b.alive = False
                    out_t[b.id] = t
                    events.append({"t": t, "kind": "boom", "note": b.id, "x": b.x, "y": b.y, "who": b.id})
                continue
            if d - b.r > R - 2 * b.r and d > R:  # already half through the gap: let it go
                continue
            if inside_circle(b, R, min_inward=420):
                b.vx *= 1.004
                b.vy *= 1.004
                if b.speed > 1500:
                    b.set_speed(1500)
                events.append({"t": t, "kind": "hit", "x": b.x, "y": b.y})
        live = [b for b in balls if b.alive]
        if len(live) == 1:
            finish, winner = t, live[0].id
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    prng = random.Random(seed)
    parts = []
    for e in events:
        if e["kind"] == "boom":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], TEAMS[e["who"]][1], n=70)
    win_t = finish
    parts += particles_burst(prng, win_t, CX, CY, TEAMS[winner][1], n=200, speed=(300, 1100), life=(1.0, 2.0))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    out_order = sorted(out_t, key=out_t.get)

    def col(k):
        return COLORS[TEAMS[k][0]]

    def solid(c, x, y, color):
        c.circle(x, y, BR, (255, 255, 255))
        c.circle(x, y, BR - 4, color)

    def draw(c, i):
        t = i / FPS
        tt = min(t, finish)
        gap = gaps[i]
        st = math.degrees(phase + omega * tt + gap)
        c.arc(CX, CY, R, st, st + 360 - math.degrees(gap), (235, 235, 245), 10)  # the gap is background
        draw_particles(c, parts, t)
        for k, (x, y, alive) in enumerate(frames[i]):
            if alive or (k in out_t and t - out_t[k] < 0.05):
                solid(c, CX + x, CY + y, col(k))
            elif k in out_t and y < 1200:
                c.circle(CX + x, CY + y, BR, lerp(BG, col(k), 0.35))

    def overlay(txt, i):
        t = i / FPS
        # ranking board: places 1-8, filled from 8th upward as balls fall out
        placed = {n - j: k for j, k in enumerate(out_order) if out_t[k] <= t}
        if t >= finish:
            placed[1] = winner
        for place in range(1, n + 1):
            row, colm = divmod(place - 1, 4)
            x, y = 165 + 250 * colm, 1450 + 120 * row
            k = placed.get(place)
            fresh = k is not None and t - (finish if place == 1 else out_t[k]) < 0.35
            r = 40 if fresh else 34
            if k is None:
                txt.d.ellipse([x - 34, y - 34, x + 34, y + 34], outline=(80, 80, 100), width=4)
            else:
                txt.d.ellipse([x - r, y - r, x + r, y + r], fill=col(k), outline=(255, 255, 255), width=4)
            txt(x - 62, y, f"{place}", size=46, fill=(200, 200, 210) if k is None else (255, 255, 255), anchor="rm")
        if t >= finish:
            name = TEAMS[winner][0]
            txt(540, 1740, f"{name} WINS!", size=130, fill=col(winner), max_w=980)

    return LabSim("elimination", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "8 balls, one spinning gap. Fall out and you are eliminated. Last ball inside wins.",
                  winner=TEAMS[winner][0], info={"out_order": sorted(out_t, key=out_t.get)})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    outs = sorted(e["t"] for e in sim.events if e["kind"] == "boom")
    if outs[0] > 6.0:
        return False, "first elimination too late"
    if max(b - a for a, b in zip(outs, outs[1:])) > 8.0:
        return False, "dull stretch"
    return True, "ok"
