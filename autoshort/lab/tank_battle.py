"""Tank battle: four little neon tanks in a walled arena, seen from above.

Shells ricochet off the walls (up to MAX_BOUNCES times) and hurt whoever they
touch, the shooter included. Each tank has a few hit points; the last tank
driving wins: "<COLOUR> WINS!". Tanks drive on a coarse grid of cells, aim by
tracing ricochet paths, and turn their turret before every shot.
"""
from __future__ import annotations

import math
import random
from collections import deque

from . import length_ok
from .base import FPS, TAU, TEAMS, WHITE, LabSim, draw_particles, lerp, particles_burst

N = 12  # cells per side
CELL = 80.0
AX0, AY0 = 60.0, 420.0  # top-left of the arena on screen
TANK_R = 30.0
SHELL_R = 8.0
SHELL_SPEED = 620.0
TANK_SPEED = 150.0
MAX_BOUNCES = 2
HP = 5
SUB = 4
TAIL = 2.8
HOOKS = ["WHICH TANK SURVIVES?", "PICK YOUR TANK", "RICOCHET WARS - WHO WINS?"]
TITLES = ["4 tanks, 1 survivor - pick yours", "Ricochet tank battle - comment your colour",
          "Which tank survives the bounce shots?"]
WALL_COL = (90, 230, 255)


def empty_grid():
    return [[False] * N for _ in range(N)]


def cell_center(gx: int, gy: int) -> tuple[float, float]:
    return AX0 + (gx + 0.5) * CELL, AY0 + (gy + 0.5) * CELL


def _cell(x: float, y: float) -> tuple[int, int]:
    return math.floor((x - AX0) / CELL), math.floor((y - AY0) / CELL)


def _wall(walls, gx: int, gy: int) -> bool:
    return not (0 <= gx < N and 0 <= gy < N) or walls[gy][gx]


def _reflect(walls, px, py, x, y, vx, vy):
    """Shell moved from (px, py) into a wall at (x, y): return the reflected velocity."""
    (pgx, pgy), (gx, gy) = _cell(px, py), _cell(x, y)
    if gx != pgx and gy == pgy:
        return -vx, vy
    if gy != pgy and gx == pgx:
        return vx, -vy
    if _wall(walls, gx, pgy):
        return -vx, vy
    if _wall(walls, pgx, gy):
        return vx, -vy
    return -vx, -vy


def trace(walls, x, y, ang, max_bounces=MAX_BOUNCES, length=1800.0, step=10.0):
    """Path of a shell fired from (x, y): sample points and the number of bounces used."""
    vx, vy = math.cos(ang) * step, math.sin(ang) * step
    pts = [(x, y)]
    bounces = 0
    for _ in range(int(length / step)):
        nx, ny = x + vx, y + vy
        if _wall(walls, *_cell(nx, ny)):
            if bounces == max_bounces:
                break
            bounces += 1
            vx, vy = _reflect(walls, x, y, nx, ny, vx, vy)
            continue
        x, y = nx, ny
        pts.append((x, y))
    return pts, bounces


def circle_hits_wall(walls, x, y, r) -> bool:
    gx, gy = _cell(x, y)
    for cy in range(gy - 1, gy + 2):
        for cx in range(gx - 1, gx + 2):
            if not _wall(walls, cx, cy):
                continue
            x0, y0 = AX0 + cx * CELL, AY0 + cy * CELL
            qx, qy = min(max(x, x0), x0 + CELL), min(max(y, y0), y0 + CELL)
            if math.hypot(x - qx, y - qy) < r:
                return True
    return False


def _push_out(walls, x, y, r):
    gx, gy = _cell(x, y)
    for cy in range(gy - 1, gy + 2):
        for cx in range(gx - 1, gx + 2):
            if not _wall(walls, cx, cy):
                continue
            x0, y0 = AX0 + cx * CELL, AY0 + cy * CELL
            qx, qy = min(max(x, x0), x0 + CELL), min(max(y, y0), y0 + CELL)
            d = math.hypot(x - qx, y - qy)
            if 0 < d < r:
                x, y = qx + (x - qx) / d * r, qy + (y - qy) / d * r
    return x, y


