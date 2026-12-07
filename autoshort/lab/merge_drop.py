"""Merge drop: numbered balls fall into a round flask; two equal balls touching merge.

A drop-and-merge puzzle that plays itself, drawn in the house style (solid ring,
solid balls with a white core, grey label + big coloured counter). Random 4, 8
and 16 balls drop through the flask's neck; equal balls merge into the next
number (2x) and grow. The biggest ball pulses so there is one thing to watch.
It ends the moment the giant 256 ball forms: every other ball bursts.
"""
from __future__ import annotations

import bisect
import math
import random

from . import length_ok
from .base import BG, FPS, GREY, TAU, WHITE, LabSim, draw_particles, lerp, particles_burst, rgb

CX, CY, R_FLASK = 540.0, 950.0, 455.0  # the round body of the flask
NECK = 108.0  # half width of the neck
NECK_TOP = 395.0
RAIL = 440.0  # where the next ball hangs before it drops
DROP_TIERS = (1, 2, 3)  # 4, 8, 16
TOP_TIER = 7  # 2 ** (7 + 1) = 256
R_BASE, R_GROW = 36.0, 1.3
SUB, ITER = 8, 2
G = 2600.0
TAIL = 3.6
FILL_START, FILL_DUR = 0.3, 0.75  # after the 256 forms it swells to fill the flask
GROW_T = 0.2  # a merged orb grows to full size over this time
HOOKS = ["CAN IT MAKE 256?", "4 + 4 ... ALL THE WAY TO 256", "MERGE UNTIL IT'S GIANT"]
TITLES = ["Merging balls all the way to 256", "Every match merges - can it reach the giant 256?",
          "Drop, merge, repeat... until 256"]


def radius(tier: int) -> float:
    return R_BASE * R_GROW ** tier


def value(tier: int) -> int:
    return 2 ** (tier + 1)


def tier_color(hue0: float, tier: int):
    return rgb(hue0 + 0.11 * tier, 0.75)


class Orb:
    __slots__ = ("x", "y", "px", "py", "tier", "born", "id", "landed", "t0", "over", "wob")

    def __init__(self, x, y, tier, born, id, vx=0.0, vy=0.0):
        self.x, self.y, self.tier, self.born, self.id = x, y, tier, born, id
        self.px, self.py = x - vx, y - vy
        self.landed = False
        self.t0 = born
        self.over = 0
        self.wob = None  # (start, axis angle, amount) of the jelly wobble

    def r(self, t: float) -> float:
        full = radius(self.tier)
        if self.tier == 0:
            return full
        f = min(1.0, (t - self.born) / GROW_T)
        return radius(self.tier - 1) + (full - radius(self.tier - 1)) * f


