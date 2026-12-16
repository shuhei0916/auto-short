"""Rock paper scissors battle: hand balls fired into a round arena play on contact.

Three launchers on the rim, one per hand, keep firing balls inward. Rock beats
scissors, scissors beats paper, paper beats rock: the loser of a contact is
knocked out, two balls of the same hand just bounce. Items appear now and then:
a star makes a ball invincible for a few seconds (it knocks out any other hand),
"x2" splits a ball into two. When a hand has no ball left on the field its
launcher breaks and that hand is out. The physics is plain elastic billiards
with no steering; the last hand left wins: "ROCK WINS!".
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, LabSim, draw_particles, lerp, particles_burst, rgb
from .physics import Ball, collide, inside_circle

ROCK, PAPER, SCISSORS = 0, 1, 2
NAMES = ("ROCK", "PAPER", "SCISSORS")
COLORS = ((255, 90, 80), (70, 150, 255), (255, 200, 50))
CX, CY, R = 540.0, 900.0, 450.0
BR = 30.0
LAUNCH_R = 46.0
SLOTS = (-math.pi / 2, math.pi / 6, 5 * math.pi / 6)  # top, lower right, lower left
FIRE_EVERY = (0.5, 0.8)
SPEED = (320.0, 420.0)
CAP = 14  # a launcher waits while its hand already has this many balls out
GRACE = 6.0  # nobody can be out in the first seconds
SUB = 4
MIN_FINISH = 20.0
FIRST_OUT = 10.0
TAIL = 3.0
ITEM_R = 30.0
STAR_TIME = 4.0
ITEM_LIFE = 7.0
FIELD = (22, 22, 36)
HOOKS = ["WHICH HAND SURVIVES?", "ROCK, PAPER OR SCISSORS?", "PICK YOUR HAND"]
TITLES = ["Rock paper scissors battle - pick your hand", "Rock vs paper vs scissors - who wins?",
          "Last hand standing wins (comment your pick)", "Rock paper scissors, but physics"]


def beats(a: int, b: int) -> bool:
    return (a - b) % 3 == 1  # rock(0) > scissors(2), paper(1) > rock(0), scissors(2) > paper(1)


def simulate(seed: int, attempt: int = 0, max_t: float = 35.0):
    rng = random.Random(seed * 7919 + attempt + 4242)
    slot = [0, 1, 2]
    rng.shuffle(slot)  # slot[kind] = rim position
    ports = [(CX + R * math.cos(SLOTS[slot[k]]), CY + R * math.sin(SLOTS[slot[k]]), SLOTS[slot[k]])
             for k in range(3)]
    balls: list[Ball] = []
    kind: list[int] = []
    star_until: list[float] = []
    next_fire = [rng.uniform(0.2, 0.8) for _ in range(3)]
    out_t = [None, None, None]

    dt = 1 / (FPS * SUB)
    frames, counts, item_frames = [], [], []
    events, kills, splits, pickups, launches, outs = [], [], [], [], [], []
    items = []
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
        # launchers
        if finish is None:
            for k in range(3):
                if out_t[k] is not None or t < next_fire[k]:
                    continue
                px, py, a = ports[k]
                sx, sy = CX + (R - BR - 2) * math.cos(a), CY + (R - BR - 2) * math.sin(a)
                n_k = sum(kind[i] == k for i in live)
                if n_k >= CAP or any(math.hypot(balls[i].x - sx, balls[i].y - sy) < 2 * BR + 2 for i in live):
                    next_fire[k] = t + 0.1
                    continue
                d = a + math.pi + rng.uniform(-0.45, 0.45)
                sp = rng.uniform(*SPEED)
                balls.append(Ball(sx, sy, sp * math.cos(d), sp * math.sin(d), BR, len(balls)))
                kind.append(k)
                star_until.append(-1.0)
                live.append(len(balls) - 1)
                launches.append({"t": t, "kind": k})
                events.append({"t": t, "kind": "shot", "note": k, "amp": 0.6})
                next_fire[k] = t + rng.uniform(*FIRE_EVERY)
        for i in live:
            b = balls[i]
            b.x += b.vx * dt
            b.y += b.vy * dt
            if inside_circle(b, R, cx=CX, cy=CY):
                events.append({"t": t, "kind": "tick", "note": 2 + kind[i] * 2, "amp": 0.25})
        # contacts
        for p in range(len(live)):
            i = live[p]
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
        if finish is None and t >= GRACE:
            for k in range(3):
                if out_t[k] is None and not any(kind[i] == k for i in live):
                    out_t[k] = t
                    outs.append({"t": t, "kind": k})
                    events.append({"t": t, "kind": "boom", "note": k})
            if sum(o is None for o in out_t) <= 1:
                if sum(o is None for o in out_t) == 0:
                    return None  # everyone out at once: no winner
                finish = t
        # items
        if finish is None and t >= next_item:
            next_item = t + rng.uniform(3.0, 5.5)
            if sum(it["t_end"] > t for it in items) < 2:
                for _ in range(40):
                    a, d = rng.uniform(0, TAU), (R - 110) * math.sqrt(rng.random())
                    x, y = CX + d * math.cos(a), CY + d * math.sin(a)
                    if all(math.hypot(x - balls[i].x, y - balls[i].y) > 120 for i in live):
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
                        for sgn, bb in ((1, b), (-1, None)):
                            if bb is None:
                                bb = Ball(0, 0, 0, 0, BR, len(balls))
                                balls.append(bb)
                                kind.append(kind[i])
                                star_until.append(star_until[i])
                                splits.append({"t": t, "kind": kind[i]})
                            bb.x, bb.y = x0 + sgn * nx * (BR + 1), y0 + sgn * ny * (BR + 1)
                            a2 = ang + sgn * math.radians(25)
                            bb.vx, bb.vy = sp * math.cos(a2), sp * math.sin(a2)
                            inside_circle(bb, R, cx=CX, cy=CY)
                        events.append({"t": t, "kind": "boing", "note": 9})
                    break

    events.sort(key=lambda e: e["t"])
    prng = random.Random(seed)
    parts = []
    for k in kills:
        parts += particles_burst(prng, k["t"], k["x"], k["y"], COLORS[k["victim_kind"]], n=40,
                                 speed=(120, 520), life=(0.4, 0.8))
    for o in outs:
        px, py, _ = ports[o["kind"]]
        parts += particles_burst(prng, o["t"], px, py, COLORS[o["kind"]], n=120, speed=(200, 900), life=(0.6, 1.2))
    winner_kind = [k for k in range(3) if out_t[k] is None][0]
    parts += particles_burst(prng, finish, CX, CY, COLORS[winner_kind], n=220, speed=(300, 1100), life=(1.0, 2.0))
    fire_t = [[l["t"] for l in launches if l["kind"] == k] for k in range(3)]
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    def draw(c, i):
        t = i / FPS
        c.circle(CX, CY, R + 10, (70, 70, 100))
        c.circle(CX, CY, R, FIELD)
        draw_particles(c, parts, t, bg=FIELD, gravity=0.0)
        for kd, x, y, age in item_frames[i]:
            pop = min(1.0, age / 0.25)
            if kd == "star":
                glow = 0.5 + 0.5 * math.sin(age * 8)
                c.circle(x, y, ITEM_R * 1.35 * pop, lerp(FIELD, (120, 100, 30), glow))
                _star(c, x, y, ITEM_R * pop, age * 1.5, (255, 225, 60))
            else:
                c.circle(x, y, ITEM_R * 1.25 * pop, (40, 120, 130))
                c.circle(x, y, ITEM_R * pop, (70, 230, 230))
        for x, y, kd, _, star in frames[i]:
            if star:
                c.circle(x, y, BR + 10, rgb(t * 1.7))
                c.circle(x, y, BR + 4, rgb(t * 1.7 + 0.5))
            draw_hand_ball(c, x, y, BR, kd)
        for k in range(3):  # launchers sit on the rim
            px, py, a = ports[k]
            if out_t[k] is not None and t >= out_t[k]:
                c.circle(px, py, LAUNCH_R, (55, 55, 65), outline=(90, 90, 100), width=4)
                d = LAUNCH_R * 0.45
                c.line([(px - d, py - d), (px + d, py + d)], (120, 120, 130), width=8)
                c.line([(px - d, py + d), (px + d, py - d)], (120, 120, 130), width=8)
                continue
            since = min([t - ft for ft in fire_t[k] if ft <= t] or [9.0])
            kick = max(0.0, 1 - since / 0.25)
            mx, my = px - math.cos(a) * 30 * kick, py - math.sin(a) * 30 * kick
            c.circle(px, py, LAUNCH_R + 8 + 10 * kick, lerp(FIELD, COLORS[k], 0.5))
            draw_hand_ball(c, mx, my, LAUNCH_R, k)
        if finish is None or t < finish:
            for k in range(3):
                x = 270 + 270 * k
                if out_t[k] is None or t < out_t[k]:
                    draw_hand_ball(c, x, 1490, 58, k)
                else:
                    c.circle(x, 1490, 58, (50, 50, 60))

    def overlay(txt, i):
        t = i / FPS
        for kd, x, y, age in item_frames[i]:
            if kd == "split":
                txt(x, y + 2, "x2", size=max(1, int(32 * min(1.0, age / 0.25))), stroke=3)
        if t < finish:
            for k in range(3):
                x = 270 + 270 * k
                gone = out_t[k] is not None and t >= out_t[k]
                txt(x, 1590, NAMES[k], size=40, fill=(90, 90, 100) if gone else COLORS[k], stroke=4)
                txt(x, 1665, "OUT" if gone else str(counts[i][k]), size=80,
                    fill=(90, 90, 100) if gone else (255, 255, 255))
            msgs = [(p["t"], p["kind"], "INVINCIBLE!" if p["item"] == "star" else "SPLIT!") for p in pickups]
            msgs += [(o["t"], o["kind"], "IS OUT!") for o in outs]
            for mt, mk, msg in sorted(msgs):
                if 0 <= t - mt < 1.0:
                    txt(540, 1770, f"{NAMES[mk]} {msg}", size=56, fill=COLORS[mk])
        else:
            txt(540, 1560, f"{NAMES[winner_kind]} WINS!", size=140, fill=COLORS[winner_kind])

    info = {"kills": kills, "splits": splits, "pickups": pickups, "counts": counts, "frames": frames,
            "launches": launches, "outs": outs, "winner_kind": NAMES[winner_kind]}
    return LabSim("rps_battle", seed, attempt, len(frames), finish, events, draw, overlay, hook,
                  title + " #shorts",
                  "Three launchers keep firing rock, paper and scissors balls. Rock beats scissors, scissors beats "
                  "paper, paper beats rock. Stars make a ball invincible, x2 splits it in two. A hand with no balls "
                  "left is out. Last hand standing wins.",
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
    if sim.finish_t < MIN_FINISH:
        return False, "ends too fast"
    if sim.info["outs"][0]["t"] < FIRST_OUT:
        return False, "first hand out too early"
    kt = [0.0] + [k["t"] for k in sim.info["kills"]]
    if max(b - a for a, b in zip(kt, kt[1:])) > 5.0:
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
