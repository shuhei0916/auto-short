"""Ring drop: 3,000 thin neon rings fill the screen; the ball sits in the hole in
the middle. When it slips through the gap of the innermost ring, that ring is gone and
the whole stack (ball included) slides inward, so the next ring becomes the wall
(drawn thick). Gaps of neighbouring rings are close in angle, so a ball that finds a
channel can tear through hundreds of rings in one go (the STREAK).

Pure physics, nothing steered: no gravity, elastic bounces, random gap layout. A run
is only accepted if it happens to finish all 3,000 rings in time and its biggest
streak comes after a muffled build-up.

The song is self-made and edited to the footage afterwards, like a music video: the
chorus downbeat is placed on the start of the biggest streak. While the ball is stuck
the music is muffled (underwater); while it is breaking rings the song comes through.
"""
from __future__ import annotations

import colorsys
import math
import random

from . import length_ok
from .base import FPS, TAU, WHITE, LabSim, _jp_font, draw_particles, lerp, particles_burst
from .song import clarity, song_grid

CX, CY = 540.0, 960.0
R_IN = 220.0  # radius of the hole the ball is in
SP = 3.0  # ring spacing in the physics
SP_DRAW = 10.0  # ring spacing on screen beyond the wall (the wall itself is drawn where it is)
LINE = 3.5
VISIBLE = int((math.hypot(CX, CY) - R_IN) / SP_DRAW) + 2
SUB = 8
DT = 1 / (FPS * SUB)
SLIDE = math.exp(-DT / 0.05)  # the stack slides inward with a 50 ms time constant
SPEED = 1300.0
BR = 12.0
TAIL = 2.6
N = 3000
MAX_T = 30.0
STREAK_GAP = 0.05  # breaks closer than this belong to one streak
BG = (6, 14, 30)
HOLE = (8, 20, 38)
PURPLE = (190, 110, 255)
HOOKS = ["SOUND ON. WAIT FOR THE FLOW.", "WAIT FOR THE LAST RING", "3,000 RINGS. ONE SONG."]
TITLES = ["3,000 rings, one ball... wait for the flow", "When it flows, the song comes through",
          "Sound on: 3,000 rings vs 1 ball"]


def ring_colour(j: float, n: int = N) -> tuple[int, int, int]:
    """Purple at the start, teal through the early rings, then blue back to purple."""
    u = j / n
    h = 0.78 + (0.47 - 0.78) * (u / 0.03) if u < 0.03 else 0.47 + 0.31 * ((u - 0.03) / 0.97) ** 1.3
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, 0.62, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


def streaks(ticks: list[float]) -> list[tuple[float, int]]:
    """(start time, rings) of each run of breaks."""
    out = []
    for i, t in enumerate(ticks):
        if i and t - ticks[i - 1] < STREAK_GAP:
            out[-1] = (out[-1][0], out[-1][1] + 1)
        else:
            out.append((t, 1))
    return out


def _physics(seed: int, attempt: int):
    style = random.Random(seed + 12_000)
    rng = random.Random(seed * 7919 + attempt + 12)
    omega = style.choice([1, -1]) * style.uniform(0.3, 0.5)
    gaps, phases, ph = [], [], rng.uniform(0, TAU)
    for _ in range(N):
        gaps.append(math.radians(rng.uniform(60, 100)))
        ph += math.radians(rng.gauss(0, 0.8))
        phases.append(ph)
    a = rng.uniform(0, TAU)
    x, y, vx, vy = 0.0, 0.0, SPEED * math.cos(a), SPEED * math.sin(a)
    k, o, t, step, streak = 0, 0.0, 0.0, 0, 0
    frames, ticks, hits = [], [], []
    while k < N:
        if step % SUB == 0:
            frames.append((x, y, k, o, streak))
        t += DT
        step += 1
        if t > MAX_T:
            return None
        x += vx * DT
        y += vy * DT
        do = o * (1 - SLIDE)  # the stack and the ball slide inward together
        o -= do
        d = math.hypot(x, y)
        if d > R_IN * 0.5:
            f = max(0.0, d - do * SP) / d
            x, y = x * f, y * f
        while k < N:
            R = R_IN + o * SP
            d = math.hypot(x, y)
            if d + BR < R:
                break
            rel = (math.atan2(y, x) - phases[k] - omega * t) % TAU
            margin = math.asin(min(1.0, BR / R))
            if margin < rel < gaps[k] - margin:
                streak += 1
                ticks.append((t, x, y, k, streak))
                k += 1
                o += 1.0
                continue
            nx, ny = x / d, y / d
            x, y = nx * (R - BR), ny * (R - BR)
            vn = vx * nx + vy * ny
            if vn > 0:
                vx -= 2 * vn * nx
                vy -= 2 * vn * ny
                hits.append((t, x, y))
                streak = 0
            break
    finish = t
    while t < finish + TAIL:  # free flight after the last ring
        if step % SUB == 0:
            frames.append((x, y, k, o, streak))
        t += DT
        step += 1
        x += vx * DT
        y += vy * DT
        o *= SLIDE
    return omega, gaps, phases, frames, ticks, hits, finish


