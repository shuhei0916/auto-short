"""Ring drop: many_rings with a song. Stuck inside the rings the music is muffled
(underwater); every break lets it through for a moment. The chorus drops exactly on
the ball's first break of its final run, and the run tears through the outer rings
until the last one goes on the chorus's final beat.

The physics is real: the ball bounces and only leaves through a gap. What is chosen
behind the scenes is each ring band's gap angle: for every band, all angles are
tried and the one whose gap meets the ball at the wanted moment is kept (the verse
keeps the ball trapped for a while, the chorus lets it break on almost every touch).
The song's tempo is then fitted so that drop..last ring is exactly 4 bars.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import BG, FPS, TAU, LabSim, draw_particles, lerp, particles_burst, rgb
from .song import CHORUS_BEATS, choose_tempo, clarity, song_grid

CX, CY = 540.0, 930.0
R0, SP, RMAX = 84.0, 1.6, 506.0
NMAX = int((RMAX - R0) / SP) + 1
SUB = 8
DT = 1 / (FPS * SUB)
G = 1500.0
BR = 11.0
TAIL = 2.6
N_PHASE = 120
HOOKS = ["WAIT FOR THE DROP", "SOUND ON. WAIT FOR IT.", "{n} RINGS. ONE DROP."]
TITLES = ["{n} rings, one ball... wait for the drop", "The drop breaks {n} rings", "Sound on: {n} rings vs 1 ball"]


def _run(st, rings, phase, omega, gap, t_min, t_limit):
    """Advance the ball state st=[x,y,vx,vy,t,step] through the band `rings` whose gaps
    start at phase+omega*t. Returns (first_break_t, new_state, hits, ticks) or None when
    the ball breaks before t_min, never breaks before t_limit, or can't clear the band."""
    x, y, vx, vy, t, step = st
    k = 0
    nb = len(rings)
    hits, ticks = [], []
    first = None
    while True:
        while k < nb:
            R = rings[k]
            d = math.hypot(x, y)
            if d + BR < R:
                break
            rel = (math.atan2(y, x) - phase - omega * t) % TAU
            margin = math.asin(min(1.0, BR / R))
            if margin < rel < gap - margin:
                if first is None:
                    if t < t_min:
                        return None
                    first = t
                ticks.append((t, x, y))
                k += 1
                continue
            nx, ny = x / d, y / d
            vn = vx * nx + vy * ny
            x, y = nx * (R - BR), ny * (R - BR)
            if vn > 0:
                vx -= 2 * vn * nx
                vy -= 2 * vn * ny
                inward = -(vx * nx + vy * ny)
                if inward < 300:
                    vx -= nx * (300 - inward)
                    vy -= ny * (300 - inward)
                vx *= 1.01
                vy *= 1.01
                sp = math.hypot(vx, vy)
                if sp > 1600:
                    vx, vy = vx * 1600 / sp, vy * 1600 / sp
                hits.append((t, x, y))
            break
        if k == nb:
            return first, [x, y, vx, vy, t, step], hits, ticks
        t += DT
        step += 1
        vy += G * DT
        x += vx * DT
        y += vy * DT
        if first is None and t > t_limit:
            return None
        if first is not None and t > first + 0.15:
            return None



