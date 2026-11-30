"""Plinko score: one big ball, ten drops, a target score.

Uses the peg board of the plinko format. Edge slots are worth the most.
Ends with TARGET HIT! or the final score when it falls short.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, LabSim, draw_particles, lerp, particles_burst, rgb
from ..plinko import DX, PEG_R, ROW_DY, TOP_Y, bin_x, board

CX = 540.0
BR = 11.0
G = 2400.0
REST = 0.5
SUB = 8
TAIL = 3.0
DROPS = 10
GAP = 1.7  # seconds between releases
VALUES = {10: [100, 25, 10, 5, 2, 1, 2, 5, 10, 25, 100]}
HOOKS = ["CAN IT SCORE {n} IN 10 DROPS?", "{n} POINTS. 10 DROPS.", "WILL IT HIT {n}?"]
TITLES = ["Can one ball score {n} in 10 drops?", "{n} points in 10 drops - possible?",
          "Guess: will it hit {n} points?"]


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 55_000)
    rng = random.Random(seed * 7919 + attempt + 55)
    rows = 10
    values = VALUES[rows]
    target = style.choice([100, 150, 200])
    pegs, bins_top, floor = board(rows)
    by_row = [[q for q in pegs if abs(q[1] - (TOP_Y + i * ROW_DY)) < 1] for i in range(rows)]
    hue0 = style.random()
    dt = 1 / (FPS * SUB)
    frames, events, landed = [], [], []  # landed: (t, bin, value, total)
    total, drop, step, t = 0, 0, 0, 0.0
    active = []  # [x, y, vx, vy]
    released = 0
    stack = [0] * (rows + 1)
    finish = None
    hit_t = None
    left, right = bin_x(rows, 0) - DX / 2 + BR, bin_x(rows, rows) + DX / 2 - BR
    while True:
        if step % SUB == 0:
            frames.append(([(q[0], q[1]) for q in active], total, drop))
            if finish is not None and t >= finish + TAIL:
                break
        t += dt
        step += 1
        if finish is not None:
            continue
        if released < DROPS and t >= 0.8 + GAP * released:
            active.append([CX + rng.uniform(-6, 6), TOP_Y - 120, rng.uniform(-10, 10), 0.0])
            released += 1
        for q in list(active):
            x, y, vx, vy = q
            vy += G * dt
            x += vx * dt
            y += vy * dt
            row = int((y - TOP_Y) / ROW_DY + 0.5)
            for r in (row - 1, row, row + 1):
                if not 0 <= r < rows:
                    continue
                for px, py in by_row[r]:
                    dx, dy = x - px, y - py
                    d = math.hypot(dx, dy)
                    if 0 < d < BR + PEG_R:
                        nx, ny = dx / d, dy / d
                        vn = vx * nx + vy * ny
                        if vn < 0:
                            vx -= (1 + REST) * vn * nx
                            vy -= (1 + REST) * vn * ny
                            vx = vx * 0.55 + rng.uniform(-1, 1) * 32
                            events.append({"t": t, "kind": "hit", "note": 14 - r, "amp": 0.6})
                        x, y = px + nx * (BR + PEG_R), py + ny * (BR + PEG_R)
            if x < left:
                x, vx = left, abs(vx)
            if x > right:
                x, vx = right, -abs(vx)
            q[:] = [x, y, vx, vy]
            if y >= floor - BR - stack_h(stack, x, rows):
                k = min(rows, max(0, int(round((x - CX) / DX + rows / 2))))
                total += values[k]
                stack[k] += 1
                drop += 1
                landed.append((t, k, values[k], total, stack[k]))
                events.append({"t": t, "kind": "boom" if values[k] >= 25 else "hit", "note": 2 + values[k] % 7})
                if hit_t is None and total >= target:
                    hit_t = t
                active.remove(q)
                if drop == DROPS:
                    finish = t
    events.append({"t": finish, "kind": "boom", "note": 0 if total >= target else 3})
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    nb = rows + 1
    bin_col = [rgb(hue0 + 0.5 * abs(k - rows / 2) / (rows / 2), 0.75) for k in range(nb)]
    prng = random.Random(seed)
    parts = []
    for (lt, k, v, tot, h) in landed:
        parts += particles_burst(prng, lt, bin_x(rows, k), floor - 20, bin_col[k], n=12 + v, speed=(150, 500 + 4 * v))
    success = total >= target
    if success:
        parts += particles_burst(prng, hit_t, CX, 900, (255, 255, 255), n=200, speed=(300, 1100), life=(1, 2))
    hook = random.Random(seed).choice(HOOKS).format(n=target)
    title = random.Random(seed + 1).choice(TITLES).format(n=target)

    def draw(c, i):
        t = i / FPS
        for px, py in pegs:
            c.circle(px, py, PEG_R, (70, 72, 100))
        for k in range(nb + 1):
            xx = bin_x(rows, 0) - DX / 2 + k * DX
            c.line([(xx, bins_top), (xx, floor)], (60, 62, 90), 5)
        c.line([(bin_x(rows, 0) - DX / 2, floor), (bin_x(rows, rows) + DX / 2, floor)], (60, 62, 90), 5)
        for (lt, k, v, tot, h) in landed:
            if lt <= t:
                c.ball(bin_x(rows, k), floor - BR - 2 - (h - 1) * (2 * BR + 2), BR, bin_col[k])
        draw_particles(c, parts, t)
        for x, y in frames[i][0]:
            c.ball(x, y, BR, (255, 255, 255))

    def overlay(txt, i):
        t = i / FPS
        for k in range(nb):
            txt(bin_x(rows, k), bins_top - 26, str(values[k]), size=30, fill=bin_col[k], stroke=3)
        _, tot, dr = frames[i]
        recent = [q for q in landed if 0 <= t - q[0] < 0.8]
        for (lt, k, v, _, h) in recent:
            f = (t - lt) / 0.8
            txt(bin_x(rows, k), floor - 120 - 120 * f, f"+{v}", size=60, fill=bin_col[k])
        y0 = floor + 110
        txt(270, y0, "SCORE", size=48, fill=(200, 200, 210))
        reached = tot >= target
        txt(270, y0 + 95, f"{tot}/{target}", size=100, fill=(120, 255, 140) if reached else (255, 255, 255))
        txt(810, y0, "DROPS LEFT", size=48, fill=(200, 200, 210))
        txt(810, y0 + 95, str(DROPS - dr), size=100)
        if finish is not None and t >= finish:
            if success:
                txt(540, 1770, "TARGET HIT!", size=130, fill=(120, 255, 140))
            else:
                txt(540, 1770, f"SHORT BY {target - tot}", size=120, fill=(255, 90, 90))

    return LabSim("plinko_score", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "One ball, ten drops, edge slots worth the most. Will it reach the target?",
                  info={"total": total, "target": target, "landed": [q[1] for q in landed], "hit_t": hit_t})


def stack_h(stack, x, rows):
    k = min(rows, max(0, int(round((x - CX) / DX + rows / 2))))
    return stack[k] * (2 * BR + 2)


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    tot, tgt = sim.info["total"], sim.info["target"]
    if abs(tot - tgt) > 0.35 * tgt:
        return False, "result not close to the target"
    return True, "ok"
