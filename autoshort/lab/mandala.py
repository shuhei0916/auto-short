"""Mandala: one ball draws, a kaleidoscope copies its path into a mandala.

The ball bounces inside a circle under gravity. Its trail is mirrored and
rotated N times. At the end the ball vanishes and the finished mandala spins.
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw

from . import length_ok
from .base import BG, FPS, H, SS, TAU, W, LabSim, rgb
from .physics import Ball, inside_circle

CX, CY = 540.0, 930.0
R = 440.0
SUB = 8
TAIL = 3.0
HOOKS = ["ONE BALL DRAWS A MANDALA", "WAIT FOR THE FINISHED PATTERN", "WATCH IT DRAW"]
TITLES = ["One bouncing ball draws a whole mandala", "Watch a ball draw a mandala",
          "Wait for the finished pattern"]


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 77_000)
    rng = random.Random(seed * 7919 + attempt + 77)
    folds = style.choice([6, 8, 10, 12])
    draw_t = style.choice([22.0, 24.0, 26.0])
    hue0 = style.random()
    a = rng.uniform(0, TAU)
    b = Ball(0.0, -100.0, 420 * math.cos(a), 420 * math.sin(a), 12.0)
    g = 650.0
    dt = 1 / (FPS * SUB)
    frames, events = [], []
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append((b.x, b.y, t))
            if t >= draw_t + TAIL:
                break
        t += dt
        step += 1
        if t >= draw_t:
            continue
        b.vy += g * dt
        b.x += b.vx * dt
        b.y += b.vy * dt
        if inside_circle(b, R, min_inward=300):
            b.set_speed(min(820, b.speed * 1.004))
            events.append({"t": t, "kind": "hit", "x": b.x, "y": b.y})
    finish = draw_t
    events.append({"t": finish, "kind": "boom", "note": 0})
    nf = len(frames)
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    state = {"i": 0, "layer": None}

    def copies(x, y):
        out = []
        for k in range(folds):
            ang = TAU * k / folds
            ca, sa = math.cos(ang), math.sin(ang)
            out.append((x * ca - y * sa, x * sa + y * ca))
            out.append((x * ca + y * sa, x * sa - y * ca))  # mirror
        return out

    def layer_at(i):
        if state["layer"] is None or i < state["i"]:
            state["layer"] = Image.new("RGB", (W * SS, H * SS), BG)
            state["i"] = 0
        L = state["layer"]
        d = ImageDraw.Draw(L)
        for j in range(state["i"] + 1, min(i, int(draw_t * FPS)) + 1):
            x0, y0, _ = frames[j - 1]
            x1, y1, tj = frames[j]
            col = rgb(hue0 + tj / draw_t * 0.85, 0.65)
            for (ax, ay), (bx, by) in zip(copies(x0, y0), copies(x1, y1)):
                d.line([((CX + ax) * SS, (CY + ay) * SS), ((CX + bx) * SS, (CY + by) * SS)], fill=col, width=3)
        state["i"] = max(state["i"], i)
        return L

    def draw(c, i):
        t = i / FPS
        L = layer_at(i)
        if t < finish:
            c.img.paste(L)
            c.circle(CX, CY, R + 6, outline=(60, 60, 80), width=3)
            x, y, _ = frames[i]
            c.ball(CX + x, CY + y, b.r, rgb(hue0 + t / draw_t * 0.85, 0.65))
        else:
            f = min(1.0, (t - finish) / TAIL)
            ang = 25 * f * f
            box = (int((CX - R - 20) * SS), int((CY - R - 20) * SS), int((CX + R + 20) * SS), int((CY + R + 20) * SS))
            crop = L.crop(box).rotate(ang, resample=Image.BICUBIC, fillcolor=BG)
            c.img.paste(crop, box[:2])

    def overlay(txt, i):
        t = i / FPS
        if t < finish:
            txt.counter("PATTERN", f"{100 * t / draw_t:.0f}%")
        else:
            txt(540, 1560, "COMPLETE", size=140)

    return LabSim("mandala", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  f"One ball bounces; its path is mirrored {folds} times into a mandala.",
                  info={"folds": folds})


def quality_ok(sim):
    ok = length_ok(sim, 18, 36)
    if not ok[0]:
        return ok
    if sum(e["kind"] == "hit" for e in sim.events) < 20:
        return False, "too few bounces"
    return True, "ok"
