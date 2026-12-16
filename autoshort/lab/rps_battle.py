"""Rock paper scissors battle: hand balls bounce around a box and play on contact.

Rock beats scissors, scissors beats paper, paper beats rock. The loser of a
contact is knocked out; two balls of the same hand just bounce. Items appear now
and then: a star makes a ball invincible for a few seconds (it knocks out any
other hand it touches), and "x2" splits a ball into two. The physics is plain
elastic billiards with no steering; the last hand left wins: "ROCK WINS!".
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, LabSim, draw_particles, lerp, particles_burst, rgb
from .physics import Ball, collide

ROCK, PAPER, SCISSORS = 0, 1, 2
NAMES = ("ROCK", "PAPER", "SCISSORS")
COLORS = ((255, 90, 80), (70, 150, 255), (255, 200, 50))
PER_KIND = 8
BR = 36.0
LEFT, RIGHT, TOP, BOTTOM = 70.0, 1010.0, 430.0, 1370.0
CX, CY = (LEFT + RIGHT) / 2, (TOP + BOTTOM) / 2
HALF, HALF_END = (RIGHT - LEFT) / 2, 250.0
SHRINK = (10.0, 30.0)
SUB = 4
SPEED = (260.0, 350.0)
TAIL = 3.0
ITEM_R = 32.0
STAR_TIME = 4.0
ITEM_LIFE = 7.0
HOOKS = ["WHICH HAND SURVIVES?", "ROCK, PAPER OR SCISSORS?", "PICK YOUR HAND"]
TITLES = ["Rock paper scissors battle - pick your hand", "Rock vs paper vs scissors - who wins?",
          "Last hand standing wins (comment your pick)", "Rock paper scissors, but physics"]


def beats(a: int, b: int) -> bool:
    return (a - b) % 3 == 1  # rock(0) > scissors(2), paper(1) > rock(0), scissors(2) > paper(1)


def _place(rng, n, cx, cy, spread, taken, r):
    pts = []
    while len(pts) < n:
        a, d = rng.uniform(0, TAU), spread * math.sqrt(rng.random())
        x, y = cx + d * math.cos(a), cy + d * math.sin(a)
        if not (LEFT + r < x < RIGHT - r and TOP + r < y < BOTTOM - r):
            continue
        if all(math.hypot(x - px, y - py) > 2 * r + 6 for px, py in taken + pts):
            pts.append((x, y))
    return pts


def half_size(t: float) -> float:
    """The box closes in over time, so the last few balls cannot avoid each other forever."""
    f = min(1.0, max(0.0, (t - SHRINK[0]) / (SHRINK[1] - SHRINK[0])))
    return HALF - (HALF - HALF_END) * f


def _walls(b: Ball, h: float = None) -> bool:
    h = HALF if h is None else h
    l, r, top, bot = CX - h, CX + h, CY - h, CY + h
    hit = False
    if b.x < l + b.r:
        b.x, hit = l + b.r, b.vx < 0
        b.vx = abs(b.vx)
    elif b.x > r - b.r:
        b.x, hit = r - b.r, b.vx > 0
        b.vx = -abs(b.vx)
    if b.y < top + b.r:
        b.y, hit = top + b.r, hit or b.vy < 0
        b.vy = abs(b.vy)
    elif b.y > bot - b.r:
        b.y, hit = bot - b.r, hit or b.vy > 0
        b.vy = -abs(b.vy)
    return hit


def simulate(seed: int, attempt: int = 0, max_t: float = 35.0):
    rng = random.Random(seed * 7919 + attempt + 4242)
    balls: list[Ball] = []
    kind: list[int] = []
    star_until: list[float] = []
    a0 = rng.uniform(0, TAU)
    order = [ROCK, PAPER, SCISSORS]
    rng.shuffle(order)
    taken = []
    for g, k in enumerate(order):
        a = a0 + TAU * g / 3
        pts = _place(rng, PER_KIND, CX + 270 * math.cos(a), CY + 270 * math.sin(a), 170, taken, BR)
        taken += pts
        for x, y in pts:
            va, sp = rng.uniform(0, TAU), rng.uniform(*SPEED)
            balls.append(Ball(x, y, sp * math.cos(va), sp * math.sin(va), BR, len(balls)))
            kind.append(k)
            star_until.append(-1.0)

    dt = 1 / (FPS * SUB)
    frames, counts, item_frames = [], [], []
    events, kills, splits, pickups = [], [], [], []
    items = []  # {kind, x, y, t0, t_end}
    next_item = rng.uniform(3.0, 5.0)
    finish = None
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append([(b.x, b.y, kind[i], True, star_until[i] > t) for i, b in enumerate(balls) if b.alive])
            c = [0, 0, 0]
            for i, b in enumerate(balls):
                if b.alive:
                    c[kind[i]] += 1
            counts.append(tuple(c))
            item_frames.append([(it["kind"], it["x"], it["y"], t - it["t0"]) for it in items
                                if it["t0"] <= t < it["t_end"]])
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        live = [i for i, b in enumerate(balls) if b.alive]
        h = half_size(t)
        for i in live:
            b = balls[i]
            b.x += b.vx * dt
            b.y += b.vy * dt
            if _walls(b, h):
                events.append({"t": t, "kind": "tick", "note": 2 + kind[i] * 2, "amp": 0.25})
        # contacts
        for p in range(len(live)):
            i = live[p]
            if not balls[i].alive:
                continue
            for q in range(p + 1, len(live)):
                j = live[q]
                a, b = balls[i], balls[j]
                if not b.alive or not a.alive:
                    continue
                if math.hypot(b.x - a.x, b.y - a.y) >= a.r + b.r:
                    continue
                si, sj = star_until[i] > t, star_until[j] > t
                if kind[i] == kind[j] or (si and sj) or finish is not None:
                    vn = collide(a, b)
                    if vn > 0:
                        events.append({"t": t, "kind": "hit", "note": rng.randint(6, 12), "amp": 0.45})
                    continue
                if si != sj:
                    win = i if si else j
                else:
                    win = i if beats(kind[i], kind[j]) else j
                lose = j if win == i else i
                balls[lose].alive = False
                kills.append({"t": t, "killer_kind": kind[win], "victim_kind": kind[lose],
                              "star": star_until[win] > t, "victim_star": star_until[lose] > t,
                              "x": balls[lose].x, "y": balls[lose].y})
                events.append({"t": t, "kind": "plop", "note": 4 + 3 * kind[win] + rng.randint(0, 2)})
        live = [i for i, b in enumerate(balls) if b.alive]
        if finish is None and len({kind[i] for i in live}) == 1:
            finish = t
            events.append({"t": t, "kind": "boom", "note": kind[live[0]]})
        # items
        if finish is None and t >= next_item:
            next_item = t + rng.uniform(3.0, 5.5)
            if sum(it["t_end"] > t for it in items) < 2:
                for _ in range(40):
                    x, y = CX + rng.uniform(-h + 70, h - 70), CY + rng.uniform(-h + 70, h - 70)
                    if all(math.hypot(x - balls[i].x, y - balls[i].y) > 140 for i in live):
                        items.append({"kind": "star" if rng.random() < 0.45 else "split", "x": x, "y": y,
                                      "t0": t, "t_end": t + ITEM_LIFE})
                        break
        for it in items:
            if not it["t0"] <= t < it["t_end"] or finish is not None:
                continue
            for i in live:
                b = balls[i]
                if math.hypot(b.x - it["x"], b.y - it["y"]) < b.r + ITEM_R * 0.8:
                    it["t_end"] = t
                    pickups.append({"t": t, "item": it["kind"], "kind": kind[i]})
                    if it["kind"] == "star":
                        star_until[i] = t + STAR_TIME
                        events.append({"t": t, "kind": "twang", "note": 7})
                    else:
                        sp = b.speed
                        ang = math.atan2(b.vy, b.vx)
                        nx, ny = -math.sin(ang), math.cos(ang)
                        x0, y0 = b.x, b.y
                        for s, bb in ((1, b), (-1, None)):
                            if bb is None:
                                bb = Ball(0, 0, 0, 0, BR, len(balls))
                                balls.append(bb)
                                kind.append(kind[i])
                                star_until.append(star_until[i])
                                splits.append({"t": t, "kind": kind[i]})
                            bb.x, bb.y = x0 + s * nx * (BR + 1), y0 + s * ny * (BR + 1)
                            a2 = ang + s * math.radians(25)
                            bb.vx, bb.vy = sp * math.cos(a2), sp * math.sin(a2)
                            _walls(bb, h)
                        events.append({"t": t, "kind": "boing", "note": 9})
                    break

    events.sort(key=lambda e: e["t"])
    prng = random.Random(seed)
    parts = []
    for k in kills:
        parts += particles_burst(prng, k["t"], k["x"], k["y"], COLORS[k["victim_kind"]], n=45,
                                 speed=(120, 520), life=(0.4, 0.8))
    winner_kind = [k for k in range(3) if counts[-1][k]][0]
    parts += particles_burst(prng, finish, CX, CY, COLORS[winner_kind], n=220, speed=(300, 1100), life=(1.0, 2.0))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    def draw(c, i):
        t = i / FPS
        h = half_size(t)
        c.rect(LEFT - 10, TOP - 10, RIGHT + 10, BOTTOM + 10, fill=(14, 14, 24), radius=26)
        c.rect(CX - h - 10, CY - h - 10, CX + h + 10, CY + h + 10, fill=(22, 22, 36),
               outline=(255, 80, 80) if t < finish and h < HALF else (70, 70, 100), width=6, radius=20)
        draw_particles(c, parts, t, bg=(22, 22, 36), gravity=0.0)
        for kd, x, y, age in item_frames[i]:
            pop = min(1.0, age / 0.25)
            if kd == "star":
                glow = 0.5 + 0.5 * math.sin(age * 8)
                c.circle(x, y, ITEM_R * 1.35 * pop, lerp((22, 22, 36), (120, 100, 30), glow))
                _star(c, x, y, ITEM_R * pop, age * 1.5, (255, 225, 60))
            else:
                c.circle(x, y, ITEM_R * 1.25 * pop, (40, 120, 130))
                c.circle(x, y, ITEM_R * pop, (70, 230, 230))
        for x, y, kd, _, star in frames[i]:
            if star:
                c.circle(x, y, BR + 10, rgb(t * 1.7), None)
                c.circle(x, y, BR + 4, rgb(t * 1.7 + 0.5))
            draw_hand_ball(c, x, y, BR, kd)
        if i < len(frames) and (finish is None or t < finish):
            for k in range(3):
                x = 270 + 270 * k
                if counts[i][k]:
                    draw_hand_ball(c, x, 1490, 58, k)
                else:
                    c.circle(x, 1490, 58, (50, 50, 60))

    def overlay(txt, i):
        t = i / FPS
        for kd, x, y, age in item_frames[i]:
            if kd == "split":
                txt(x, y + 2, "x2", size=int(34 * min(1.0, age / 0.25)) or 1, stroke=3)
        if t < finish:
            for k in range(3):
                x = 270 + 270 * k
                txt(x, 1590, NAMES[k], size=40, fill=COLORS[k] if counts[i][k] else (90, 90, 100), stroke=4)
                txt(x, 1665, str(counts[i][k]), size=80, fill=(255, 255, 255) if counts[i][k] else (90, 90, 100))
            for p in pickups:
                if 0 <= t - p["t"] < 1.0:
                    msg = "INVINCIBLE!" if p["item"] == "star" else "SPLIT!"
                    txt(540, 1770, f"{NAMES[p['kind']]} {msg}", size=56, fill=COLORS[p["kind"]])
        else:
            txt(540, 1560, f"{NAMES[winner_kind]} WINS!", size=140, fill=COLORS[winner_kind])

    info = {"kills": kills, "splits": splits, "pickups": pickups, "counts": counts, "frames": frames,
            "winner_kind": NAMES[winner_kind]}
    return LabSim("rps_battle", seed, attempt, len(frames), finish, events, draw, overlay, hook,
                  title + " #shorts",
                  "Rock beats scissors, scissors beats paper, paper beats rock. Stars make a ball invincible, "
                  "x2 splits it in two. Last hand standing wins.",
                  info=info, bg=lambda i: BG)


def _star(c, x, y, r, rot, color):
    pts = []
    for k in range(10):
        a = rot - math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    c.poly(pts, fill=color)


def _hand_parts(kd):
    """Silhouette pieces in units of the ball radius: ("rect", x0, y0, x1, y1, rad) or ("line", x0, y0, x1, y1, w),
    plus detail lines drawn on top in the outline colour."""
    if kd == ROCK:
        sil = [("rect", -0.46, -0.32, 0.46, 0.46, 0.26)]
        detail = [(-0.2, -0.32, -0.2, -0.02), (0.04, -0.32, 0.04, -0.02), (0.26, -0.32, 0.26, -0.04)]
        thumb = [("line", -0.36, 0.14, 0.12, 0.14, 0.2)]
    elif kd == PAPER:
        sil = [("rect", -0.34, -0.06, 0.32, 0.56, 0.22),
               ("line", -0.24, 0.0, -0.40, -0.52, 0.17), ("line", -0.04, -0.02, -0.06, -0.66, 0.17),
               ("line", 0.14, 0.0, 0.22, -0.58, 0.17), ("line", 0.26, 0.12, 0.46, -0.30, 0.15),
               ("line", -0.28, 0.36, -0.64, 0.06, 0.17)]
        detail, thumb = [], []
    else:
        sil = [("rect", -0.38, 0.0, 0.38, 0.60, 0.22),
               ("line", -0.12, 0.06, -0.38, -0.62, 0.17), ("line", 0.08, 0.06, 0.34, -0.62, 0.17)]
        detail = [(0.16, 0.0, 0.16, 0.24)]
        thumb = [("line", -0.30, 0.32, 0.10, 0.32, 0.18)]
    return sil, detail, thumb


def _draw_parts(c, x, y, r, parts, color, grow):
    for p in parts:
        if p[0] == "rect":
            _, x0, y0, x1, y1, rad = p
            c.rect(x + x0 * r - grow, y + y0 * r - grow, x + x1 * r + grow, y + y1 * r + grow, fill=color,
                   radius=rad * r + grow)
        else:
            _, x0, y0, x1, y1, w = p
            hw = w * r / 2 + grow
            c.line([(x + x0 * r, y + y0 * r), (x + x1 * r, y + y1 * r)], color, width=2 * hw)
            c.circle(x + x0 * r, y + y0 * r, hw, color)
            c.circle(x + x1 * r, y + y1 * r, hw, color)


def draw_hand_ball(c, x, y, r, kd):
    col = COLORS[kd]
    dark = tuple(int(v * 0.35) for v in col)
    c.circle(x, y, r, col)
    sil, detail, thumb = _hand_parts(kd)
    o = max(1.5, r * 0.07)
    _draw_parts(c, x, y, r, sil, dark, o)
    _draw_parts(c, x, y, r, sil, (255, 255, 255), 0)
    for x0, y0, x1, y1 in detail:
        c.line([(x + x0 * r, y + y0 * r), (x + x1 * r, y + y1 * r)], dark, width=o)
    _draw_parts(c, x, y, r, thumb, dark, o)
    _draw_parts(c, x, y, r, thumb, (255, 255, 255), 0)


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if sim.finish_t < 18.0:
        return False, "ends too fast"
    kt = [0.0] + [k["t"] for k in sim.info["kills"]]
    if max(b - a for a, b in zip(kt, kt[1:])) > 7.0:
        return False, "dull stretch"
    if not sim.info["pickups"]:
        return False, "no item picked up"
    # at least one lead change, so the result is not obvious from the start
    leader, changes = None, 0
    for c in sim.info["counts"][:: FPS // 2]:
        top = max(c)
        lead = [k for k in range(3) if c[k] == top]
        if len(lead) == 1 and lead[0] != leader:
            if leader is not None:
                changes += 1
            leader = lead[0]
    if changes < 1:
        return False, "no lead change"
    return True, "ok"
