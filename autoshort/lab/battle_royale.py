"""Battle royale: six balls with health bars in a shrinking arena.

Every collision costs health; the harder hitter loses less. Knocked-out balls
burst. The arena keeps shrinking, so the fight always ends: "<COLOUR> WINS!".
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import FPS, TAU, TEAMS, LabSim, draw_particles, lerp, particles_burst
from .physics import Ball, collide, inside_circle

CX, CY = 540.0, 930.0
R0, R1 = 460.0, 190.0
SUB = 8
TAIL = 2.6
HP = 100.0
HOOKS = ["LAST ONE STANDING WINS", "PICK YOUR FIGHTER", "WHO SURVIVES THE ARENA?"]
TITLES = ["Battle royale - pick your fighter", "6 balls, 1 survivor - who wins?",
          "Last ball standing wins (comment your colour)"]


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 88_000)
    rng = random.Random(seed * 7919 + attempt + 88)
    n = 6
    ids = style.sample(range(len(TEAMS)), n)
    shrink_t = style.uniform(24.0, 28.0)
    balls, hp = [], {}
    for k in range(n):
        a = TAU * k / n
        va = rng.uniform(0, TAU)
        b = Ball(260 * math.cos(a), 260 * math.sin(a), 0.0, 0.0, 34.0, ids[k])
        b.vx, b.vy = 520 * math.cos(va), 520 * math.sin(va)
        balls.append(b)
        hp[ids[k]] = HP
    dt = 1 / (FPS * SUB)
    frames, events, ko = [], [], {}
    hits = []  # (t, victim id, damage, x, y)
    finish = winner = None
    step, t = 0, 0.0
    while True:
        R = R0 - (R0 - R1) * min(1.0, t / shrink_t)
        if step % SUB == 0:
            frames.append(([(b.x, b.y, b.alive, hp[b.id]) for b in balls], R))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        live = [b for b in balls if b.alive]
        base = 520 + 14 * t
        for b in live:
            b.x += b.vx * dt
            b.y += b.vy * dt
            if inside_circle(b, R, min_inward=200):
                events.append({"t": t, "kind": "tick", "note": 2, "amp": 0.4})
        if finish is not None:
            continue
        for i in range(len(live)):
            for j in range(i + 1, len(live)):
                a, b = live[i], live[j]
                # attack strength: how fast each was moving toward the other before impact
                dx, dy = b.x - a.x, b.y - a.y
                d = math.hypot(dx, dy) or 1
                pa = (a.vx * dx + a.vy * dy) / d
                pb = -(b.vx * dx + b.vy * dy) / d
                vn = collide(a, b)
                if vn <= 0:
                    continue
                for victim, atk, other in ((a, pb, pa), (b, pa, pb)):
                    dmg = 1.5 + max(0.0, atk) * 0.01 + rng.uniform(0, 2.5)
                    if atk < other:
                        dmg *= 0.55
                    hp[victim.id] = max(0.0, hp[victim.id] - dmg)
                    hits.append((t, victim.id, dmg, victim.x, victim.y))
                events.append({"t": t, "kind": "hit", "note": rng.randint(4, 12)})
                for bb in (a, b):
                    bb.set_speed(base * rng.uniform(0.9, 1.1))
                    if hp[bb.id] <= 0 and bb.alive:
                        bb.alive = False
                        ko[bb.id] = t
                        events.append({"t": t, "kind": "boom", "note": bb.id, "x": bb.x, "y": bb.y, "who": bb.id})
        live = [b for b in balls if b.alive]
        if len(live) == 1:
            finish, winner = t, live[0].id
        elif not live:
            return None
        for b in live:
            if b.speed < base * 0.8:
                b.set_speed(base)
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    prng = random.Random(seed)
    parts = []
    for e in events:
        if e["kind"] == "boom":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], TEAMS[e["who"]][1], n=90,
                                     speed=(200, 800))
    parts += particles_burst(prng, finish, CX, CY, TEAMS[winner][1], n=200, speed=(300, 1100), life=(1.0, 2.0))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    def draw(c, i):
        t = i / FPS
        balls_f, R = frames[i]
        c.circle(CX, CY, R0, fill=(16, 16, 26))
        c.circle(CX, CY, R, fill=(24, 24, 40), outline=(255, 80, 80) if t < finish else (235, 235, 245), width=8)
        draw_particles(c, parts, t)
        for (x, y, alive, h), b in zip(balls_f, balls):
            if not alive:
                continue
            col = TEAMS[b.id][1]
            c.ball(CX + x, CY + y, b.r, col)
            # health bar
            bw = 70
            c.rect(CX + x - bw / 2, CY + y - b.r - 22, CX + x + bw / 2, CY + y - b.r - 12, fill=(40, 40, 50))
            c.rect(CX + x - bw / 2, CY + y - b.r - 22, CX + x - bw / 2 + bw * h / HP, CY + y - b.r - 12,
                   fill=lerp((255, 60, 60), (80, 230, 110), h / HP))

    def overlay(txt, i):
        t = i / FPS
        balls_f, _ = frames[i]
        for (x, y, alive, h), b in zip(balls_f, balls):
            if alive:
                txt(CX + x, CY + y + 2, str(math.ceil(h)), size=30, stroke=3)
        if t < finish:
            txt.counter("FIGHTERS LEFT", str(sum(a for _, _, a, _ in balls_f)))
            for k, kt in ko.items():
                if 0 <= t - kt < 1.2:
                    txt(540, 1760, f"{TEAMS[k][0]} IS OUT", size=60, fill=TEAMS[k][1])
        else:
            name, col = TEAMS[winner]
            txt(540, 1560, f"{name} WINS!", size=150, fill=col)

    return LabSim("battle_royale", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Six balls with health bars in a shrinking arena. Every hit hurts. Last one standing wins.",
                  winner=TEAMS[winner][0], info={"ko_order": sorted(ko, key=ko.get)})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    kos = sorted(e["t"] for e in sim.events if e["kind"] == "boom")
    if kos[0] < 5.0:
        return False, "first knockout too early"
    if max(b - a for a, b in zip(kos, kos[1:])) > 9.0:
        return False, "dull stretch"
    return True, "ok"
