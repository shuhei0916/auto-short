"""Ring drop: 3,000 thin neon rings fill the screen; the ball sits in the hole in
the middle. When it slips through the gap of the innermost ring, that ring is gone and
the whole stack slides inward, so the next ring becomes the wall (drawn thick).

It has a self-made song. While the ball is stuck the music is muffled (underwater).
At the drop the ball finds the flow: the gaps of all remaining rings line up on it
and the rings pour past (STREAK in the thousands) for exactly the 4-bar chorus, which
ends on the last ring.

Verse physics is real: the ball bounces and only leaves through a gap; each band's
gap angle is searched behind the scenes so the ball breaks out at the wanted moments.
The flow is a staged run: the remaining rings' gaps are laid out so that each one
reaches the ball just as it passes.
"""
from __future__ import annotations

import colorsys
import math
import random

from . import length_ok
from .base import FPS, TAU, WHITE, LabSim, _jp_font, draw_particles, lerp, particles_burst
from .song import CHORUS_BEATS, clarity, song_grid

CX, CY = 540.0, 960.0
R_IN = 220.0  # radius of the hole the ball is in
SP = 10.0  # ring spacing on screen
LINE = 3.5
VISIBLE = int((math.hypot(CX, CY) - R_IN) / SP) + 2
SUB = 8
DT = 1 / (FPS * SUB)
ZOOM = math.exp(-DT / 0.05)  # the stack slides inward with a 50 ms time constant
O_SOFT = 4.0  # beyond this many rings of lag it slides in faster, so the hole stays put
G = 1500.0
BR = 12.0
TAIL = 2.6
N_PHASE = 120
N = 3000
BG = (6, 14, 30)
HOLE = (8, 20, 38)
PURPLE = (190, 110, 255)
VERSE_OPEN = 0.5  # a verse break only half opens the muffle; the song comes through at the drop
HOOKS = ["SOUND ON. WAIT FOR THE FLOW.", "WAIT FOR THE LAST RING", "3,000 RINGS. ONE SONG."]
TITLES = ["3,000 rings, one ball... wait for the flow", "When it flows, the song comes through",
          "Sound on: 3,000 rings vs 1 ball"]


def ring_colour(j: float, n: int = N) -> tuple[int, int, int]:
    """Purple at the start, teal through the verse, then blue back to purple."""
    u = j / n
    h = 0.78 + (0.47 - 0.78) * min(1.0, u / 0.03) if u < 0.03 else 0.47 + 0.31 * ((u - 0.03) / 0.97) ** 1.3
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, 0.62, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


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


