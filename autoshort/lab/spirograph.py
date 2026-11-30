"""Spirograph: a gear rolls inside a ring and its pen draws a closed curve.

Gear ratios are chosen so the curve closes after a handful of laps. The pen
speeds up as it goes; the curve glows when the loop closes: PERFECT LOOP.
"""
from __future__ import annotations

import math
import random
from math import gcd

from PIL import Image, ImageDraw

from . import length_ok
from .base import BG, FPS, H, SS, TAU, W, LabSim, lerp, rgb

CX, CY = 540.0, 930.0
RING = 450.0
TAIL = 3.0
RATIOS = [(17, 7), (19, 8), (23, 9), (16, 7), (18, 7), (21, 8)]
HOOKS = ["WAIT FOR THE LOOP TO CLOSE", "ONE GEAR. ONE PEN.", "SATISFYING ENDING"]
TITLES = ["Wait for the loop to close", "One gear draws this whole pattern", "The most satisfying loop"]


def curve_point(big: int, small: int, pen: float, theta: float) -> tuple[float, float]:
    """Hypotrochoid: gear of radius r rolls inside ring R; theta = gear centre angle."""
    R = RING
    r = R * small / big
    d = pen * r
    k = (R - r) / r
    return ((R - r) * math.cos(theta) + d * math.cos(k * theta),
            (R - r) * math.sin(theta) - d * math.sin(k * theta))


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 120_000 + 1000 * attempt)
    big, small = style.choice(RATIOS)
    laps = small // gcd(big, small)  # gear-centre laps until the curve closes
    pen = style.uniform(0.75, 0.95)
    pens = [pen, pen * 0.62, pen * 0.3]
    hue0 = style.random()
    draw_t = style.choice([22.0, 24.0])
    total = TAU * laps
    t0 = 0.8

    def theta_at(t):
        f = min(1.0, max(0.0, (t - t0) / draw_t))
        return total * (0.55 * f + 0.45 * f * f)  # speeds up

    finish = t0 + draw_t
    nf = int((finish + TAIL) * FPS)
    # notes at each petal tip (pen farthest from the centre)
    events = []
    prev = None
    steps = 6000
    rs = []
    for j in range(steps + 1):
        th = total * j / steps
        x, y = curve_point(big, small, pen, th)
        rs.append((math.hypot(x, y), th))
    for j in range(1, steps):
        if rs[j][0] > rs[j - 1][0] and rs[j][0] >= rs[j + 1][0]:
            th = rs[j][1]
            # invert theta_at: 0.45 f^2 + 0.55 f = th/total
            q = th / total
            f = (-0.55 + math.sqrt(0.55 ** 2 + 4 * 0.45 * q)) / (2 * 0.45)
            events.append({"t": t0 + f * draw_t, "kind": "hit"})
    events.append({"t": finish, "kind": "boom", "note": 0})
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    state = {"i": -1, "layer": None, "th": 0.0}
    r_gear = RING * small / big

    def layer_at(i):
        if state["layer"] is None or i < state["i"]:
            state.update(layer=Image.new("RGB", (W * SS, H * SS), BG), i=-1, th=0.0)
        L = state["layer"]
        d = ImageDraw.Draw(L)
        th1 = theta_at(i / FPS)
        th = state["th"]
        n = max(1, int((th1 - th) / 0.01))
        pts = []
        for pk, pp in enumerate(pens):
            pts = []
            for j in range(n + 1):
                tj = th + (th1 - th) * j / n
                x, y = curve_point(big, small, pp, tj)
                pts.append(((CX + x) * SS, (CY + y) * SS, tj))
            for a, b in zip(pts, pts[1:]):
                d.line([a[:2], b[:2]], fill=rgb(hue0 + 0.25 * pk + 0.5 * a[2] / total, 0.7), width=5)
        state.update(i=i, th=th1)
        return L

    def draw(c, i):
        t = i / FPS
        L = layer_at(i)
        c.img.paste(L)
        th = theta_at(t)
        done = t >= finish
        if not done:
            c.circle(CX, CY, RING, outline=(70, 70, 95), width=6)
            gx, gy = (RING - r_gear) * math.cos(th), (RING - r_gear) * math.sin(th)
            c.circle(CX + gx, CY + gy, r_gear, outline=(140, 140, 170), width=4)
            c.circle(CX + gx, CY + gy, 6, (140, 140, 170))
            for pk, pp in enumerate(pens):
                px, py = curve_point(big, small, pp, th)
                c.line([(CX + gx, CY + gy), (CX + px, CY + py)], (140, 140, 170), 3)
                c.ball(CX + px, CY + py, 13 - 2 * pk, rgb(hue0 + 0.25 * pk + 0.5 * th / total, 0.7))
        else:
            f = min(1.0, (t - finish) / 0.5)
            c.circle(CX, CY, RING, outline=lerp(BG, (255, 255, 255), 0.6 * (1 - f)), width=6)

    def overlay(txt, i):
        t = i / FPS
        if t < finish:
            th = theta_at(t)
            txt.counter("LAPS", f"{th / TAU:.1f} / {laps}")
        else:
            txt(540, 1560, "PERFECT LOOP", size=130)

    return LabSim("spirograph", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  f"A {small}-tooth gear rolls inside a {big}-tooth ring. The pen closes the loop after {laps} laps.",
                  info={"big": big, "small": small, "laps": laps, "pen": pen})


def quality_ok(sim):
    return length_ok(sim, 18, 36)
