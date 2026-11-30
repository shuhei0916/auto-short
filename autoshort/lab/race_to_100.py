"""Race to 100: four balls in a box of bumpers. Every bumper or wall hit is +1.

The first ball to 100 points wins: "<COLOUR> WINS!".
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, TEAMS, LabSim, draw_particles, lerp, particles_burst
from .physics import Ball, collide

X0, X1 = 90.0, 990.0
Y0, Y1 = 470.0, 1290.0
SUB = 8
TAIL = 2.6
GOAL = 100
BR = 22.0
HOOKS = ["FIRST TO 100 WINS", "PICK A COLOUR. FIRST TO 100.", "WHO GETS TO 100 FIRST?"]
TITLES = ["First to 100 wins - pick a colour", "Race to 100 bounces - who wins?",
          "Comment your colour: first to 100 wins"]


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 130_000)
    rng = random.Random(seed * 7919 + attempt + 130)
    ids = style.sample(range(len(TEAMS)), 4)
    # bumper layout: staggered grid
    bumpers = []
    for r in range(4):
        for c in range(4 if r % 2 == 0 else 3):
            x = X0 + (X1 - X0) * ((c + (0.5 if r % 2 else 0) + 0.5) / 4)
            y = Y0 + (Y1 - Y0) * (r + 0.5) / 4
            bumpers.append((x, y, style.uniform(34, 46)))
    balls = []
    for k in range(4):
        a = rng.uniform(0, TAU)
        b = Ball(X0 + 60 + (X1 - X0 - 120) * k / 3, Y0 + 40, 900 * math.cos(a), abs(900 * math.sin(a)), BR, ids[k])
        balls.append(b)
    score = {i: 0 for i in ids}
    dt = 1 / (FPS * SUB)
    frames, events, flashes = [], [], []  # flashes: (t, bumper index, team id)
    finish = winner = None
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append(([(b.x, b.y) for b in balls], dict(score)))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        if finish is not None:
            continue
        speed = 700 + 12 * t
        for b in balls:
            b.x += b.vx * dt
            b.y += b.vy * dt
            hit = None
            if b.x < X0 + b.r:
                b.x, b.vx, hit = X0 + b.r, abs(b.vx), -1
            if b.x > X1 - b.r:
                b.x, b.vx, hit = X1 - b.r, -abs(b.vx), -1
            if b.y < Y0 + b.r:
                b.y, b.vy, hit = Y0 + b.r, abs(b.vy), -1
            if b.y > Y1 - b.r:
                b.y, b.vy, hit = Y1 - b.r, -abs(b.vy), -1
            for j, (px, py, pr) in enumerate(bumpers):
                dx, dy = b.x - px, b.y - py
                d = math.hypot(dx, dy)
                if 0 < d < pr + b.r:
                    nx, ny = dx / d, dy / d
                    vn = b.vx * nx + b.vy * ny
                    b.x, b.y = px + nx * (pr + b.r), py + ny * (pr + b.r)
                    if vn < 0:
                        b.vx -= 2 * vn * nx
                        b.vy -= 2 * vn * ny
                        hit = j
            if hit is not None:
                a = math.atan2(b.vy, b.vx) + rng.uniform(-0.12, 0.12)
                b.vx, b.vy = math.cos(a), math.sin(a)
                b.set_speed(speed)
                score[b.id] += 1
                if hit >= 0:
                    flashes.append((t, hit, b.id))
                events.append({"t": t, "kind": "tick", "note": 2 + ids.index(b.id) * 3 + score[b.id] * 9 // GOAL,
                               "amp": 0.55})
                if score[b.id] >= GOAL and finish is None:
                    finish, winner = t, b.id
                    events.append({"t": t, "kind": "boom", "note": 0, "x": b.x, "y": b.y})
        for i in range(4):
            for j in range(i + 1, 4):
                collide(balls[i], balls[j])
        for b in balls:
            if abs(b.speed - speed) > 1:
                b.set_speed(speed)
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    prng = random.Random(seed)
    wb = [b for b in balls if b.id == winner][0]
    e = [q for q in events if q["kind"] == "boom"][0]
    parts = particles_burst(prng, finish, e["x"], e["y"], TEAMS[winner][1], n=220, speed=(300, 1200), life=(1, 2))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    final = frames[-1][1]

    def draw(c, i):
        t = i / FPS
        c.rect(X0 - 6, Y0 - 6, X1 + 6, Y1 + 6, outline=(90, 90, 120), width=6, radius=18)
        for j, (px, py, pr) in enumerate(bumpers):
            col = (60, 62, 90)
            for ft, fj, fid in flashes:
                if fj == j and 0 <= t - ft < 0.25:
                    col = lerp(col, TEAMS[fid][1], 1 - (t - ft) / 0.25)
            c.circle(px, py, pr, fill=col)
        draw_particles(c, parts, t)
        pos, sc = frames[i]
        for (x, y), b in zip(pos, balls):
            c.ball(x, y, BR, TEAMS[b.id][1])

    def overlay(txt, i):
        t = i / FPS
        pos, sc = frames[i]
        y = 1400
        for k, b in enumerate(balls):
            name, col = TEAMS[b.id]
            yy = y + k * 82
            txt(110, yy, name, size=46, fill=col, anchor="lm")
            bar0, bar1 = 330, 860
            # bar background + fill drawn as text-layer rectangles
            txt.d.rounded_rectangle([bar0, yy - 18, bar1, yy + 18], 14, fill=(35, 35, 50))
            f = min(1.0, sc[b.id] / GOAL)
            if f > 0:
                txt.d.rounded_rectangle([bar0, yy - 18, bar0 + (bar1 - bar0) * f, yy + 18], 14, fill=col)
            txt(970, yy, str(sc[b.id]), size=56, anchor="rm")
        if t >= finish:
            name, col = TEAMS[winner]
            txt(540, 880, f"{name} WINS!", size=160, fill=col)

    ranking = sorted(final.values(), reverse=True)
    return LabSim("race_to_100", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Four balls in a box of bumpers. Every hit is a point. First to 100 wins.",
                  winner=TEAMS[winner][0], info={"final": {TEAMS[k][0]: v for k, v in final.items()},
                                                  "margin": ranking[0] - ranking[1]})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if sim.info["margin"] > 10:
        return False, "not a close race"
    return True, "ok"