def _bfs(walls, start, goal):
    prev = {start: None}
    q = deque([start])
    while q:
        c = q.popleft()
        if c == goal:
            break
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (c[0] + dx, c[1] + dy)
            if n not in prev and not _wall(walls, *n):
                prev[n] = c
                q.append(n)
    if goal not in prev:
        return []
    path = [goal]
    while prev[path[-1]] is not None:
        path.append(prev[path[-1]])
    return path[::-1][1:]


def make_walls(rng: random.Random):
    """A maze with four-fold rotational symmetry, so every corner start is fair."""
    while True:
        w = empty_grid()
        h = N // 2
        for _ in range(rng.randint(4, 6)):
            gx, gy = rng.randrange(h), rng.randrange(h)
            horiz = rng.random() < 0.5
            ln = rng.randint(2, 3)
            for k in range(ln):
                cx, cy = (gx + k, gy) if horiz else (gx, gy + k)
                if cx < h and cy < h and not (cx < 2 and cy < 2):
                    for rx, ry in ((cx, cy), (N - 1 - cy, cx), (N - 1 - cx, N - 1 - cy), (cy, N - 1 - cx)):
                        w[ry][rx] = True
        free = [(x, y) for y in range(N) for x in range(N) if not w[y][x]]
        n_wall = N * N - len(free)
        if not 16 <= n_wall <= 36:
            continue
        # every free cell reachable from a corner
        seen = {(0, 0)}
        q = deque([(0, 0)])
        while q:
            c = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + dx, c[1] + dy)
                if n not in seen and not _wall(w, *n):
                    seen.add(n)
                    q.append(n)
        if len(seen) == len(free):
            return w


def _angdiff(a, b):
    return (a - b + math.pi) % TAU - math.pi


class Tank:
    def __init__(self, id, x, y, ang):
        self.id, self.x, self.y = id, x, y
        self.body = self.turret = self.aim = ang
        self.hp = HP
        self.alive = True
        self.path = []
        self.replan = 0.0
        self.cool = 1.0
        self.think = 0.0
        self.want_fire = False


