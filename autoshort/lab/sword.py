"""Sword: a sword falls through layers of stretched rubber bands.

Tip first and steep enough: the band snaps and the sword drops to the next one.
Hilt or flat first: the band stretches and throws the sword back up, spinning.
Ends when the last band is cut and the sword sticks into the ground.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, LabSim, draw_particles, lerp, particles_burst, rgb

AX0, AX1 = 100.0, 980.0  # band anchors
TOP = 760.0
SPACING = 430.0
L = 420.0  # sword length, pommel to tip
G = 2000.0
K = 130.0  # band stiffness per unit mass: soft, so it stretches a long way
C = 0.8
WOBBLE_HZ = 4.2  # the band keeps vibrating after it lets go
WOBBLE_DECAY = 3.0
SUB = 10
TAIL = 2.6
SCREEN_Y = 820.0  # where the camera keeps the sword
HOOKS = ["TIP = CUT. HILT = BOUNCE.", "CAN IT CUT ALL {n} BANDS?", "{n} RUBBER BANDS VS 1 SWORD",
         "WAIT FOR THE LAST BAND", "BOING... OR SNAP?"]
TITLES = ["Tip first it cuts, hilt first it bounces ({n} bands)", "Can the sword cut all {n} rubber bands?",
          "{n} rubber bands vs a falling sword", "The sword keeps bouncing until it lands tip first",
          "Boing or snap? A sword falls through {n} rubber bands", "Will the sword make it through all {n} bands?"]


def wrap(a: float) -> float:
    return (a + math.pi) % math.tau - math.pi


def ends(x, y, th):
    """(tip, pommel) world positions."""
    dx, dy = math.cos(th) * L / 2, math.sin(th) * L / 2
    return (x + dx, y + dy), (x - dx, y - dy)


def cuts_band(th: float, vtip: float, tries: int) -> bool:
    """The rule: tip lowest, blade within the tolerance of straight down, moving down.

    The tolerance widens with every failed bounce on the same band, so it always ends.
    """
    tip_low = math.sin(th) >= 0
    dev = abs(wrap(th - math.pi / 2))
    return tip_low and dev < math.radians(14 + 7 * tries) and vtip > 250


def first_contact_outcome(th: float, vy: float, tries: int = 0) -> str:
    return "cut" if cuts_band(th, vy, tries) else "bounce"


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 140_000)
    rng = random.Random(seed * 7919 + attempt + 140)
    n = style.choice([5, 6])
    hue0 = style.random()
    bands = [TOP + SPACING * k for k in range(n)]
    ground = bands[-1] + SPACING * 0.9
    x, y = 540 + rng.uniform(-60, 60), TOP - 380
    vx, vy = rng.uniform(-80, 80), 0.0
    th, om = rng.uniform(0, math.tau), rng.uniform(-5, 5)
    inertia = L * L / 12
    dt = 1 / (FPS * SUB)
    cur = 0  # first uncut band
    in_contact = False
    tries = 0  # bounces on the current band
    frames, events, cuts, bounces = [], [], [], []
    wobbles = []  # (release time, band, amplitude, x of the contact)
    max_depth, contact_x = 0.0, 540.0
    finish = None
    step, t = 0, 0.0
    cam = y - SCREEN_Y
    while True:
        if step % SUB == 0:
            target = y - SCREEN_Y
            if finish is None:
                cam += (target - cam) * 0.12
            frames.append((x, y, th, cur, cam))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        if finish is not None:
            continue
        vy += G * dt
        tip, pom = ends(x, y, th)
        if cur < n:
            yb = bands[cur]
            contacts = [(p, p[1] - yb) for p in (tip, pom) if p[1] > yb]
            if contacts and not in_contact:
                in_contact = True
                tip_first = tip[1] >= pom[1]
                vtip = vy + om * (tip[0] - x)
                if cuts_band(th, vtip, tries):
                    cuts.append((t, cur, tip[0]))
                    events.append({"t": t, "kind": "boom", "note": cur % 5, "amp": 0.8, "x": tip[0], "y": yb})
                    cur += 1
                    tries = 0
                    in_contact = False
                    vx *= 0.9
                    vy *= 0.85
                    om *= 0.5
                    contacts = []
                else:
                    tries += 1
                    bounces.append((t, cur, "hilt" if not tip_first else "tip"))
                    events.append({"t": t, "kind": "twang", "note": 9 - cur % 5})
            fy_tot = tq = 0.0
            for (px, py), depth in contacts:
                rx = px - x
                vey = vy + om * rx
                fy = -(K * depth + C * vey)
                fy = min(fy, 0.0)
                fy_tot += fy
                tq += rx * fy
            if contacts:
                vy += fy_tot * dt
                om += tq / inertia * dt
                deepest = max(contacts, key=lambda q: q[1])
                if deepest[1] > max_depth:
                    max_depth, contact_x = deepest[1], deepest[0][0]
            elif in_contact:  # just left the band: it flings the sword high, spinning
                in_contact = False
                wobbles.append((t, cur, max_depth, contact_x))
                events.append({"t": t, "kind": "boing", "note": 9 - cur % 5, "amp": min(1.0, max_depth / 150)})
                max_depth = 0.0
                if vy > -1450:
                    vy = -1450 - rng.uniform(0, 300)
                om += rng.uniform(-6, 6)
                vx += rng.uniform(-150, 150)
        else:
            if max(tip[1], pom[1]) >= ground:
                finish = t
                events.append({"t": t, "kind": "boom", "note": 0, "x": tip[0], "y": ground})
                continue
            # line the blade up as it drops onto the ground
            om += (wrap(math.pi / 2 - th) * 40 - om * 8) * dt
        om = max(-14.0, min(14.0, om))
        x += vx * dt
        y += vy * dt
        th += om * dt
        if x < 320:
            x, vx = 320, abs(vx)
        if x > 760:
            x, vx = 760, -abs(vx)
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    cols = [rgb(hue0 + 0.8 * k / n, 0.75) for k in range(n)]
    prng = random.Random(seed)
    parts = []
    for ct, k, cx in cuts:
        parts += particles_burst(prng, ct, cx, bands[k], cols[k], n=40, speed=(150, 600))
    parts += particles_burst(prng, finish, frames[-1][0], ground, (230, 200, 150), n=120, speed=(200, 700))
    hook = random.Random(seed).choice(HOOKS).format(n=n)
    title = random.Random(seed + 1).choice(TITLES).format(n=n)

    def band_points(k, sx, sy, sth, t):
        yb = bands[k]
        tip, pom = ends(sx, sy, sth)
        pts = sorted([p for p in (tip, pom) if p[1] > yb and AX0 < p[0] < AX1])
        if pts:  # held down by the sword: a taut V
            return [(AX0, yb)] + pts + [(AX1, yb)]
        # free: ring out after the last release (fundamental mode, decaying)
        amp = 0.0
        for wt, wk, wa, wx in wobbles:
            if wk == k and wt <= t:
                age = t - wt
                amp = -wa * math.exp(-WOBBLE_DECAY * age) * math.sin(math.tau * WOBBLE_HZ * age + math.pi / 2) * 0.8
        if abs(amp) < 0.5:
            return [(AX0, yb), (AX1, yb)]
        return [(AX0 + (AX1 - AX0) * j / 24, yb + amp * math.sin(math.pi * j / 24)) for j in range(25)]

    def draw_sword(c, sx, sy, sth, cam):
        ux, uy = math.cos(sth), math.sin(sth)
        px, py = -uy, ux

        def at(s, w=0.0):
            return (sx + ux * s + px * w, sy - cam + uy * s + py * w)

        guard = -L / 2 + 105
        c.poly([at(guard, -21), at(L / 2 - 55, -15), at(L / 2, 0), at(L / 2 - 55, 15), at(guard, 21)],
               fill=(200, 205, 220))
        c.line([at(guard + 6, 0), at(L / 2 - 8, 0)], (255, 255, 255), 4)
        c.line([at(-L / 2 + 14, 0), at(guard, 0)], (120, 70, 40), 19)
        c.line([at(guard, -56), at(guard, 56)], (230, 180, 60), 16)
        c.circle(*at(-L / 2 + 11, 0), 18, (230, 180, 60))

    def draw(c, i):
        t = i / FPS
        sx, sy, sth, k, cam = frames[i]
        for xx in (AX0, AX1):
            c.rect(xx - 9, 0, xx + 9, 1920, fill=(28, 28, 40))
        for j in range(n):
            yb = bands[j] - cam
            if not -60 < yb < 1980:
                continue
            cut = [q for q in cuts if q[1] == j]
            if cut and cut[0][0] <= t:
                ct, _, cx = cut[0]
                f = min(1.0, (t - ct) / 0.35)
                wob = math.sin((t - ct) * 30) * 18 * (1 - f)
                for a0, sgn in ((AX0, 1), (AX1, -1)):
                    end = cx + (a0 - cx) * (0.15 + 0.85 * f) * 1.0
                    stub = a0 + sgn * 40
                    tipx = end if f < 1 else stub
                    c.line([(a0, yb), ((a0 + tipx) / 2, yb + wob), (tipx, yb + 6 * (1 - f))], cols[j], 10)
            else:
                pts = band_points(j, sx, sy, sth, t) if j == k else [(AX0, bands[j]), (AX1, bands[j])]
                c.line([(px, py - cam) for px, py in pts], cols[j], 10)
            c.circle(AX0, yb, 13, (90, 90, 110))
            c.circle(AX1, yb, 13, (90, 90, 110))
        draw_particles(c, [dict(q, y=q["y"] - cam) for q in parts if 0 <= t - q["t0"] < q["life"]], t)
        if t >= finish:  # the blade sinks into the ground
            sy += min(55.0, (t - finish) * 900)
        draw_sword(c, sx, sy, sth, cam)
        gy = ground - cam
        if gy < 1920:
            c.rect(0, gy, 1080, 1920, fill=(48, 38, 30))
            c.line([(0, gy), (1080, gy)], (110, 90, 70), 6)

    def overlay(txt, i):
        t = i / FPS
        k = frames[i][3]
        if t < finish:
            txt.counter("BANDS LEFT", str(n - k), cols[min(k, n - 1)])
            last = [b for b in bounces if 0 <= t - b[0] < 0.7]
            if last:
                txt(540, 1760, "BOUNCE!", size=60, fill=(200, 200, 210))
        else:
            txt(540, 520, f"ALL {n} CUT!", size=150)

    return LabSim("sword", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "A sword falls through stretched rubber bands. Tip first it cuts, hilt first it bounces.",
                  info={"n": n, "cuts": cuts, "bounces": bounces})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if len(sim.info["bounces"]) < 6:
        return False, "too few bounces"
    return True, "ok"
