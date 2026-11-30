"""Color sort: mixed balls in tubes get sorted, one hop at a time.

A solver finds the moves; each move lifts the top ball, arcs it over and drops
it into another tube with a bounce. Moves speed up. Ends with SORTED!.
"""
from __future__ import annotations

import math
import random

from . import length_ok
from .base import FPS, LabSim, draw_particles, particles_burst, rgb

CAP = 4
BR = 34.0
TUBE_W = 92.0
TUBE_TOP = 760.0
TUBE_BOT = TUBE_TOP + CAP * 2 * BR + 34
TAIL = 2.6
HOOKS = ["WATCH IT SORT ITSELF", "SATISFYING SORT", "HOW MANY MOVES TO SORT?"]
TITLES = ["Watch the balls sort themselves", "How many moves to sort every colour?",
          "The most satisfying sort"]


def solve(tubes: list[list[int]]) -> list[tuple[int, int]] | None:
    """Depth-first search for a sequence of legal moves that sorts every tube."""
    n = len(tubes)

    def key(ts):
        return tuple(sorted(tuple(t) for t in ts))

    def done(ts):
        return all(not t or (len(t) == CAP and len(set(t)) == 1) for t in ts)

    seen = set()
    path: list[tuple[int, int]] = []

    def moves(ts):
        out = []
        for a in range(n):
            if not ts[a]:
                continue
            if len(ts[a]) == CAP and len(set(ts[a])) == 1:
                continue
            top = ts[a][-1]
            for b in range(n):
                if a == b or len(ts[b]) >= CAP:
                    continue
                if ts[b] and ts[b][-1] != top:
                    continue
                if not ts[b] and len(set(ts[a])) == 1:
                    continue  # moving a uniform tube into an empty one is pointless
                score = 0 if ts[b] else 1
                out.append((score, a, b))
        out.sort()
        return [(a, b) for _, a, b in out]

    def dfs(ts, depth):
        if done(ts):
            return True
        if depth > 120:
            return False
        k = key(ts)
        if k in seen:
            return False
        seen.add(k)
        for a, b in moves(ts):
            ts[b].append(ts[a].pop())
            path.append((a, b))
            if dfs(ts, depth + 1):
                return True
            path.pop()
            ts[a].append(ts[b].pop())
        return False

    work = [list(t) for t in tubes]
    return path if dfs(work, 0) else None


