"""Color war: four teams, one ball each, fight over a grid.

A ball moves freely through its own colour. When it hits another colour it
paints that cell and bounces. When the timer runs out, the biggest territory wins.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import FPS, TAU, TEAMS, LabSim, lerp

N = 26  # cells per side
CELL = 36.0
X0 = (1080 - N * CELL) / 2
Y0 = 480.0
SUB = 6
BR = 14.0
TAIL = 3.0
HOOKS = ["WHICH COLOUR TAKES OVER?", "PICK A TEAM", "BIGGEST AREA WINS"]
TITLES = ["Which colour takes over the board? Pick a team", "4 colours fight for the board",
          "Biggest area wins - comment your team"]


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 44_000)
    rng = random.Random(seed * 7919 + attempt + 44)
    teams = style.sample(range(len(TEAMS)), 4)
    duration = style.choice([24.0, 26.0, 28.0])
    grid = [[(1 if c >= N // 2 else 0) + (2 if r >= N // 2 else 0) for c in range(N)] for r in range(N)]
    balls = []
    for k in range(4):
        cx = (N / 4 if k % 2 == 0 else 3 * N / 4) * CELL
        cy = (N / 4 if k < 2 else 3 * N / 4) * CELL
        a = rng.uniform(0, TAU)
        balls.append([cx, cy, math.cos(a), math.sin(a)])
    dt = 1 / (FPS * SUB)
    frames, counts_f, events, flips = [], [], [], []
    step, t = 0, 0.0
    counts = [N * N // 4] * 4
    while True:
        if step % SUB == 0:
            frames.append([(b[0], b[1]) for b in balls])
            counts_f.append(tuple(counts))
            if t >= duration + TAIL:
                break
        t += dt
        step += 1
        if t >= duration:
            continue
        speed = 820 + 30 * t
        for k, b in enumerate(balls):
            b[0] += b[2] * speed * dt
            b[1] += b[3] * speed * dt
            # walls
            if b[0] < BR:
                b[0], b[2] = BR, abs(b[2])
            if b[0] > N * CELL - BR:
                b[0], b[2] = N * CELL - BR, -abs(b[2])
            if b[1] < BR:
                b[1], b[3] = BR, abs(b[3])
            if b[1] > N * CELL - BR:
                b[1], b[3] = N * CELL - BR, -abs(b[3])
            for axis, sgn in ((0, 1), (0, -1), (1, 1), (1, -1)):
                px = b[0] + (sgn * BR if axis == 0 else 0)
                py = b[1] + (sgn * BR if axis == 1 else 0)
                c, r = int(px // CELL), int(py // CELL)
                if 0 <= c < N and 0 <= r < N and grid[r][c] != k:
                    counts[grid[r][c]] -= 1
                    counts[k] += 1
                    grid[r][c] = k
                    flips.append((t, r, c, k))
                    if axis == 0:
                        b[2] = -sgn * abs(b[2])
                    else:
                        b[3] = -sgn * abs(b[3])
                    # tiny nudge so paths never lock into a loop
                    a = math.atan2(b[3], b[2]) + rng.uniform(-0.08, 0.08)
                    b[2], b[3] = math.cos(a), math.sin(a)
                    if abs(b[2]) < 0.15 or abs(b[3]) < 0.15:  # no near-axis paths
                        a += 0.3
                        b[2], b[3] = math.cos(a), math.sin(a)
                    if not events or t - events[-1]["t"] > 0.05:
                        events.append({"t": t, "kind": "tick", "note": 3 + 3 * k + rng.randint(0, 2), "amp": 0.6})
                    break
    final = counts_f[-1]
    best = max(range(4), key=lambda k: final[k])
    finish = duration
    events.append({"t": finish, "kind": "boom", "note": 0})
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    cols = [TEAMS[k][1] for k in teams]
    dark = [lerp((10, 10, 18), c, 0.42) for c in cols]
    names = [TEAMS[k][0] for k in teams]
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    # rebuild grid state per frame lazily: keep a running grid while rendering in order
    state = {"i": -1, "fi": 0, "grid": [[(1 if c >= N // 2 else 0) + (2 if r >= N // 2 else 0) for c in range(N)] for r in range(N)]}

    def grid_at(i):
        if i < state["i"]:
            state.update(i=-1, fi=0, grid=[[(1 if c >= N // 2 else 0) + (2 if r >= N // 2 else 0) for c in range(N)] for r in range(N)])
        t = i / FPS
        g = state["grid"]
        while state["fi"] < len(flips) and flips[state["fi"]][0] <= t:
            _, r, c, k = flips[state["fi"]]
            g[r][c] = k
            state["fi"] += 1
        state["i"] = i
        return g

    def draw(c, i):
        g = grid_at(i)
        t = i / FPS
        for r in range(N):
            for cc in range(N):
                x, y = X0 + cc * CELL, Y0 + r * CELL
                c.rect(x + 1, y + 1, x + CELL - 1, y + CELL - 1, fill=dark[g[r][cc]], radius=4)
        if t >= finish:  # winner flash
            f = min(1.0, (t - finish) / 0.4)
            for r in range(N):
                for cc in range(N):
                    if g[r][cc] == best:
                        x, y = X0 + cc * CELL, Y0 + r * CELL
                        c.rect(x + 1, y + 1, x + CELL - 1, y + CELL - 1, fill=lerp(dark[best], cols[best], f), radius=4)
        for k, (x, y) in enumerate(frames[i]):
            c.ball(X0 + x, Y0 + y, BR + 3, cols[k])

    def overlay(txt, i):
        t = i / FPS
        cnt = counts_f[i]
        y = 1480
        for k in range(4):
            x = 135 + 270 * k
            pct = 100 * cnt[k] / (N * N)
            txt(x, y, names[k], size=40, fill=cols[k])
            txt(x, y + 70, f"{pct:.0f}%", size=70, fill=(255, 255, 255))
        if t < finish:
            txt(540, 1700, f"{max(0.0, finish - t):.1f}s", size=90, fill=(200, 200, 210))
        else:
            txt(540, 1720, f"{names[best]} WINS!", size=140, fill=cols[best])

    return LabSim("color_war", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Four colours fight over the board. Each hit paints a cell. Biggest area when time runs out wins.",
                  winner=names[best], info={"final": final, "teams": names})


def quality_ok(sim):
    ok = length_ok(sim, 20, 36)
    if not ok[0]:
        return ok
    f = sorted(sim.info["final"], reverse=True)
    if f[0] == f[1]:
        return False, "tie"
    if f[0] - f[1] > 0.12 * sum(f):
        return False, "too one-sided"
    return True, "ok"
