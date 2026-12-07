"""Merge drop: neon orbs drop into a jar; two equal orbs touching merge into the next size.

A drop-and-merge puzzle that plays itself. Orbs carry doubling numbers
(2, 4, 8 ... 256) and grow with each merge. The biggest orb on the board gets a
pulsing halo so there is always one thing to watch. The run ends the moment the
giant 256 orb forms: every other orb bursts into sparks and the giant one stays.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, WHITE, LabSim, draw_particles, lerp, particles_burst, rgb

X0, X1 = 105.0, 975.0  # jar inner walls
TOP, FLOOR = 600.0, 1440.0  # jar rim (danger line) and floor
RAIL = 470.0  # where the next orb hangs before it drops
TOP_TIER = 7  # 2 ** (7 + 1) = 256
R_BASE, R_GROW = 36.0, 1.3
SUB, ITER = 8, 2
G = 2600.0
TAIL = 3.0
GROW_T = 0.2  # a merged orb grows to full size over this time
HOOKS = ["CAN IT MAKE THE 256 ORB?", "2 + 2 ... ALL THE WAY TO 256", "MERGE UNTIL IT'S GIANT"]
TITLES = ["Merging orbs all the way to 256", "Every match merges - can it reach the giant orb?",
          "Drop, merge, repeat... until 256"]


def radius(tier: int) -> float:
    return R_BASE * R_GROW ** tier


def value(tier: int) -> int:
    return 2 ** (tier + 1)


def tier_color(hue0: float, tier: int):
    return rgb(hue0 + 0.11 * tier, 0.78)


class Orb:
    __slots__ = ("x", "y", "px", "py", "tier", "born", "id", "landed", "t0", "over")

    def __init__(self, x, y, tier, born, id, vx=0.0, vy=0.0):
        self.x, self.y, self.tier, self.born, self.id = x, y, tier, born, id
        self.px, self.py = x - vx, y - vy
        self.landed = False
        self.t0 = born
        self.over = 0

    def r(self, t: float) -> float:
        full = radius(self.tier)
        if self.tier == 0:
            return full
        f = min(1.0, (t - self.born) / GROW_T)
        return radius(self.tier - 1) + (full - radius(self.tier - 1)) * f


def first_hit(orbs, x: float, r: float, t: float):
    """The orb a drop of radius r at column x would land on first (None: the floor)."""
    best, best_y = None, FLOOR - r
    for o in orbs:
        dx = abs(o.x - x)
        rr = r + o.r(t)
        if dx < rr:
            cy = o.y - math.sqrt(rr * rr - dx * dx)
            if cy < best_y:
                best, best_y = o, cy
    return best


def simulate(seed: int, attempt: int = 0, max_t: float = 34.0):
    style = random.Random(seed + 160_000)
    rng = random.Random(seed * 7919 + attempt + 160)
    hue0 = style.random()
    aim = style.uniform(0.82, 0.92)  # how often the dropper goes for a match
    gap = style.uniform(0.45, 0.55)  # seconds between drops

    dt = 1 / (FPS * SUB)
    orbs: list[Orb] = []
    next_id = 0
    drops, merges, events = [], [], []
    frames, info_frames, hang = [], [], []
    finish = None
    final_pieces = None
    pops: list[tuple[float, float, float, int]] = []  # t, x, y, tier of orbs burst at the end
    giant = None

    hold_tier = rng.choice((0, 0, 1, 1, 2))
    hold_x = 540.0
    target_x = 540.0
    last_drop = -1.0
    plan_t = 0.0
    step, t = 0, 0.0

    def plan(t):
        nonlocal hold_tier, target_x
        exposed = []
        for o in orbs:
            if o.tier <= 3 and t - o.born > 0.2:
                if first_hit(orbs, o.x, radius(o.tier), t) is o:
                    exposed.append(o)
        if exposed and rng.random() < aim:
            o = rng.choice(exposed)
            hold_tier = o.tier
            target_x = o.x + rng.uniform(-6, 6)
        else:
            hold_tier = rng.choices((0, 1, 2, 3), (3, 3, 2, 2))[0]
            target_x = rng.uniform(X0 + radius(hold_tier), X1 - radius(hold_tier))
        r = radius(hold_tier)
        target_x = min(X1 - r, max(X0 + r, target_x))

    while True:
        if step % SUB == 0:
            frames.append([(o.x, o.y, o.r(t), o.tier, o.born, o.id) for o in orbs])
            info_frames.append([(o.x, o.y, o.r(t), o.tier) for o in orbs])
            hang.append((hold_x, hold_tier) if finish is None else None)
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
            if finish is None:
                # the dropper glides to its target, then lets go
                hold_x += (target_x - hold_x) * 0.16
                if t - last_drop >= gap and abs(hold_x - target_x) < 3 and t >= plan_t + 0.25:
                    orbs.append(Orb(hold_x, RAIL, hold_tier, -1.0, next_id, vy=300 * dt))
                    orbs[-1].t0 = t
                    next_id += 1
                    drops.append(hold_tier)
                    last_drop = t
                    plan_t = t
                    plan(t)
                for o in orbs:  # resting above the rim for a full second: the jar overflowed
                    o.over = o.over + 1 if o.landed and t - o.t0 > 1.0 and o.y - o.r(t) < TOP - 4 else 0
                    if o.over > FPS:
                        return None  # the jar overflowed
            else:
                # the shock wave from the giant orb pops everything else
                for o in list(orbs):
                    if o is not giant and math.hypot(o.x - giant.x, o.y - giant.y) < (t - finish) * 1500 + 200:
                        orbs.remove(o)
                        pops.append((t, o.x, o.y, o.tier))
                        if len(pops) % 2 == 1:
                            events.append({"t": t, "kind": "tick", "note": 14 - o.tier})
        t += dt
        step += 1
        # Verlet integration with gravity
        for o in orbs:
            vx = (o.x - o.px) * 0.998
            vy = (o.y - o.py) * 0.998
            sp = math.hypot(vx, vy)
            if sp > 2400 * dt:
                vx, vy = vx * 2400 * dt / sp, vy * 2400 * dt / sp
            o.px, o.py = o.x, o.y
            o.x += vx
            o.y += vy + G * dt * dt
        for _ in range(ITER):
            n = len(orbs)
            for a in range(n):
                A = orbs[a]
                ra = A.r(t)
                for b in range(a + 1, n):
                    B = orbs[b]
                    rb = B.r(t)
                    dx = B.x - A.x
                    rr = ra + rb
                    if dx >= rr or -dx >= rr:
                        continue
                    dy = B.y - A.y
                    d2 = dx * dx + dy * dy
                    if d2 >= rr * rr or d2 == 0:
                        continue
                    d = math.sqrt(d2)
                    push = (rr - d) / d
                    ma, mb = ra * ra, rb * rb
                    fa, fb = mb / (ma + mb), ma / (ma + mb)
                    A.x -= dx * push * fa
                    A.y -= dy * push * fa
                    B.x += dx * push * fb
                    B.y += dy * push * fb
                    if not A.landed or not B.landed:
                        if not A.landed and A.born < 0:
                            A.landed = True
                            events.append({"t": t, "kind": "tick", "note": 2 + A.tier})
                        if not B.landed and B.born < 0:
                            B.landed = True
                            events.append({"t": t, "kind": "tick", "note": 2 + B.tier})
                        A.landed = B.landed = True
            for o in orbs:
                r = o.r(t)
                if o.x < X0 + r:
                    o.x = X0 + r
                elif o.x > X1 - r:
                    o.x = X1 - r
                if o.y > FLOOR - r:
                    o.y = FLOOR - r
                    o.px += (o.x - o.px) * 0.05  # floor friction
                    if not o.landed:
                        o.landed = True
                        events.append({"t": t, "kind": "tick", "note": 2 + o.tier})
        if finish is not None:
            continue
        # merges: two equal orbs that touch become one of the next size
        merged = True
        while merged:
            merged = False
            for a in range(len(orbs)):
                A = orbs[a]
                for b in range(a + 1, len(orbs)):
                    B = orbs[b]
                    if A.tier != B.tier or A.tier >= TOP_TIER:
                        continue
                    if math.hypot(B.x - A.x, B.y - A.y) > A.r(t) + B.r(t) + 1.0:
                        continue
                    x = (A.x + B.x) / 2
                    y = (A.y + B.y) / 2
                    vx = ((A.x - A.px) + (B.x - B.px)) / 2
                    vy = ((A.y - A.py) + (B.y - B.py)) / 2
                    new = Orb(x, y, A.tier + 1, t, next_id, vx * 0.5, vy * 0.5)
                    new.landed = True
                    next_id += 1
                    orbs.remove(B)
                    orbs.remove(A)
                    orbs.append(new)
                    merges.append({"t": t, "tier": A.tier, "into": new.tier, "x": x, "y": y})
                    if new.tier == TOP_TIER:
                        finish = t
                        giant = new
                        final_pieces = [{"tier": o.tier, "x": o.x, "y": o.y} for o in orbs]
                        events.append({"t": t, "kind": "boom", "note": 0, "x": x, "y": y})
                    else:
                        events.append({"t": t, "kind": "hit", "note": 3 + 2 * new.tier, "amp": 0.8 + 0.05 * new.tier})
                    merged = finish is None
                    break
                if merged or finish is not None:
                    break

    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    cols = [tier_color(hue0, k) for k in range(TOP_TIER + 1)]
    prng = random.Random(seed)
    parts = []
    for m in merges:
        if m["into"] < TOP_TIER:
            parts += particles_burst(prng, m["t"], m["x"], m["y"], cols[m["into"]], n=10 + 4 * m["into"],
                                     speed=(120, 420 + 40 * m["into"]), life=(0.3, 0.7), size=(3, 6))
    for (pt, x, y, k) in pops:
        parts += particles_burst(prng, pt, x, y, cols[k], n=24, speed=(200, 800), life=(0.5, 1.1), size=(3, 7))
    gm = merges[-1]
    parts += particles_burst(prng, finish, gm["x"], gm["y"], WHITE, n=200, speed=(300, 1400), life=(0.8, 1.8))
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    biggest = []
    best = 0
    mi = 0
    for i in range(nf):
        while mi < len(merges) and merges[mi]["t"] <= i / FPS:
            best = max(best, merges[mi]["into"])
            mi += 1
        biggest.append(max([best] + [p[3] for p in frames[i]]))

    def orb(c, x, y, r, k, glow=0.0):
        col = cols[k]
        for gr, f in ((r + 16 + 30 * glow, 0.10 + 0.12 * glow), (r + 9 + 14 * glow, 0.2 + 0.15 * glow),
                      (r + 4, 0.38)):
            c.circle(x, y, gr, outline=lerp(BG, col, f), width=5)
        c.circle(x, y, r, fill=lerp(BG, col, 0.2), outline=col, width=7)
        c.circle(x, y, r * 0.78, outline=lerp(col, WHITE, 0.45), width=2)
        c.circle(x - r * 0.35, y - r * 0.38, r * 0.14, fill=lerp(col, WHITE, 0.6))

    def draw(c, i):
        t = i / FPS
        # the jar: neon walls with a soft glow and a dashed rim line
        jar = (255, 255, 255)
        for w, f in ((26, 0.12), (14, 0.3), (5, 1.0)):
            col = lerp(BG, lerp(cols[biggest[i]], jar, 0.5), f)
            c.line([(X0 - 8, TOP - 40), (X0 - 8, FLOOR + 8), (X1 + 8, FLOOR + 8), (X1 + 8, TOP - 40)], col, w)
        for xx in range(int(X0) + 10, int(X1) - 10, 44):
            c.line([(xx, TOP), (xx + 22, TOP)], lerp(BG, (255, 80, 90), 0.35), 3)
        h = hang[i]
        if h is not None:
            hx, ht = h
            r = radius(ht)
            for yy in range(int(RAIL + r + 14), int(FLOOR), 36):
                c.line([(hx, yy), (hx, yy + 14)], lerp(BG, cols[ht], 0.3), 3)
            orb(c, hx, RAIL, r, ht)
        big = biggest[i]
        for (x, y, r, k, born, _id) in frames[i]:
            pop = 1.0
            if born >= 0 and t - born < 0.25:
                pop = 1 + 0.25 * math.sin(math.pi * (t - born) / 0.25)
            glow = 0.0
            if k == big:
                glow = 0.5 + 0.5 * math.sin(t * 7)
                if finish is not None and t >= finish:
                    glow = 1.0
            orb(c, x, y, r * pop, k, glow)
        if finish is not None and finish <= t < finish + 0.25:
            f = 1 - (t - finish) / 0.25
            gx, gy = gm["x"], gm["y"]
            c.circle(gx, gy, radius(TOP_TIER) + 400 * (1 - f), outline=lerp(BG, WHITE, f), width=12)
        draw_particles(c, parts, t)

    def overlay(txt, i):
        t = i / FPS
        h = hang[i]
        if h is not None:
            txt(h[0], RAIL, str(value(h[1])), size=int(radius(h[1]) * 0.9), stroke=4)
        for (x, y, r, k, born, _id) in frames[i]:
            pop = 1 + 0.25 * math.sin(math.pi * (t - born) / 0.25) if born >= 0 and t - born < 0.25 else 1.0
            txt(x, y, str(value(k)), size=int(r * pop * (0.9 if k < 6 else 0.75)), stroke=max(3, int(r / 12)))
        if finish is not None and t >= finish:
            txt(540, 1590, "MAX!", size=160, fill=cols[TOP_TIER])
        else:
            k = biggest[i]
            txt(540, 1530, "BIGGEST", size=50, fill=(200, 200, 210))
            txt(540, 1630, f"{value(k)} / {value(TOP_TIER)}", size=120, fill=cols[k])

    return LabSim("merge_drop", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Equal orbs merge into the next size: 2, 4, 8 ... all the way to the giant 256 orb.",
                  info={"drops": drops, "merges": merges, "final_pieces": final_pieces, "top_tier": TOP_TIER,
                        "jar": (X0, X1, FLOOR), "frames": info_frames})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    ts = [m["t"] for m in sim.info["merges"]]
    if not ts or ts[0] > 5.0:
        return False, "first merge too late"
    if max(b - a for a, b in zip([0.0] + ts, ts)) > 4.0:
        return False, "dull stretch"
    return True, "ok"