def first_hit(orbs, x: float, r: float, t: float):
    """The orb a drop of radius r at column x would land on first (None: the floor)."""
    best, best_y = None, CY + math.sqrt(max(0.0, (R_FLASK - r) ** 2 - (x - CX) ** 2))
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

    hold_tier = rng.choice(DROP_TIERS[:2])
    hold_x = CX
    target_x = CX
    last_drop = -1.0
    plan_t = 0.0
    step, t = 0, 0.0

    def plan(t):
        nonlocal hold_tier, target_x
        # a random spot in the neck; usually the ball's number matches what it will land on
        hold_tier = rng.choices(DROP_TIERS, (4, 3, 2))[0]
        target_x = CX + rng.uniform(-1, 1) * (NECK - radius(hold_tier) - 2)
        below = first_hit(orbs, target_x, radius(hold_tier), t)
        if below is not None and below.tier in DROP_TIERS and rng.random() < aim:
            hold_tier = below.tier
        r = radius(hold_tier)
        target_x = min(CX + NECK - r - 2, max(CX - NECK + r + 2, target_x))

    while True:
        if step % SUB == 0:
            frames.append([(o.x, o.y, o.r(t), o.tier, o.born, o.id, o.wob) for o in orbs])
            info_frames.append([(o.x, o.y, o.r(t), o.tier) for o in orbs])
            hang.append((hold_x, hold_tier) if finish is None else None)
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
            if finish is None:
                # the dropper glides to its target, then lets go
                hold_x += (target_x - hold_x) * 0.2
                if t - last_drop >= gap and abs(hold_x - target_x) < 2 and t >= plan_t + 0.25:
                    orbs.append(Orb(hold_x, RAIL, hold_tier, -1.0, next_id, vy=300 * dt))
                    orbs[-1].t0 = t
                    next_id += 1
                    drops.append(hold_tier)
                    last_drop = t
                    plan_t = t
                    plan(t)
                for o in orbs:  # stuck in the neck for a full second: the flask is full
                    o.over = o.over + 1 if o.landed and t - o.t0 > 1.0 and o.y < CY - R_FLASK + o.r(t) - 2 else 0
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
                            A.wob = (t, math.atan2(dy, dx) + math.pi / 2, 0.16)
                            events.append({"t": t, "kind": "tick", "note": 2 + A.tier})
                        if not B.landed and B.born < 0:
                            B.landed = True
                            B.wob = (t, math.atan2(dy, dx) + math.pi / 2, 0.16)
                            events.append({"t": t, "kind": "tick", "note": 2 + B.tier})
                        A.landed = B.landed = True
            for o in orbs:
                r = o.r(t)
                if o.y < CY - (R_FLASK - r) and r < NECK:  # in the neck: straight walls
                    o.x = min(CX + NECK - r, max(CX - NECK + r, o.x))
                    continue
                dx, dy = o.x - CX, o.y - CY
                d = math.hypot(dx, dy)
                if d > R_FLASK - r:
                    k = (R_FLASK - r) / d
                    o.x, o.y = CX + dx * k, CY + dy * k
                    o.px += (o.x - o.px) * 0.04  # wall friction
                    o.py += (o.y - o.py) * 0.04
                    if not o.landed:
                        o.landed = True
                        o.wob = (t, math.atan2(dy, dx) + math.pi / 2, 0.16)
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
                    new.wob = (t, math.atan2(B.y - A.y, B.x - A.x), 0.34)  # starts squeezed along the pair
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
                        events.append({"t": t, "kind": "hit", "note": 3 + 2 * new.tier, "amp": 0.7 + 0.05 * new.tier})
                        events.append({"t": t, "kind": "plop", "note": 3 + 2 * new.tier, "amp": 0.8})
                    merged = finish is None
                    break
                if merged or finish is not None:
                    break

    fill_t = finish + FILL_START + FILL_DUR
    events.append({"t": fill_t, "kind": "boing", "note": 0, "amp": 1.0})
    events.append({"t": fill_t, "kind": "plop", "note": 0, "amp": 1.0})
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

    merge_ts = [m["t"] for m in merges]
    gm_id = giant.id
    neck_y = CY - math.sqrt(R_FLASK ** 2 - NECK ** 2)

    def bg(i):
        t = i / FPS
        j = bisect.bisect_right(merge_ts, t) - 1
        if t >= fill_t and t - fill_t < 0.2:
            return lerp(BG, cols[TOP_TIER], 0.25 * (1 - (t - fill_t) / 0.2))
        if j >= 0 and t - merge_ts[j] < 0.15:  # brief flash on a merge, like a ring break
            return lerp(BG, cols[merges[j]["into"]], 0.18 * (1 - (t - merge_ts[j]) / 0.15))
        return BG

    R_FULL = R_FLASK - 3

    def jelly(wob, t):
        """Squash-and-stretch factor along the wobble axis (1 = round)."""
        if wob is None:
            return 1.0, 0.0
        a = t - wob[0]
        if a < 0 or a > 1.0:
            return 1.0, wob[1]
        return 1 + wob[2] * math.exp(-5.5 * a) * math.cos(TAU * 4.2 * a), wob[1]

    def giant_view(x, y, r, wob, t):
        """After the finish the 256 ball glides to the middle and swells until it fills the flask."""
        a = (t - finish - FILL_START) / FILL_DUR
        if a <= 0:
            return x, y, r, wob
        f = min(1.0, a)
        f = 1 - (1 - f) ** 3
        if a >= 1:
            wob = (fill_t, 0.0, 0.05)  # a last jiggle as it touches the glass all round
        return x + (CX - x) * f, y + (CY - y) * f, r + (R_FULL - r) * f, wob

    def view(item, t):
        x, y, r, k, born, oid, wob = item
        if finish is not None and oid == gm_id and t >= finish:
            return giant_view(x, y, r, wob, t)
        return x, y, r, wob

    def ellipse(c, x, y, r, sx, ang, fill):
        if abs(sx - 1) < 0.005:
            c.circle(x, y, r, fill)
            return
        ca, sa = math.cos(ang), math.sin(ang)
        n = max(24, int(r / 3))
        pts = []
        for j in range(n):
            th = TAU * j / n
            u, v = r * sx * math.cos(th), r / sx * math.sin(th)
            pts.append((x + u * ca - v * sa, y + u * sa + v * ca))
        c.poly(pts, fill=fill)

    def ball(c, x, y, r, k, pulse=0.0, wob=None, t=0.0):
        sx, ang = jelly(wob, t)
        if pulse and abs(sx - 1) < 0.03:
            c.circle(x, y, r + 10 + 12 * pulse, outline=lerp(BG, cols[k], 0.35 + 0.4 * pulse), width=5)
        ellipse(c, x, y, r, sx, ang, cols[k])
        ellipse(c, x, y, max(r * 0.72, r - 14), sx, ang, WHITE)

    def draw(c, i):
        t = i / FPS
        ring = cols[biggest[i]]
        if t >= fill_t:  # the glass flashes white when the giant ball touches it all round
            ring = lerp(WHITE, ring, min(1.0, (t - fill_t) / 0.5))
        draw_particles(c, parts, t)  # under the balls, so sparks never dirty a ball's white core
        h = hang[i]
        if h is not None:
            ball(c, h[0], RAIL, radius(h[1]), h[1])
        big = biggest[i]
        for item in frames[i]:
            k = item[3]
            x, y, r, wob = view(item, t)
            pulse = 0.0
            if k == big and k >= 3 and (finish is None or t < finish + FILL_START):
                pulse = 1.0 if finish is not None and t >= finish else 0.5 + 0.5 * math.sin(t * 7)
            ball(c, x, y, r, k, pulse, wob, t)
        if finish is not None and finish <= t < finish + 0.3:
            f = 1 - (t - finish) / 0.3
            c.circle(gm["x"], gm["y"], radius(TOP_TIER) + 500 * (1 - f), outline=lerp(BG, WHITE, f), width=12)
        w = 14  # the glass goes on top: the final jiggle squashes against it
        gap = math.degrees(math.asin(NECK / R_FLASK))
        c.arc(CX, CY, R_FLASK + w / 2, -90 + gap, 270 - gap, ring, w)
        for sx in (-1, 1):
            c.line([(CX + sx * (NECK + w / 2), neck_y + 4), (CX + sx * (NECK + w / 2), NECK_TOP)], ring, w)

    def label(txt, x, y, r, k):
        core = max(r * 0.72, r - 14)
        s = str(value(k))
        txt(x, y, s, size=int(core * (1.5 if len(s) == 1 else 1.15 if len(s) == 2 else 0.85)), fill=cols[k],
            stroke=0, max_w=0)

    def overlay(txt, i):
        t = i / FPS
        h = hang[i]
        if h is not None:
            label(txt, h[0], RAIL, radius(h[1]), h[1])
        for item in frames[i]:
            x, y, r, _wob = view(item, t)
            label(txt, x, y, r, item[3])
        if finish is not None and t >= finish:
            txt(540, 1500, "MADE IT!", size=54, fill=GREY)
            txt(540, 1610, str(value(TOP_TIER)), size=150)
        else:
            k = biggest[i]
            txt(540, 1500, "BIGGEST", size=54, fill=GREY)
            txt(540, 1610, f"{value(k)} / {value(TOP_TIER)}", size=150, fill=cols[k])

    return LabSim("merge_drop", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Random 4, 8 and 16 balls drop into a round flask. Equal balls merge into the next number, all the way to 256.",
                  info={"drops": drops, "merges": merges, "final_pieces": final_pieces, "top_tier": TOP_TIER,
                        "flask": (CX, CY, R_FLASK, NECK), "frames": info_frames}, bg=bg)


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