def flow_curve(u: float) -> float:
    """Share of the flow rings gone at chorus progress u (0..1): starts moving at once,
    races through the middle and eases into the very last ring."""
    u = min(1.0, max(0.0, u))
    return 0.12 * u + 0.88 * u * u * (3 - 2 * u)


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 12_000)
    rng = random.Random(seed * 7919 + attempt + 12)
    omega = style.choice([1, -1]) * style.uniform(0.5, 0.8)
    bpm = style.choice([118.0, 120.0, 122.0, 124.0, 126.0])
    gaps, phases, ph = [], [], 0.0
    for _ in range(N):
        gaps.append(math.radians(rng.uniform(50, 80)))
        ph += math.radians(rng.uniform(-7, 9))
        phases.append(ph)
    a = rng.uniform(0, TAU)
    st0 = [0.0, -40.0, 480 * math.cos(a), 480 * math.sin(a), 0.0, 0, 0, 0.0, 0]
    st = list(st0)

    # verse: real bounces, the ball is let out now and then
    bands, breaks = [], []
    verse_until = rng.uniform(11.5, 13.0)
    target = rng.uniform(0.8, 1.3)
    while True:
        last = breaks[-1] if breaks else 0.0
        drop = last >= verse_until
        if drop:
            target = last + rng.uniform(2.0, 2.6)  # trapped through the build-up
        size = 1 if drop else rng.randint(3, 14)
        r = _search(st, phases, gaps, omega, st[6], size, target, target + 3.0, rng.uniform(0, TAU), 0.8)
        if r is None:
            return None
        bands.append((st[6], size))
        breaks.append(r[0])
        st = r[1]
        if drop:
            break
        target = r[0] + rng.uniform(0.5, 1.4)
    t_drop = breaks[-1]
    k_drop = st[6]
    if k_drop > 400:
        return None
    grid = song_grid(t_drop, bpm)
    flow_len = CHORUS_BEATS * 60.0 / bpm
    finish = t_drop + flow_len

    # replay the verse to record every frame
    st = list(st0)
    frames, events = [], []
    for start, size in bands:
        _, st, hits, ticks = _advance(st, phases, gaps, omega, start + size, -1.0, 1e9, rec=frames, max_band=1e9)
        events += [{"t": t, "kind": "hit", "x": x, "y": y} for t, x, y in hits]
        events += [{"t": t, "kind": "tick", "note": 4 + (s // 4) % 11, "ring": kk, "streak": s, "x": x, "y": y}
                   for t, x, y, kk, s in ticks]
    x, y, vx, vy, t, step, k, o, streak0 = st
    frames = [f + (0,) for f in frames]
    # the flow: the ball glides to a resting point just inside the hole edge and the rings pour past it
    ang = math.atan2(y, x)
    rest = (math.cos(ang) * (R_IN - 40), math.sin(ang) * (R_IN - 40))
    m = N - k_drop
    ring_t = []
    for q in range(m):  # when ring k_drop+q passes the ball: invert flow_curve
        lo, hi = 0.0, 1.0
        target_share = (q + 1) / m
        for _ in range(40):
            mid = (lo + hi) / 2
            if flow_curve(mid) < target_share:
                lo = mid
            else:
                hi = mid
        ring_t.append(t_drop + hi * flow_len)
    ring_t[-1] = finish
    for q, tq in enumerate(ring_t):
        j = k_drop + q
        gaps[j] = math.radians(rng.uniform(38, 60))
        phases[j] = ang - omega * tq - gaps[j] / 2 + rng.uniform(-0.25, 0.25) * gaps[j]
        if q % 7 == 0 or q == m - 1:
            events.append({"t": tq, "kind": "tick", "note": 4 + (q // 60) % 11, "ring": j, "streak": q + 1,
                           "x": rest[0], "y": rest[1]})
    events.append({"t": finish, "kind": "boom", "note": 0, "x": rest[0], "y": rest[1]})
    events.sort(key=lambda e: e["t"])
    i = len(frames)
    while i / FPS < finish + TAIL:
        tt = i / FPS
        u = (tt - t_drop) / flow_len
        e = min(1.0, (tt - t_drop) / 0.25)
        bx = x + (rest[0] - x) * e
        by = y + (rest[1] - y) * e
        kf = k_drop + m * flow_curve(u)
        frames.append((bx, by, kf, o * max(0.0, 1 - e), streak0 + int(kf - k_drop), 1))
        i += 1
    nf = len(frames)

    prng = random.Random(seed)
    parts = []
    last_p = -1.0
    for ev in events:
        if ev["kind"] == "tick" and ev["t"] - last_p > 0.04 and ev["t"] < t_drop:
            last_p = ev["t"]
            parts += particles_burst(prng, ev["t"], CX + ev["x"], CY + ev["y"], ring_colour(ev["ring"]), n=6,
                                     speed=(120, 450), life=(0.3, 0.7), size=(2, 5))
        elif ev["kind"] == "boom":
            for colour in ((150, 240, 230), (190, 130, 255), WHITE):
                parts += particles_burst(prng, ev["t"], CX + ev["x"], CY + ev["y"], colour, n=140,
                                         speed=(150, 1100), life=(1.0, 2.4), size=(3, 8))
    hits = [ev for ev in events if ev["kind"] == "hit"]
    bolts = {}
    for h in hits:
        br = random.Random(int(h["t"] * 1e6))
        paths = []
        for _ in range(3):
            d = math.atan2(h["y"], h["x"]) + math.pi + br.uniform(-1.2, 1.2)
            px, py, path = h["x"], h["y"], [(h["x"], h["y"])]
            for _ in range(5):
                d += br.uniform(-0.7, 0.7)
                ln = br.uniform(12, 30)
                px, py = px + ln * math.cos(d), py + ln * math.sin(d)
                path.append((px, py))
            paths.append(path)
        bolts[h["t"]] = paths
    clar = clarity([i / FPS for i in range(nf)], breaks, t_drop, finish)
    clar = [min(c, VERSE_OPEN) if i / FPS < t_drop else c for i, c in enumerate(clar)]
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
        x, y, kf, o, _, flow = frames[i]
        p = pulse(t)
        k = int(kf)
        bright = 0.85 + 0.15 * float(clar[i])
        if t < finish:
            frac = kf - k
            c.circle(CX, CY, R_IN + (o - frac) * SP, HOLE)
            for jj in range(k, min(N, k + VISIBLE + int(o) + 2)):
                r = R_IN + (jj - kf + o) * SP
                if r < R_IN - SP:
                    continue
                col = lerp(BG, lerp(ring_colour(jj), WHITE, 0.3 * p), bright)
                w = LINE * (1 + 0.3 * p)
                if jj == k and not flow:
                    col, w = PURPLE, LINE * 4  # the wall the ball is up against
                st_deg = math.degrees(phases[jj] + omega * t + gaps[jj])
                c.arc(CX, CY, r, st_deg, st_deg + 360 - math.degrees(gaps[jj]), col, w)
        for h in hits:  # electric crackle where the ball hits the wall
            age = t - h["t"]
            if 0 <= age < 0.18:
                f = 1 - age / 0.18
                col = lerp(BG, (170, 255, 245), f)
                for path in bolts[h["t"]]:
                    c.line([(CX + px, CY + py) for px, py in path], col, 2.5)
                c.circle(CX + h["x"], CY + h["y"], 8 + 36 * (1 - f), outline=col, width=2)
        draw_particles(c, parts, t, bg=BG, gravity=200.0)
        if t < finish:
            if flow:
                c.circle(CX + x, CY + y, BR * 2.2, lerp(BG, PURPLE, 0.45))
                c.circle(CX + x, CY + y, BR * 1.3, PURPLE)
                c.circle(CX + x, CY + y, BR * 0.7, WHITE)
            else:
                for jj in range(max(0, i - 14), i):
                    f = (jj - i + 15) / 15
                    c.circle(CX + frames[jj][0], CY + frames[jj][1], BR * (0.25 + 0.6 * f), lerp(BG, WHITE, 0.6 * f))
                c.circle(CX + x, CY + y, BR, WHITE)

    def overlay(txt, i):
        _, _, kf, _, streak, flow = frames[i]
        t = i / FPS
        d = txt.d
        if t < finish:
            d.text((540, CY), f"{N - int(kf):,}", font=_jp_font(120), fill=(120, 135, 160), anchor="mm")
            if streak >= 2:
                d.text((540, CY + 85), f"STREAK x{streak:,}", font=_jp_font(40),
                       fill=PURPLE if flow else (150, 240, 230), anchor="mm")
        else:
            txt(540, CY, "ESCAPED!", size=170)

    return LabSim("ring_drop", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Stuck inside, the music is muffled. When it flows, the song comes through.",
                  info={"n": N, "breaks": breaks, "grid": grid, "song": True, "bpm": bpm,
                        "t_drop": t_drop, "k_drop": k_drop, "verse_open": VERSE_OPEN},
                  bg=bg)


def quality_ok(sim):
    ok = length_ok(sim, 18, 34)
    if not ok[0]:
        return ok
    if sim.info["k_drop"] < 40:
        return False, "verse too quiet"
    return True, "ok"