def _band(st, radii, omega, gap, t_min, t_limit, offset):
    best = None
    for j in range(N_PHASE):
        ph = offset + TAU * j / N_PHASE
        r = _run(st, radii, ph, omega, gap, t_min, t_limit)
        if r is not None and (best is None or r[0] < best[1][0]):
            best = (ph, r)
    return best


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 12_000)
    rng = random.Random(seed * 7919 + attempt + 12)
    gap = math.radians(style.uniform(40, 50))
    omega = style.choice([1, -1]) * style.uniform(0.6, 0.9)
    hue0 = style.random()
    a = rng.uniform(0, TAU)
    st = [0.0, -10.0, 520 * math.cos(a), 520 * math.sin(a), 0.0, 0]

    bands = []  # (first ring index, size, phase, break time, hits, ticks)
    idx = 0
    breaks = []
    # verse: the ball is let out only now and then
    verse_until = rng.uniform(12.0, 14.0)
    target = rng.uniform(1.0, 1.6)
    t_drop = None
    while True:
        last = breaks[-1] if breaks else 0.0
        if last >= verse_until:
            target = last + rng.uniform(2.0, 2.6)  # trapped through the build-up
        size = rng.choice([3, 4])
        radii = [R0 + SP * (idx + q) for q in range(size)]
        got = _band(st, radii, omega, gap, target, target + 3.0, rng.uniform(0, TAU))
        if got is None:
            return None
        ph, (tb, st, hits, ticks) = got
        bands.append((idx, size, ph, tb, hits, ticks))
        idx += size
        breaks.append(tb)
        if last >= verse_until:
            t_drop = tb
            break
        target = tb + rng.uniform(0.9, 2.0)
    # chorus: breaks on (almost) every touch
    first_chorus = len(bands) - 1
    while st[4] < t_drop + 60 * CHORUS_BEATS / 105 and idx < NMAX:
        size = min(rng.choice([6, 7, 8, 9]), NMAX - idx)
        radii = [R0 + SP * (idx + q) for q in range(size)]
        got = _band(st, radii, omega, gap, st[4] + 0.06, st[4] + 1.5, rng.uniform(0, TAU))
        if got is None:
            return None
        ph, (tb, st, hits, ticks) = got
        bands.append((idx, size, ph, tb, hits, ticks))
        idx += size
        breaks.append(tb)
    ends = [bands[i][5][-1][0] for i in range(first_chorus + 1, len(bands))]
    pick = choose_tempo(t_drop, ends)
    if pick is None:
        return None
    j, bpm = pick
    bands = bands[: first_chorus + 2 + j]
    breaks = breaks[: len(bands)]
    finish = bands[-1][5][-1][0]
    grid = song_grid(t_drop, bpm)
    n = sum(b[1] for b in bands)

    # replay with the chosen gaps to get every frame
    phases = []
    radii = [R0 + SP * q for q in range(n)]
    for i0, size, ph, *_ in bands:
        phases += [ph] * size
    frames, events = _replay(seed, attempt, radii, phases, omega, gap, finish)
    if frames is None:
        return None
    nf = len(frames)
    colors = [rgb(hue0 + 0.9 * k / n, 0.8) for k in range(n)]
    prng = random.Random(seed)
    parts = []
    for e in events:
        if e["kind"] == "tick":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], colors[e["ring"]], n=5,
                                     speed=(100, 420), life=(0.3, 0.7), size=(2, 5))
        elif e["kind"] == "boom":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], (255, 255, 255), n=180,
                                     speed=(200, 950), life=(0.8, 1.7))
    clar = clarity([i / FPS for i in range(nf)], breaks, t_drop, finish)
    hook = random.Random(seed).choice(HOOKS).format(n=n)
    title = random.Random(seed + 1).choice(TITLES).format(n=n)
    beat = 60.0 / bpm
    w = SP * 0.62

    def pulse(t):
        if t < t_drop or t >= finish:
            return 0.0
        return math.exp(-(((t - grid["t0"]) % beat) / 0.12))

    def bg(i):
        t = i / FPS
        base = lerp((6, 26, 52), BG, float(clar[i]))  # deep water blue while muffled
        flash = max(0.0, 1 - (t - t_drop) / 0.35) if t >= t_drop else 0.0
        return lerp(base, (90, 90, 120), 0.6 * flash + 0.12 * pulse(t))

    def draw(c, i):
        t = i / FPS
        x, y, k = frames[i]
        p = pulse(t)
        for jj in range(k, n):
            st_deg = math.degrees(phases[jj] + omega * t + gap)
            col = lerp(colors[jj], (255, 255, 255), 0.35 * p) if p else colors[jj]
            c.arc(CX, CY, radii[jj], st_deg, st_deg + 360 - math.degrees(gap), col, w * (1 + 0.5 * p))
        draw_particles(c, parts, t, bg=bg(i))
        tint = colors[min(k, n - 1)]
        for jj in range(max(0, i - 20), i):
            f = (jj - i + 21) / 21
            c.circle(CX + frames[jj][0], CY + frames[jj][1], BR * (0.3 + 0.6 * f), tuple(int(v * 0.5 * f) for v in tint))
        c.ball(CX + x, CY + y, BR, tint)

    def overlay(txt, i):
        k = frames[i][2]
        if i / FPS < finish:
            txt.counter("RINGS LEFT", str(n - k), colors[min(k, n - 1)])
        else:
            txt(540, 930, "ESCAPED!", size=170)
            txt.counter("RINGS", str(n))

    return LabSim("ring_drop", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Stuck inside, the music is muffled. Break out and it comes through. Wait for the drop.",
                  info={"n": n, "breaks": breaks, "grid": grid, "song": True, "bpm": round(bpm, 2),
                        "t_drop": t_drop},
                  bg=bg)


def _replay(seed, attempt, radii, phases, omega, gap, finish):
    rng = random.Random(seed * 7919 + attempt + 12)
    a = rng.uniform(0, TAU)
    x, y, vx, vy = 0.0, -10.0, 520 * math.cos(a), 520 * math.sin(a)
    n = len(radii)
    t, step, k = 0.0, 0, 0
    frames, events = [], []
    done = None
    while True:
        if step % SUB == 0:
            frames.append((x, y, k))
            if done is not None and t >= done + TAIL:
                break
        t += DT
        step += 1
        vy += G * DT
        x += vx * DT
        y += vy * DT
        if t > finish + TAIL + 1:
            return None, None
        while k < n:
            R = radii[k]
            d = math.hypot(x, y)
            if d + BR < R:
                break
            rel = (math.atan2(y, x) - phases[k] - omega * t) % TAU
            margin = math.asin(min(1.0, BR / R))
            if margin < rel < gap - margin:
                events.append({"t": t, "kind": "tick", "note": 5 + k * 10 // n, "ring": k, "x": x, "y": y})
                k += 1
                if k == n:
                    done = t
                    events.append({"t": t, "kind": "boom", "note": 0, "x": x, "y": y})
                continue
            nx, ny = x / d, y / d
            vn = vx * nx + vy * ny
            x, y = nx * (R - BR), ny * (R - BR)
            if vn > 0:
                vx -= 2 * vn * nx
                vy -= 2 * vn * ny
                inward = -(vx * nx + vy * ny)
                if inward < 300:
                    vx -= nx * (300 - inward)
                    vy -= ny * (300 - inward)
                vx *= 1.01
                vy *= 1.01
                sp = math.hypot(vx, vy)
                if sp > 1600:
                    vx, vy = vx * 1600 / sp, vy * 1600 / sp
                events.append({"t": t, "kind": "hit", "x": x, "y": y})
            break
    if done is None or abs(done - finish) > 1e-9:
        return None, None
    return frames, events


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if sim.info["n"] < 160:
        return False, "too few rings"
    drop = sim.info["t_drop"]
    run = [b for b in sim.info["breaks"] if b >= drop]
    if len(run) < 12:
        return False, "chorus run too short"
    return True, "ok"
