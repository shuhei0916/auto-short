"""Vortex: a ball rides a spinning spiral from the centre out.

The spiral turns like a screw and carries the ball outward one lap at a time.
Holes in the spiral let it drop a lap early. Ends with ESCAPED! when it leaves the spiral.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, LabSim, draw_particles, lerp, particles_burst, rgb

CX, CY = 540.0, 930.0
A, RMAX = 34.0, 480.0
SUB = 8
TAIL = 2.2
HOOKS = ["{n} LAPS TO ESCAPE", "RIDING THE VORTEX OUT...", "HOW LONG TO ESCAPE {n} LAPS?"]
TITLES = ["The ball rides the vortex out ({n} laps)", "How long to escape a spinning spiral?",
          "{n} laps of spiral - guess the escape time"]


class Spiral:
    def __init__(self, laps: int, holes: dict[int, list[tuple[float, float]]], omega: float):
        self.laps = laps
        self.b = (RMAX - A) / (TAU * laps)
        self.phimax = TAU * laps
        self.holes = holes  # lap -> [(phi_start, phi_end)]
        self.omega = omega

    def r(self, phi):
        return A + self.b * phi

    def solid(self, phi: float) -> bool:
        if phi < 0 or phi > self.phimax:
            return False
        return not any(s <= phi <= e for s, e in self.holes.get(int(phi // TAU), ()))

    def arms(self, theta: float, t: float):
        """(phi, r) of every arm crossing the ray at angle theta, inner first."""
        phi0 = (theta - self.omega * t) % TAU
        return [(phi0 + TAU * k, self.r(phi0 + TAU * k)) for k in range(self.laps)]


def simulate(seed: int, attempt: int = 0, max_t: float = 38.0):
    style = random.Random(seed + 22_000)
    rng = random.Random(seed * 7919 + attempt + 22)
    laps = style.choice([6, 7])
    omega = -style.uniform(1.5, 1.9)  # negative: arms move outward at a fixed angle
    holes = {}
    for k in range(1, laps):
        hs = []
        for _ in range(rng.choice([0, 1, 1, 2])):
            c = rng.uniform(0.3, TAU - 0.3)
            w = 70.0 / (A + (RMAX - A) * (k + 0.5) / laps)
            hs.append((TAU * k + c, TAU * k + c + w))
        holes[k] = hs
    sp = Spiral(laps, holes, omega)
    hue0 = style.random()
    br = 13.0
    x, y = 0.0, -A * 0.4
    a = rng.uniform(0, TAU)
    vx, vy = 300 * math.cos(a), 300 * math.sin(a)
    g = 1700.0
    dt = 1 / (FPS * SUB)
    frames, events = [], []
    finish = None
    step, t = 0, 0.0
    last_lap = 0
    while True:
        if step % SUB == 0:
            frames.append((x, y, last_lap))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        vy += g * dt
        x += vx * dt
        y += vy * dt
        if finish is not None:
            continue
        r = math.hypot(x, y)
        if r > RMAX + 2 * br:
            finish = t
            events.append({"t": t, "kind": "boom", "note": 2, "x": x, "y": y})
            continue
        if r < 1e-6:
            continue
        theta = math.atan2(y, x)
        ur, ut = x / r, y / r  # radial unit
        tx, ty = -ut, ur  # tangential unit
        wall_v = -sp.b * omega  # radial speed of the arms (outward)
        for phi, ra in sp.arms(theta, t):
            if abs(ra - r) >= br or not sp.solid(phi):
                continue
            # spiral normal tilts off radial by the pitch angle
            k = sp.b / ra
            nr = 1 / math.hypot(1, k)
            nx, ny = ur * nr - tx * k * nr, ut * nr - ty * k * nr
            side = 1 if r > ra else -1  # ball outside (1) or inside (-1) of this arm
            nx, ny = nx * side, ny * side  # points from wall to ball
            vrel = (vx * nx + vy * ny) - wall_v * (ur * nx + ut * ny)
            # push out of the wall
            x += nx * (br - abs(ra - r))
            y += ny * (br - abs(ra - r))
            if vrel < 0:
                vx -= 2 * vrel * nx
                vy -= 2 * vrel * ny
                out = vx * nx + vy * ny
                if out < 260:
                    vx += nx * (260 - out)
                    vy += ny * (260 - out)
                if -vrel > 120:
                    events.append({"t": t, "kind": "hit", "x": x, "y": y})
        lap = max(0, min(laps, int((math.hypot(x, y) - A) / (sp.b * TAU) + 0.5)))
        if lap > last_lap:
            last_lap = lap
            events.append({"t": t, "kind": "tick", "note": 5 + lap, "x": x, "y": y})
        spd = math.hypot(vx, vy)
        if spd > 1400:
            vx, vy = vx * 1400 / spd, vy * 1400 / spd
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    prng = random.Random(seed)
    e = events[-1] if events[-1]["kind"] == "boom" else [q for q in events if q["kind"] == "boom"][0]
    parts = particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], (255, 255, 255), n=150,
                            speed=(200, 900), life=(0.8, 1.6))
    hook = random.Random(seed).choice(HOOKS).format(n=laps)
    title = random.Random(seed + 1).choice(TITLES).format(n=laps)
    seg = 900

    def draw(c, i):
        t = min(i / FPS, finish)
        rot = omega * t
        pts, cols = [], []
        for j in range(seg + 1):
            phi = sp.phimax * j / seg
            r = sp.r(phi)
            pts.append((CX + r * math.cos(phi + rot), CY + r * math.sin(phi + rot), phi))
        for j in range(seg):
            if sp.solid(pts[j][2]) and sp.solid(pts[j + 1][2]):
                f = j / seg
                c.line([pts[j][:2], pts[j + 1][:2]], rgb(hue0 + 0.7 * f, 0.8), 7)
        draw_particles(c, parts, i / FPS)
        x, y, lap = frames[i]
        col = rgb(hue0 + 0.7 * min(1, lap / laps), 0.8)
        for j in range(max(0, i - 22), i):
            f = (j - i + 23) / 23
            c.circle(CX + frames[j][0], CY + frames[j][1], br * (0.3 + 0.6 * f), lerp(BG, col, 0.5 * f))
        c.ball(CX + x, CY + y, br, col)

    def overlay(txt, i):
        if i / FPS < finish:
            lap = frames[i][2]
            txt.counter("LAPS LEFT", str(laps - lap), rgb(hue0 + 0.7 * lap / laps, 0.8))
        else:
            txt(540, 930, "ESCAPED!", size=170)
            txt.counter("TIME", f"{finish:.1f}s")

    return LabSim("vortex", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "A spinning spiral carries the ball out lap by lap. Holes are shortcuts.",
                  info={"laps": laps})


def quality_ok(sim):
    ok = length_ok(sim, 16, 36)
    if not ok[0]:
        return ok
    if sum(e["kind"] == "hit" for e in sim.events) < 15:
        return False, "too few bounces"
    return True, "ok"