def simulate(seed: int, attempt: int = 0, max_t: float = 36.0):
    style = random.Random(seed + 120_000)
    rng = random.Random(seed * 7919 + attempt + 120)
    walls = make_walls(style)
    ids = style.sample(range(len(TEAMS)), 4)
    corners = [(0, 0), (N - 1, 0), (N - 1, N - 1), (0, N - 1)]
    tanks = []
    for k, (gx, gy) in enumerate(corners):
        x, y = cell_center(gx, gy)
        tanks.append(Tank(ids[k], x, y, math.atan2(AY0 + 6 * CELL - y, AX0 + 6 * CELL - x)))
    dt = 1 / (FPS * SUB)
    frames, shell_frames, events = [], [], []
    tank_frames = []  # per frame: (x, y, body, turret, hp, alive)
    shells = []  # dicts: x y vx vy owner age bounces id
    hits, ko, flashes, sparks = [], {}, [], []
    bounces_per_shell = []
    next_sid = 0
    finish = winner = None
    step, t = 0, 0.0
    while True:
        if step % SUB == 0:
            frames.append([(tk.x, tk.y, tk.alive) for tk in tanks])
            tank_frames.append([(tk.x, tk.y, tk.body, tk.turret, tk.hp, tk.alive) for tk in tanks])
            shell_frames.append([(s["id"], s["x"], s["y"], s["owner"]) for s in shells])
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > max_t:
                return None
        t += dt
        step += 1
        live = [tk for tk in tanks if tk.alive]
        # --- tanks: think, steer, aim, fire
        for tk in live:
            if finish is not None:
                break
            enemies = [e for e in live if e is not tk]
            tk.replan -= dt
            if not tk.path or tk.replan <= 0:
                tgt = min(enemies, key=lambda e: math.hypot(e.x - tk.x, e.y - tk.y))
                tg = _cell(tgt.x, tgt.y)
                goal = None
                for _ in range(30):
                    g = (min(N - 1, max(0, tg[0] + rng.randint(-5, 5))), min(N - 1, max(0, tg[1] + rng.randint(-5, 5))))
                    if not _wall(walls, *g) and abs(g[0] - tg[0]) + abs(g[1] - tg[1]) >= 4:
                        goal = g
                        break
                if goal is None:
                    goal = (rng.randrange(N), rng.randrange(N))
                tk.path = _bfs(walls, _cell(tk.x, tk.y), goal)[:6]
                tk.replan = rng.uniform(1.5, 3.0)
            speed = 0.0
            if tk.path:
                cx, cy = cell_center(*tk.path[0])
                dx, dy = cx - tk.x, cy - tk.y
                d = math.hypot(dx, dy)
                if d < 6:
                    tk.path.pop(0)
                else:
                    want = math.atan2(dy, dx)
                    diff = _angdiff(want, tk.body)
                    tk.body += max(-7 * dt, min(7 * dt, diff))
                    if abs(diff) < 0.5:
                        speed = TANK_SPEED
                        step_len = min(d, speed * dt)
                        tk.x += dx / d * step_len
                        tk.y += dy / d * step_len
            # aiming
            tk.cool -= dt
            tk.think -= dt
            if tk.think <= 0:
                tk.think = 0.12
                tk.want_fire = False
                own = sum(s["owner"] == tk.id for s in shells)
                if tk.cool <= 0 and own < 2:
                    best = None
                    cands = [math.atan2(e.y - tk.y, e.x - tk.x) for e in enemies]
                    cands += [TAU * k / 40 for k in range(40)]
                    for a in cands:
                        sx, sy = tk.x + math.cos(a) * (TANK_R + 4), tk.y + math.sin(a) * (TANK_R + 4)
                        pts, nb = trace(walls, sx, sy, a)
                        hit = None
                        for j, (px, py) in enumerate(pts):
                            if j > 5 and math.hypot(px - tk.x, py - tk.y) < TANK_R + 6:
                                hit = tk
                                break
                            for e in enemies:
                                if math.hypot(px - e.x, py - e.y) < TANK_R - 4:
                                    hit = e
                                    break
                            if hit:
                                break
                        if hit is None or hit is tk:
                            continue
                        used = trace(walls, sx, sy, a, length=10.0 * j)[1]
                        score = used + 0.002 * j + rng.random() * 0.5
                        if best is None or score < best[0]:
                            best = (score, a)
                    if best is not None:
                        tk.aim = best[1] + rng.gauss(0, 0.09)
                        tk.want_fire = True
                    else:
                        tgt = min(enemies, key=lambda e: math.hypot(e.x - tk.x, e.y - tk.y))
                        tk.aim = math.atan2(tgt.y - tk.y, tgt.x - tk.x)
            diff = _angdiff(tk.aim, tk.turret)
            tk.turret += max(-4.5 * dt, min(4.5 * dt, diff))
            if tk.want_fire and abs(diff) < 0.03 and tk.cool <= 0:
                sx, sy = tk.x + math.cos(tk.turret) * (TANK_R + 10), tk.y + math.sin(tk.turret) * (TANK_R + 10)
                if not _wall(walls, *_cell(sx, sy)):
                    shells.append({"x": sx, "y": sy, "vx": SHELL_SPEED * math.cos(tk.turret),
                                   "vy": SHELL_SPEED * math.sin(tk.turret), "owner": tk.id, "age": 0.0,
                                   "bounces": 0, "id": next_sid})
                    next_sid += 1
                    events.append({"t": t, "kind": "shot", "note": tk.id})
                    flashes.append((t, sx, sy, tk.id))
                tk.cool = rng.uniform(1.3, 2.1)
                tk.want_fire = False
        # tank-tank pushing and wall clearance
        for i in range(len(live)):
            for j in range(i + 1, len(live)):
                a, b = live[i], live[j]
                dx, dy = b.x - a.x, b.y - a.y
                d = math.hypot(dx, dy)
                if 0 < d < 2 * TANK_R:
                    o = (2 * TANK_R - d) / 2
                    a.x -= dx / d * o
                    a.y -= dy / d * o
                    b.x += dx / d * o
                    b.y += dy / d * o
        for tk in live:
            tk.x, tk.y = _push_out(walls, tk.x, tk.y, TANK_R)
        # --- shells
        dead = set()
        for s in shells:
            s["age"] += dt
            px, py = s["x"], s["y"]
            nx, ny = px + s["vx"] * dt, py + s["vy"] * dt
            if _wall(walls, *_cell(nx, ny)):
                if s["bounces"] == MAX_BOUNCES:
                    dead.add(s["id"])
                    sparks.append((t, px, py, s["owner"]))
                    events.append({"t": t, "kind": "tick", "note": 1, "amp": 0.5})
                    continue
                s["bounces"] += 1
                s["vx"], s["vy"] = _reflect(walls, px, py, nx, ny, s["vx"], s["vy"])
                events.append({"t": t, "kind": "hit", "note": 7 + s["bounces"] * 2, "amp": 0.45})
                continue
            s["x"], s["y"] = nx, ny
        for s in shells:
            if s["id"] in dead or finish is not None:
                continue
            for tk in live:
                if not tk.alive:
                    continue
                if tk.id == s["owner"] and s["age"] < 0.25:
                    continue
                if math.hypot(s["x"] - tk.x, s["y"] - tk.y) < TANK_R + SHELL_R - 4:
                    dead.add(s["id"])
                    tk.hp -= 1
                    hits.append((t, tk.id, s["owner"]))
                    if tk.hp <= 0:
                        tk.alive = False
                        ko[tk.id] = t
                        events.append({"t": t, "kind": "boom", "note": tk.id, "x": tk.x, "y": tk.y, "who": tk.id})
                    else:
                        events.append({"t": t, "kind": "twang", "note": 3, "amp": 0.8})
                        sparks.append((t, s["x"], s["y"], s["owner"]))
                    break
        # shell vs shell
        for i in range(len(shells)):
            for j in range(i + 1, len(shells)):
                a, b = shells[i], shells[j]
                if a["id"] in dead or b["id"] in dead:
                    continue
                if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) < 2 * SHELL_R:
                    dead |= {a["id"], b["id"]}
                    sparks.append((t, (a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2, None))
                    events.append({"t": t, "kind": "tick", "note": 9, "amp": 0.7})
        for s in shells:
            if s["id"] in dead:
                bounces_per_shell.append(s["bounces"])
        shells = [s for s in shells if s["id"] not in dead]
        live = [tk for tk in tanks if tk.alive]
        if finish is None and len(live) == 1:
            finish, winner = t, live[0].id
            for s in shells:
                bounces_per_shell.append(s["bounces"])
            shells = []
        elif finish is None and not live:
            return None
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    prng = random.Random(seed)
    parts = []
    for e in events:
        if e["kind"] == "boom":
            parts += particles_burst(prng, e["t"], e["x"], e["y"], TEAMS[e["who"]][1], n=110, speed=(200, 850))
            parts += particles_burst(prng, e["t"], e["x"], e["y"], WHITE, n=40, speed=(100, 400), life=(0.3, 0.6))
    for (st, x, y, o) in sparks:
        parts += particles_burst(prng, st, x, y, TEAMS[o][1] if o is not None else WHITE, n=12,
                                 speed=(100, 380), life=(0.2, 0.45), size=(2, 4))
    wx, wy = tank_frames[int(finish * FPS)][[tk.id for tk in tanks].index(winner)][:2]
    parts += particles_burst(prng, finish + 0.15, wx, wy, TEAMS[winner][1], n=220, speed=(300, 1100),
                             life=(1.0, 2.0))
    hit_t = {}
    for ht, v, _ in hits:
        hit_t.setdefault(v, []).append(ht)
    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    wall_cells = [(x, y) for y in range(N) for x in range(N) if walls[y][x]]
    shell_hist = {}

    def rot(cx, cy, ang, pts):
        ca, sa = math.cos(ang), math.sin(ang)
        return [(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in pts]

    def draw(c, i):
        t = i / FPS
        # floor and grid
        c.rect(AX0 - 14, AY0 - 14, AX0 + N * CELL + 14, AY0 + N * CELL + 14, fill=(18, 20, 34),
               outline=WALL_COL, width=6, radius=18)
        for k in range(1, N):
            c.line([(AX0 + k * CELL, AY0), (AX0 + k * CELL, AY0 + N * CELL)], (26, 30, 48), 2)
            c.line([(AX0, AY0 + k * CELL), (AX0 + N * CELL, AY0 + k * CELL)], (26, 30, 48), 2)
        # scorch marks of knocked-out tanks
        for k, kt in ko.items():
            if t >= kt:
                x, y = tank_frames[int(kt * FPS)][[tk.id for tk in tanks].index(k)][:2]
                c.circle(x, y, TANK_R + 6, fill=(30, 26, 30))
                col = lerp((30, 26, 30), TEAMS[k][1], 0.35)
                c.line([(x - 18, y - 18), (x + 18, y + 18)], col, 6)
                c.line([(x - 18, y + 18), (x + 18, y - 18)], col, 6)
        # walls
        for gx, gy in wall_cells:
            x0, y0 = AX0 + gx * CELL, AY0 + gy * CELL
            c.rect(x0 + 3, y0 + 3, x0 + CELL - 3, y0 + CELL - 3, fill=(28, 60, 80), outline=WALL_COL, width=4,
                   radius=10)
        draw_particles(c, parts, t, bg=(18, 20, 34), gravity=0.0)
        # shells with short trails
        for sid, x, y, o in shell_frames[i]:
            col = TEAMS[o][1]
            trail = []
            for back in range(1, 7):
                if i - back < 0:
                    break
                prev = [p for p in shell_frames[i - back] if p[0] == sid]
                if not prev:
                    break
                trail.append(prev[0][1:3])
            for k, (tx, ty) in enumerate(trail):
                c.circle(tx, ty, SHELL_R * (0.9 - 0.12 * k), lerp((18, 20, 34), col, 0.7 - 0.1 * k))
            c.circle(x, y, SHELL_R + 3, col)
            c.circle(x, y, SHELL_R - 2, WHITE)
        # tanks
        for (x, y, body, tur, hp, alive), tk in zip(tank_frames[i], tanks):
            if not alive:
                continue
            col = TEAMS[tk.id][1]
            if any(0 <= t - ht < 0.15 for ht in hit_t.get(tk.id, [])):
                col = WHITE
            dark = lerp((10, 10, 18), col, 0.45)
            # treads
            for side in (-1, 1):
                c.poly(rot(x, y, body, [(-32, side * 30), (32, side * 30), (32, side * 18), (-32, side * 18)]),
                       fill=dark)
                for k in range(-2, 3):
                    off = (k * 12 + (x + y) * 0.4) % 60 - 30
                    c.poly(rot(x, y, body, [(off - 2, side * 30), (off + 2, side * 30), (off + 2, side * 18),
                                            (off - 2, side * 18)]), fill=lerp(dark, (0, 0, 0), 0.4))
            c.poly(rot(x, y, body, [(-27, -19), (27, -19), (27, 19), (-27, 19)]), fill=col)
            c.poly(rot(x, y, body, [(-20, -12), (20, -12), (20, 12), (-20, 12)]), fill=lerp(col, WHITE, 0.35))
            c.line([(x, y), (x + math.cos(tur) * 44, y + math.sin(tur) * 44)], (20, 20, 30), 14)
            c.line([(x, y), (x + math.cos(tur) * 42, y + math.sin(tur) * 42)], WHITE, 8)
            c.circle(x, y, 15, WHITE)
            c.circle(x, y, 10, col)
            # hit points
            for k in range(HP):
                c.circle(x - 28 + 14 * k, y - TANK_R - 20, 5, col if k < hp else (50, 50, 60))
        # muzzle flashes
        for ft, x, y, o in flashes:
            if 0 <= t - ft < 0.1:
                f = 1 - (t - ft) / 0.1
                c.circle(x, y, 18 * f + 6, lerp(TEAMS[o][1], WHITE, 0.6))

    def overlay(txt, i):
        t = i / FPS
        if finish is None or t < finish:
            txt.counter("TANKS LEFT", str(sum(a for *_, a in tank_frames[i])))
            for k, kt in ko.items():
                if 0 <= t - kt < 1.3:
                    txt(540, 1760, f"{TEAMS[k][0]} IS OUT", size=60, fill=TEAMS[k][1])
        else:
            name, col = TEAMS[winner]
            txt(540, 1560, f"{name} WINS!", size=150, fill=col)

    return LabSim("tank_battle", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Four neon tanks, ricochet shells, five hits each. Last tank driving wins.",
                  winner=TEAMS[winner][0],
                  info={"ko_order": sorted(ko, key=ko.get), "n_tanks": len(tanks), "hp": HP, "hits": hits,
                        "bounces_per_shell": bounces_per_shell, "walls": walls, "frames": frames})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    kos = sorted(e["t"] for e in sim.events if e["kind"] == "boom")
    if kos[0] < 6.0:
        return False, "first knockout too early"
    hit_ts = [0.0] + [h[0] for h in sim.info["hits"]]
    if max(b - a for a, b in zip(hit_ts, hit_ts[1:])) > 7.0:
        return False, "dull stretch"
    return True, "ok"