def apply(tubes, moves):
    ts = [list(t) for t in tubes]
    for a, b in moves:
        assert ts[a] and len(ts[b]) < CAP and (not ts[b] or ts[b][-1] == ts[a][-1])
        ts[b].append(ts[a].pop())
    return ts


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 99_000)
    rng = random.Random(seed * 7919 + attempt + 99)
    colors = 5
    hue0 = style.random()
    balls = [c for c in range(colors) for _ in range(CAP)]
    rng.shuffle(balls)
    tubes = [balls[i * CAP:(i + 1) * CAP] for i in range(colors)] + [[], []]
    if any(len(set(t)) == 1 for t in tubes if t):
        return None
    moves = solve(tubes)
    if moves is None or not 18 <= len(moves) <= 60:
        return None
    n = len(tubes)
    gapx = 1080 / n
    tube_x = [gapx * (k + 0.5) for k in range(n)]
    # durations: slow start, speeding up, scaled so the sort lasts ~22 s
    raw = [0.93 ** i + 0.25 for i in range(len(moves))]
    scale = 21.0 / sum(raw)
    durs = [max(0.22, d * scale) for d in raw]
    t, sched = 1.0, []
    for d in durs:
        sched.append((t, t + d))
        t += d
    finish = t
    pal = [rgb(hue0 + c / colors, 0.75) for c in range(colors)]
    events = []
    states = [tubes]
    for (a, b), (t0, t1) in zip(moves, sched):
        ts = [list(x) for x in states[-1]]
        col = ts[a][-1]
        ts[b].append(ts[a].pop())
        states.append(ts)
        events.append({"t": t1 - 0.12 * (t1 - t0), "kind": "hit", "note": 3 + 2 * col})
        if len(ts[b]) == CAP and len(set(ts[b])) == 1:
            events.append({"t": t1, "kind": "boom", "note": col, "tube": b})
    events.append({"t": finish, "kind": "boom", "note": 0, "tube": -1})
    events.sort(key=lambda e: e["t"])
    prng = random.Random(seed)
    parts = []
    for e in events:
        if e["kind"] == "boom" and e["tube"] >= 0:
            tb = e["tube"]
            parts += particles_burst(prng, e["t"], tube_x[tb], TUBE_TOP, pal[states[-1][tb][0]], n=50,
                                     speed=(200, 700))
    for k in range(n):
        if states[-1][k]:
            parts += particles_burst(prng, finish + 0.05 * k, tube_x[k], TUBE_TOP + 120, pal[states[-1][k][0]],
                                     n=40, speed=(300, 1000), life=(0.8, 1.6))
    nf = int((finish + TAIL) * FPS)
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)

    def slot(k, level):
        return tube_x[k], TUBE_BOT - 17 - BR - level * 2 * BR

    def draw(c, i):
        t = i / FPS
        m = sum(1 for _, t1 in sched if t1 <= t)
        flying = None
        if m < len(moves) and sched[m][0] <= t:
            ts = [list(x) for x in states[m]]
            a, b = moves[m]
            col = ts[a].pop()
            t0, t1 = sched[m]
            f = (t - t0) / (t1 - t0)
            x0, y0 = slot(a, len(ts[a]))
            x1, y1 = slot(b, len(ts[b]))
            lift = TUBE_TOP - 110
            if f < 0.3:  # rise out of the tube
                g = f / 0.3
                pos = (x0, y0 + (lift - y0) * (1 - (1 - g) ** 2))
            elif f < 0.65:  # arc across
                g = (f - 0.3) / 0.35
                pos = (x0 + (x1 - x0) * g, lift - 70 * math.sin(math.pi * g))
            else:  # drop with a small bounce
                g = (f - 0.65) / 0.35
                if g < 0.75:
                    gg = g / 0.75
                    pos = (x1, lift + (y1 - lift) * gg * gg)
                else:
                    gg = (g - 0.75) / 0.25
                    pos = (x1, y1 - 22 * math.sin(math.pi * gg))
            flying = (pos, col)
        else:
            ts = states[min(m, len(moves))]
        done = t >= finish
        for k in range(n):
            x = tube_x[k]
            complete = len(ts[k]) == CAP and len(set(ts[k])) == 1
            outline = pal[ts[k][0]] if complete else (120, 120, 150)
            c.rect(x - TUBE_W / 2, TUBE_TOP, x + TUBE_W / 2, TUBE_BOT, outline=outline, width=5, radius=40)
            for lvl, col in enumerate(ts[k]):
                c.ball(*slot(k, lvl), BR - 4, pal[col])
        if flying:
            (fx, fy), col = flying
            c.ball(fx, fy, BR - 4, pal[col])
        draw_particles(c, parts, t)

    def overlay(txt, i):
        t = i / FPS
        m = sum(1 for _, t1 in sched if t1 <= t)
        if t < finish:
            txt.counter("MOVES", str(m))
        else:
            txt(540, 1500, "SORTED!", size=150, fill=(120, 255, 140))
            txt(540, 1640, f"IN {len(moves)} MOVES", size=70)

    return LabSim("color_sort", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Mixed colours in tubes, sorted one hop at a time.",
                  info={"tubes": tubes, "moves": moves})


def quality_ok(sim):
    ok = length_ok(sim, 18, 36)
    if not ok[0]:
        return ok
    final = apply(sim.info["tubes"], sim.info["moves"])
    if not all(not t or (len(t) == CAP and len(set(t)) == 1) for t in final):
        return False, "not sorted"
    return True, "ok"
