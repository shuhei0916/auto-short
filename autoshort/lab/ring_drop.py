"""Ring drop: hundreds of thin neon rings fill the screen; the ball sits in the hole
in the middle. When it slips through the gap of the innermost ring, that ring is gone
and the whole stack slides inward, so the next ring becomes the wall. Rings whose
gaps line up are torn through in one go (the STREAK).

It has a self-made song: while the ball is stuck the music is muffled (underwater);
each break lets it through for a moment. The chorus drops exactly on the ball's first
break of its final run, and the run ends on the last ring on the chorus's last beat.

The physics is real: the ball bounces and only leaves through a gap. What is chosen
behind the scenes is the gap angle of each band of rings: all angles are tried and
the one whose gap meets the ball at the wanted moment is kept (the verse keeps the
ball trapped for a while, the chorus lets it tear through long bands). The song's
tempo is then fitted so that drop..last ring is exactly 4 bars.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import FPS, TAU, WHITE, LabSim, draw_particles, lerp, particles_burst
from .song import CHORUS_BEATS, choose_tempo, clarity, song_grid

CX, CY = 540.0, 960.0
R_IN = 250.0  # radius of the hole the ball is in
SP = 11.0  # ring spacing on screen
LINE = 4.0
VISIBLE = int((math.hypot(CX, CY) - R_IN) / SP) + 2
SUB = 8
DT = 1 / (FPS * SUB)
ZOOM = math.exp(-DT / 0.05)  # the stack slides inward with a 50 ms time constant
O_SOFT = 4.0  # beyond this many rings of lag it slides in faster, so the hole stays put
G = 1500.0
BR = 12.0
TAIL = 2.6
N_PHASE = 120
NMAX = 2000
BG = (8, 22, 14)
HOLE = (5, 14, 9)
GREEN = (120, 245, 155)
HOOKS = ["SOUND ON. WAIT FOR THE DROP.", "WAIT FOR THE LAST RING", "{n} RINGS. ONE DROP."]
TITLES = ["{n} rings, one ball... wait for the drop", "The drop breaks {n} rings", "Sound on: {n} rings vs 1 ball"]


def _advance(st, phases, gaps, omega, end, t_min, t_limit, rec=None, max_band=0.8):
    """Advance st=[x,y,vx,vy,t,step,k,o,streak] until ring end-1 is broken.
    Returns (first_break_t, state, hits, ticks), or None if the first break comes before
    t_min, nothing breaks before t_limit, or the band takes longer than max_band."""
    x, y, vx, vy, t, step, k, o, streak = st
    hits, ticks = [], []
    first = None
    while True:
        while k < end:
            R = R_IN + o * SP
            d = math.hypot(x, y)
            if d + BR < R:
                break
            rel = (math.atan2(y, x) - phases[k] - omega * t) % TAU
            margin = math.asin(min(1.0, BR / R))
            if margin < rel < gaps[k] - margin:
                if first is None:
                    if t < t_min:
                        return None
                    first = t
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
                inward = -(vx * nx + vy * ny)
                if inward < 300:
                    vx -= nx * (300 - inward)
                    vy -= ny * (300 - inward)
                vx *= 1.01
                vy *= 1.01
                sp = math.hypot(vx, vy)
                if sp > 1500:
                    vx, vy = vx * 1500 / sp, vy * 1500 / sp
                hits.append((t, x, y))
                streak = 0
            break
        if k == end:
            return first, [x, y, vx, vy, t, step, k, o, streak], hits, ticks
        if rec is not None and step % SUB == 0:
            rec.append((x, y, k, o, streak))
        t += DT
        step += 1
        vy += G * DT
        x += vx * DT
        y += vy * DT
        o *= ZOOM
        if o > O_SOFT:
            o -= (o - O_SOFT) * 0.02
        if first is None and t > t_limit:
            return None
        if first is not None and t > first + max_band:
            return None


def _search(st, phases, gaps, omega, start, size, t_min, t_limit, offset, max_band, shapes=None):
    """Turn the band's gaps (all by the same angle) to the angle that breaks it
    earliest at or after t_min. `shapes` are alternative gap layouts for the band
    (default: the layout it has). Fixes the phases in place; returns _advance's result."""
    shapes = shapes or [phases[start:start + size]]
    best = None
    for base in shapes:
        for j in range(N_PHASE):
            rot = offset + TAU * j / N_PHASE
            phases[start:start + size] = [b + rot for b in base]
            r = _advance(st, phases, gaps, omega, start + size, t_min, t_limit, max_band=max_band)
            if r is not None and (best is None or r[0] < best[2][0]):
                best = (base, rot, r)
    if best is None:
        phases[start:start + size] = shapes[0]
        return None
    base, rot, r = best
    phases[start:start + size] = [b + rot for b in base]
    return r


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 12_000)
    rng = random.Random(seed * 7919 + attempt + 12)
    omega = style.choice([1, -1]) * style.uniform(0.5, 0.8)
    # gap shape: each ring's gap drifts a little from the previous one, so the gaps of
    # neighbouring rings form jagged dark channels through the stack
    gaps, phases, ph = [], [], 0.0
    for _ in range(NMAX):
        gaps.append(math.radians(rng.uniform(55, 85)))
        ph += math.radians(rng.uniform(-7, 9))
        phases.append(ph)
    a = rng.uniform(0, TAU)
    st0 = [0.0, -40.0, 480 * math.cos(a), 480 * math.sin(a), 0.0, 0, 0, 0.0, 0]
    st = list(st0)

    bands = []  # (start ring, size)
    breaks = []  # time of each band's first break
    verse_until = rng.uniform(12.0, 14.0)
    target = rng.uniform(1.0, 1.6)
    t_drop = None
    while True:
        last = breaks[-1] if breaks else 0.0
        drop = last >= verse_until
        if drop:
            target = last + rng.uniform(2.0, 2.6)  # trapped through the build-up
        size = rng.randint(8, 16) if drop else rng.choice([1, 1, 2, 3])
        r = _search(st, phases, gaps, omega, st[6], size, target, target + 3.0, rng.uniform(0, TAU), 0.8)
        if r is None:
            return None
        bands.append((st[6], size))
        breaks.append(r[0])
        st = r[1]
        if drop:
            t_drop = r[0]
            break
        target = r[0] + rng.uniform(0.9, 2.0)
    first_chorus = len(bands)
    ends = []
    while st[4] < t_drop + 60 * CHORUS_BEATS / 108:
        size = min(rng.randint(60, 150), NMAX - st[6])
        if size <= 0:
            return None
        # a long band is a near-straight spiral channel with jagged edges
        jit = [math.radians(rng.uniform(-4, 4)) for _ in range(size)]
        shapes = [[jit[q] + math.radians(tw) * q for q in range(size)] for tw in (-1.2, -0.4, 0.4, 1.2)]
        r = _search(st, phases, gaps, omega, st[6], size, st[4] + 0.05, st[4] + 1.5, rng.uniform(0, TAU), 1.5,
                    shapes)
        if r is None:
            return None
        bands.append((st[6], size))
        breaks.append(r[0])
        st = r[1]
        ends.append(r[3][-1][0])
    pick = choose_tempo(t_drop, ends)
    if pick is None:
        return None
    j, bpm = pick
    bands = bands[: first_chorus + j + 1]
    breaks = breaks[: len(bands)]
    n = bands[-1][0] + bands[-1][1]
    finish = ends[j]
    grid = song_grid(t_drop, bpm)

    # replay with the chosen gaps to record every frame
    st = list(st0)
    frames, events = [], []
    for start, size in bands:
        _, st, hits, ticks = _advance(st, phases, gaps, omega, start + size, -1.0, 1e9, rec=frames, max_band=1e9)
        events += [{"t": t, "kind": "hit", "x": x, "y": y} for t, x, y in hits]
        events += [{"t": t, "kind": "tick", "note": 4 + (s // 4) % 11, "ring": kk, "streak": s, "x": x, "y": y}
                   for t, x, y, kk, s in ticks]
    if abs(st[4] - finish) > 1e-9:
        return None
    events.append({"t": finish, "kind": "boom", "note": 0, "x": st[0], "y": st[1]})
    events.sort(key=lambda e: e["t"])
    x, y, vx, vy, t, step, k, o, streak = st
    while t < finish + TAIL:  # free flight after the last ring
        if step % SUB == 0:
            frames.append((x, y, k, o, streak))
        t += DT
        step += 1
        vy += G * DT
        x += vx * DT
        y += vy * DT
        o *= ZOOM
        if o > O_SOFT:
            o -= (o - O_SOFT) * 0.02
    nf = len(frames)

    prng = random.Random(seed)
    parts = []
    last_p = -1.0
    for e in events:
        if e["kind"] == "tick" and e["t"] - last_p > 0.03:
            last_p = e["t"]
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], GREEN, n=6,
                                     speed=(120, 450), life=(0.3, 0.7), size=(2, 5))
        elif e["kind"] == "boom":
            parts += particles_burst(prng, e["t"], CX + e["x"], CY + e["y"], WHITE, n=180,
                                     speed=(200, 950), life=(0.8, 1.7))
    hits = [e for e in events if e["kind"] == "hit"]
    clar = clarity([i / FPS for i in range(nf)], breaks, t_drop, finish)
    hook = random.Random(seed).choice(HOOKS).format(n=f"{n:,}")
    title = random.Random(seed + 1).choice(TITLES).format(n=f"{n:,}")
    beat = 60.0 / bpm

    def pulse(t):
        if t < t_drop or t >= finish:
            return 0.0
        return math.exp(-(((t - grid["t0"]) % beat) / 0.12))

    def bg(i):
        return BG

    def draw(c, i):
        t = i / FPS
        x, y, k, o, _ = frames[i]
        p = pulse(t)
        flash = max(0.0, 1 - (t - t_drop) / 0.35) if t >= t_drop else 0.0
        bright = 0.72 + 0.28 * float(clar[i])  # rings dim while the music is muffled
        col = lerp(BG, lerp(GREEN, WHITE, 0.4 * p + 0.6 * flash), bright)
        if k < n:
            c.circle(CX, CY, R_IN + o * SP, HOLE)
        for jj in range(k, min(n, k + VISIBLE + int(o) + 1)):
            r = R_IN + (jj - k + o) * SP
            if r > 1150:
                break
            st_deg = math.degrees(phases[jj] + omega * t + gaps[jj])
            c.arc(CX, CY, r, st_deg, st_deg + 360 - math.degrees(gaps[jj]), col, LINE * (1 + 0.4 * p))
        for h in hits:  # a ripple where the ball hits the wall
            age = t - h["t"]
            if 0 <= age < 0.3:
                f = 1 - age / 0.3
                c.circle(CX + h["x"], CY + h["y"], 6 + 40 * (1 - f), outline=lerp(BG, GREEN, f), width=3)
        draw_particles(c, parts, t, bg=BG)
        for jj in range(max(0, i - 14), i):
            f = (jj - i + 15) / 15
            c.circle(CX + frames[jj][0], CY + frames[jj][1], BR * (0.25 + 0.6 * f), lerp(BG, WHITE, 0.6 * f))
        c.circle(CX + x, CY + y, BR, WHITE)

    def overlay(txt, i):
        _, _, k, _, streak = frames[i]
        t = i / FPS
        if t < finish:
            txt(540, CY, f"{n - k:,}", size=150, fill=(70, 95, 80), stroke=0)
            if streak >= 2:
                txt(540, CY + 110, f"STREAK x{streak}", size=48, fill=GREEN, stroke=3)
        else:
            txt(540, CY, "ESCAPED!", size=170)
        txt(40, 1840, f"{n:,} rings", size=46, anchor="lm", stroke=4, max_w=0)

    return LabSim("ring_drop", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Stuck inside, the music is muffled. Break out and it comes through. Wait for the drop.",
                  info={"n": n, "breaks": breaks, "grid": grid, "song": True, "bpm": round(bpm, 2),
                        "t_drop": t_drop},
                  bg=bg)


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if sim.info["n"] < 300:
        return False, "too few rings"
    drop = sim.info["t_drop"]
    run = [b for b in sim.info["breaks"] if b >= drop]
    if len(run) < 6:
        return False, "chorus run too short"
    return True, "ok"