def simulate(seed: int, attempt: int = 0):
    got = _physics(seed, attempt)
    if got is None:
        return None
    omega, gaps, phases, frames, ticks, hits, finish = got
    breaks = [tk[0] for tk in ticks]
    t_drop, big = max(streaks(breaks), key=lambda r: (r[1], -r[0]))
    style = random.Random(seed + 12_000)
    bpm = style.choice([118.0, 120.0, 122.0, 124.0, 126.0])
    grid = song_grid(t_drop, bpm)

    events = [{"t": t, "kind": "hit", "x": x, "y": y} for t, x, y in hits]
    last = -1.0
    for t, x, y, kk, s in ticks:  # one sound event per ring would be a buzz: thin them out
        if t - last >= 0.02 or kk == N - 1:
            last = t
            events.append({"t": t, "kind": "tick", "note": 4 + (s // 25) % 11, "ring": kk, "streak": s,
                           "x": x, "y": y})
    events.append({"t": finish, "kind": "boom", "note": 0, "x": ticks[-1][1], "y": ticks[-1][2]})
    events.sort(key=lambda e: e["t"])
    nf = len(frames)

    pos = [(f[0], f[1]) for f in frames]
    prng = random.Random(seed)
    parts = []
    last_p = -1.0
    for ev in events:
        if ev["kind"] == "tick" and ev["t"] - last_p > 0.05:
            last_p = ev["t"]
            sx, sy = ev["x"], ev["y"]
            parts += particles_burst(prng, ev["t"], CX + sx, CY + sy, ring_colour(ev["ring"]), n=6,
                                     speed=(120, 450), life=(0.3, 0.7), size=(2, 5))
        elif ev["kind"] == "boom":
            sx, sy = ev["x"], ev["y"]
            for colour in ((150, 240, 230), (190, 130, 255), WHITE):
                parts += particles_burst(prng, ev["t"], CX + sx, CY + sy, colour, n=140,
                                         speed=(150, 1100), life=(1.0, 2.4), size=(3, 8))
    bolts = {}
    for t, hx, hy in hits:
        br = random.Random(int(t * 1e6))
        paths = []
        for _ in range(3):
            d = math.atan2(hy, hx) + math.pi + br.uniform(-1.2, 1.2)
            px, py, path = hx, hy, [(hx, hy)]
            for _ in range(5):
                d += br.uniform(-0.7, 0.7)
                ln = br.uniform(12, 30)
                px, py = px + ln * math.cos(d), py + ln * math.sin(d)
                path.append((px, py))
            paths.append(path)
        bolts[t] = paths
    clar = clarity([i / FPS for i in range(nf)], breaks, finish, finish)
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    beat = 60.0 / bpm

    def pulse(t):
        if t < t_drop or t >= finish:
            return 0.0
        return math.exp(-(((t - grid["t0"]) % beat) / 0.12))

    def bg(i):
        t = i / FPS
        if t >= finish:  # flash on the last ring
            return lerp(BG, (90, 100, 120), max(0.0, 1 - (t - finish) / 0.5))
        return BG

    def draw(c, i):
        t = i / FPS
        _, _, k, o, streak = frames[i]
        x, y = pos[i]
        p = pulse(t)
        bright = 0.8 + 0.2 * float(clar[i])
        if k < N:
            c.circle(CX, CY, R_IN + o * SP, HOLE)
            for jj in range(k, min(N, k + VISIBLE)):
                r = R_IN + o * SP + (jj - k) * SP_DRAW
                col = lerp(BG, lerp(ring_colour(jj), WHITE, 0.3 * p), bright)
                w = LINE * (1 + 0.3 * p)
                if jj == k and streak == 0:
                    col, w = PURPLE, LINE * 4  # the wall the ball is up against
                st_deg = math.degrees(phases[jj] + omega * t + gaps[jj])
                c.arc(CX, CY, r, st_deg, st_deg + 360 - math.degrees(gaps[jj]), col, w)
        for t0, hx, hy in hits:  # electric crackle where the ball hits the wall
            age = t - t0
            if 0 <= age < 0.18:
                f = 1 - age / 0.18
                col = lerp(BG, (170, 255, 245), f)
                for path in bolts[t0]:
                    c.line([(CX + px, CY + py) for px, py in path], col, 2.5)
                c.circle(CX + hx, CY + hy, 8 + 36 * (1 - f), outline=col, width=2)
        draw_particles(c, parts, t, bg=BG, gravity=200.0)
        if t < finish:
            if streak >= 20:  # riding a channel: the ball glows
                c.circle(CX + x, CY + y, BR * 2.2, lerp(BG, PURPLE, 0.45))
                c.circle(CX + x, CY + y, BR * 1.3, PURPLE)
                c.circle(CX + x, CY + y, BR * 0.7, WHITE)
            else:
                for jj in range(max(0, i - 10), i):
                    f = (jj - i + 11) / 11
                    c.circle(CX + pos[jj][0], CY + pos[jj][1], BR * (0.25 + 0.6 * f), lerp(BG, WHITE, 0.6 * f))
                c.circle(CX + x, CY + y, BR, WHITE)

    def overlay(txt, i):
        _, _, k, _, streak = frames[i]
        t = i / FPS
        d = txt.d
        if t < finish:
            d.text((540, CY), f"{N - k:,}", font=_jp_font(120), fill=(120, 135, 160), anchor="mm")
            if streak >= 2:
                d.text((540, CY + 85), f"STREAK x{streak:,}", font=_jp_font(40),
                       fill=PURPLE if streak >= 20 else (150, 240, 230), anchor="mm")
        else:
            txt(540, CY, "ESCAPED!", size=170)

    return LabSim("ring_drop", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Stuck inside, the music is muffled. When it flows, the song comes through.",
                  info={"n": N, "breaks": breaks, "grid": grid, "song": True, "bpm": bpm,
                        "t_drop": t_drop, "big_streak": big, "open_from": finish},
                  bg=bg)


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    i = sim.info
    if i["big_streak"] < 500:
        return False, "no big streak"
    if not 6.0 <= i["t_drop"] <= sim.finish_t - 3.0:
        return False, "the big streak needs a muffled build-up and time to play"
    early = [n for t, n in streaks(i["breaks"]) if t < 5.0]
    if early and max(early) > 300:
        return False, "flows too early"
    return True, "ok"
