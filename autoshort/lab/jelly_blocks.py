"""Jelly blocks: soft-body falling blocks that really push, squish and slump into place.

Nothing is placed on a grid. Every piece is a small lattice of points held in
shape by shape matching (each cell wants to stay a square, the piece wants to
keep its outline), so it squashes when it lands, sags over gaps, bulges into
holes and gets squeezed by the pieces that land on it. Pieces collide as real
soft bodies: a point of one piece inside another is pushed back out to the
nearest edge. A drop picker aims each new piece at the low spots.

When a horizontal band of the box is almost entirely jelly, it flashes and the
cells in it pop; whatever was above falls and lands again. The video ends on
the clear that reaches the line goal.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw

from . import length_ok
from .base import BG, FPS, GREY, WHITE, LabSim, draw_particles, lerp, particles_burst

COLS = 8
CELL = 112.0
LEFT = (1080 - COLS * CELL) / 2
RIGHT = LEFT + COLS * CELL
FLOOR = 1690.0
TOP_LIMIT = FLOOR - 9.5 * CELL  # the stack may not grow above this
S = 2  # lattice points per cell side (3x3 points per cell)
H = CELL / S
SUB = 8
DT = 1 / (FPS * SUB)
GRAVITY = 3400.0
SPAWN_Y = 520.0
SPAWN_EVERY = 0.95
ALPHA_CELL = 0.02  # per substep pull of every cell towards a square: the jelly's stiffness
ALPHA_BODY = 0.003  # per substep pull of the whole piece towards its shape
DAMP = 0.9993
FRICTION = 0.15
FILL = 0.9  # a band at least this full of jelly clears
FLASH = 0.32
LINE_GOAL = 8
TAIL = 3.2
MAX_T = 35.0

SHAPES = {
    "I": [(0, 0), (1, 0), (2, 0), (3, 0)],
    "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "T": [(0, 0), (1, 0), (2, 0), (1, 1)],
    "S": [(1, 0), (2, 0), (0, 1), (1, 1)],
    "Z": [(0, 0), (1, 0), (1, 1), (2, 1)],
    "L": [(2, 0), (0, 1), (1, 1), (2, 1)],
    "J": [(0, 0), (0, 1), (1, 1), (2, 1)],
}
KINDS = list(SHAPES)
PALETTE = [(255, 80, 90), (255, 150, 50), (255, 215, 60), (80, 220, 110), (60, 215, 235), (80, 130, 255),
           (200, 100, 255)]
HOOKS = ["WHAT IF THE BLOCKS WERE JELLY?", "JELLY BLOCKS: WATCH THEM SQUISH", "SOFT BLOCKS, REAL PHYSICS"]
TITLES = ["What if falling blocks were made of jelly?", "Soft-body falling blocks squish into place",
          "Jelly blocks: real soft-body physics"]

# rest offsets of a cell's 3x3 points around its centre (row-major, y down)
CELL_Q = np.array([(i * H - CELL / 2, j * H - CELL / 2) for j in range(S + 1) for i in range(S + 1)])


def _norm(cells):
    mc, mr = min(c for c, _ in cells), min(r for _, r in cells)
    return tuple(sorted((c - mc, r - mr) for c, r in cells))


def orientations(kind):
    out, cells = [], SHAPES[kind]
    for _ in range(4):
        n = _norm(cells)
        if n not in out:
            out.append(n)
        cells = [(-r, c) for c, r in cells]
    return out


class Body:
    """A connected jelly piece: its cells (in piece-local grid units, y down) and lattice points."""

    def __init__(self, cells, colors):
        self.cells = list(cells)  # [(c, r)]
        self.colors = list(colors)  # per cell
        keys = sorted({(c * S + i, r * S + j) for c, r in self.cells for i in range(S + 1) for j in range(S + 1)})
        self.keys = keys
        self.index = {k: n for n, k in enumerate(keys)}
        rest = np.array([(gx * H, gy * H) for gx, gy in keys], float)
        self.q = rest - rest.mean(0)
        self.cell_idx = np.array([[self.index[(c * S + i, r * S + j)] for j in range(S + 1) for i in range(S + 1)]
                                  for c, r in self.cells])
        self.loop = self._outline()
        self.off = 0
        self.landed = False

    def _outline(self):
        cs = set(self.cells)
        nxt = {}
        for c, r in self.cells:  # clockwise on screen (y down): top, right, bottom, left
            sides = [((c, r), (1, 0), (c, r - 1)), ((c + 1, r), (0, 1), (c + 1, r)),
                     ((c + 1, r + 1), (-1, 0), (c, r + 1)), ((c, r + 1), (0, -1), (c - 1, r))]
            for (sx, sy), (ux, uy), nb in sides:
                if nb in cs:
                    continue
                for k in range(S):
                    nxt[(sx * S + ux * k, sy * S + uy * k)] = (sx * S + ux * (k + 1), sy * S + uy * (k + 1))
        start = min(nxt)
        loop, p = [start], nxt[start]
        while p != start:
            loop.append(p)
            p = nxt[p]
        return np.array([self.index[p] for p in loop])


def _components(cells):
    rest, comps = set(cells), []
    while rest:
        q = [rest.pop()]
        comp = set(q)
        while q:
            c, r = q.pop()
            for nb in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
                if nb in rest:
                    rest.discard(nb)
                    comp.add(nb)
                    q.append(nb)
        comps.append(sorted(comp))
    return comps


class World:
    def __init__(self):
        self.bodies: list[Body] = []
        self.X = np.zeros((0, 2))
        self.V = np.zeros((0, 2))
        self.version = 0

    # ---------------------------------------------------------------- topology
    def rebuild(self, X, V):
        n0 = 0
        for b in self.bodies:
            b.off = n0
            n0 += len(b.keys)
        self.X, self.V = X, V
        self.n_bodies = len(self.bodies)
        self.node_body = np.concatenate([np.full(len(b.keys), k) for k, b in enumerate(self.bodies)])
        self.cells = np.concatenate([b.cell_idx + b.off for b in self.bodies])
        self.cell_cnt = np.bincount(self.cells.ravel(), minlength=n0).astype(float)[:, None]
        M = max(len(b.loop) for b in self.bodies)
        self.L = np.zeros((self.n_bodies, M), int)
        self.Ln = np.zeros((self.n_bodies, M), int)
        self.Lok = np.zeros((self.n_bodies, M), bool)
        for k, b in enumerate(self.bodies):
            m = len(b.loop)
            self.L[k, :m] = b.loop + b.off
            self.Ln[k, :m] = np.roll(b.loop, -1) + b.off
            self.Lok[k, :m] = True
        self.bnodes = np.concatenate([b.loop + b.off for b in self.bodies])
        self.bowner = np.concatenate([np.full(len(b.loop), k) for k, b in enumerate(self.bodies)])
        self.version += 1

    def add(self, body, X, V):
        self.bodies.append(body)
        self.rebuild(np.concatenate([self.X, X]), np.concatenate([self.V, V]))

    def remove_cells(self, dead):
        """dead: set of (body index, cell number). Split what is left into connected pieces."""
        newb, Xs, Vs = [], [], []
        for k, b in enumerate(self.bodies):
            keep = [n for n in range(len(b.cells)) if (k, n) not in dead]
            if len(keep) == len(b.cells):
                newb.append(b)
                Xs.append(self.X[b.off:b.off + len(b.keys)])
                Vs.append(self.V[b.off:b.off + len(b.keys)])
                continue
            colour = {b.cells[n]: b.colors[n] for n in keep}
            for comp in _components([b.cells[n] for n in keep]):
                nb = Body(comp, [colour[c] for c in comp])
                nb.landed = True
                src = [b.off + b.index[k2] for k2 in nb.keys]
                newb.append(nb)
                Xs.append(self.X[src])
                Vs.append(self.V[src])
        self.bodies = newb
        if newb:
            self.rebuild(np.concatenate(Xs), np.concatenate(Vs))
        else:
            self.X, self.V = np.zeros((0, 2)), np.zeros((0, 2))
            self.version += 1

    # ---------------------------------------------------------------- dynamics
    @staticmethod
    def _match(P, q, alpha):
        """Shape matching: pull each group of points (G, k, 2) towards its best rigid fit of the rest shape q."""
        c = P.mean(1, keepdims=True)
        d = P - c
        a = (d * q).sum((1, 2))
        b = (d[..., 1] * q[..., 0] - d[..., 0] * q[..., 1]).sum(1)
        th = np.arctan2(b, a)
        cs, sn = np.cos(th)[:, None], np.sin(th)[:, None]
        gx = q[..., 0] * cs - q[..., 1] * sn
        gy = q[..., 0] * sn + q[..., 1] * cs
        return alpha * (c + np.stack([gx, gy], -1) - P)

    def step(self):
        """One substep. Returns indices of bodies that touched something for the first time."""
        X, V = self.X, self.V
        if not len(X):
            return []
        V[:, 1] += GRAVITY * DT
        old = X.copy()
        X += V * DT
        # every cell wants to stay a square
        corr = self._match(X[self.cells], CELL_Q[None], ALPHA_CELL)
        acc = np.zeros_like(X)
        np.add.at(acc, self.cells.ravel(), corr.reshape(-1, 2))
        X += acc / np.maximum(self.cell_cnt, 1)
        # every piece wants to keep its outline
        for b in self.bodies:
            sl = slice(b.off, b.off + len(b.keys))
            X[sl] += self._match(X[sl][None], b.q[None], ALPHA_BODY)[0]
        touched = self._collide(X)
        # the box
        fl = X[:, 1] > FLOOR
        X[fl, 1] = FLOOR
        X[fl, 0] = old[fl, 0] + (X[fl, 0] - old[fl, 0]) * 0.5
        lo, hi = X[:, 0] < LEFT, X[:, 0] > RIGHT
        X[lo, 0] = LEFT
        X[hi, 0] = RIGHT
        V[:] = (X - old) / DT * DAMP
        if len(touched[0]):
            V[touched[0]] *= 1 - FRICTION
        hit = set(self.node_body[fl].tolist()) | touched[1]
        first = [k for k in hit if not self.bodies[k].landed]
        for k in first:
            self.bodies[k].landed = True
        return first

    def _collide(self, X):
        nb = self.n_bodies
        none = (np.zeros(0, int), set())
        if nb < 2:
            return none
        E0, E1, ok = X[self.L], X[self.Ln], self.Lok
        big = 1e9
        mn = np.where(ok[..., None], E0, big).min(1)
        mx = np.where(ok[..., None], E0, -big).max(1)
        P = X[self.bnodes]
        cand = ((P[:, None, 0] > mn[None, :, 0]) & (P[:, None, 0] < mx[None, :, 0]) &
                (P[:, None, 1] > mn[None, :, 1]) & (P[:, None, 1] < mx[None, :, 1]) &
                (self.bowner[:, None] != np.arange(nb)[None, :]))
        pi, bj = np.nonzero(cand)
        if not len(pi):
            return none
        p = P[pi][:, None, :]
        e0, e1, v = E0[bj], E1[bj], ok[bj]
        y0, y1 = e0[..., 1], e1[..., 1]
        py, px = p[..., 1], p[..., 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            xc = (e1[..., 0] - e0[..., 0]) * (py - y0) / (y1 - y0) + e0[..., 0]
        cross = ((y0 > py) != (y1 > py)) & (px < xc) & v
        inside = cross.sum(1) % 2 == 1
        if not inside.any():
            return none
        pi, bj, p, e0, e1, v = pi[inside], bj[inside], p[inside], e0[inside], e1[inside], v[inside]
        ed = e1 - e0
        t = np.clip(((p - e0) * ed).sum(-1) / np.maximum((ed * ed).sum(-1), 1e-9), 0, 1)
        cpt = e0 + t[..., None] * ed
        d2 = np.where(v, ((cpt - p) ** 2).sum(-1), np.inf)
        m = d2.argmin(1)
        r = np.arange(len(m))
        corr = cpt[r, m] - p[r, 0]
        tm = t[r, m][:, None]
        node = self.bnodes[pi]
        ea, eb = self.L[bj, m], self.Ln[bj, m]
        np.add.at(X, node, corr * 0.5)
        np.add.at(X, ea, -corr * 0.5 * (1 - tm))
        np.add.at(X, eb, -corr * 0.5 * tm)
        return np.concatenate([node, ea, eb]), set(self.bowner[pi].tolist()) | set(bj.tolist())


# -------------------------------------------------------------------- drop picker

def occupancy(world):
    """Which grid squares (column, row from the floor) hold the centre of a jelly cell right now."""
    occ = set()
    for b in world.bodies:
        cen = world.X[b.cell_idx + b.off].mean(1)
        for x, y in cen:
            c, r = int((x - LEFT) // CELL), int((FLOOR - y) // CELL)
            if 0 <= c < COLS and r >= 0:
                occ.add((c, r))
    return occ


def pick_drop(occ, kind, rng):
    """Classic heuristic on the approximate grid: low, few holes, flat. Returns (orientation, column)."""
    heights = [max([r + 1 for c, r in occ if c == col], default=0) for col in range(COLS)]
    best = []
    for o in orientations(kind):
        w = max(c for c, _ in o) + 1
        hgt = max(r for _, r in o) + 1
        for c0 in range(COLS - w + 1):
            cells = [(c0 + c, hgt - 1 - r) for c, r in o]  # o is y-down; rows count up from the floor
            base = max(heights[c] - min(rr for cc, rr in cells if cc == c) for c, _ in cells)
            placed = [(c, r + base) for c, r in cells]
            hs = heights[:]
            for c, r in placed:
                hs[c] = max(hs[c], r + 1)
            filled = occ | set(placed)
            holes = sum(1 for c in range(COLS) for r in range(hs[c]) if (c, r) not in filled)
            lines = sum(1 for r in range(max(hs)) if all((c, r) in filled for c in range(COLS)))
            bump = sum(abs(hs[i] - hs[i + 1]) for i in range(COLS - 1))
            score = 0.5 * sum(hs) + 3.5 * holes + 0.35 * bump - 6.0 * lines + rng.random() * 0.8
            best.append((score, o, c0))
    best.sort(key=lambda x: x[0])
    _, o, c0 = best[0]
    return o, c0


# -------------------------------------------------------------------- line clears

def band_fill(world):
    """Fraction of every grid row (counted from the floor) covered by jelly (middle 70% of the row)."""
    sc = 0.25
    w, h = int(COLS * CELL * sc), int((FLOOR - TOP_LIMIT + 3 * CELL) * sc)
    top = FLOOR - h / sc
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    ring = [0, 1, 2, 5, 8, 7, 6, 3]
    for b in world.bodies:
        if not b.landed:
            continue
        for ci in b.cell_idx:
            pts = world.X[ci[ring] + b.off]
            d.polygon([((x - LEFT) * sc, (y - top) * sc) for x, y in pts], fill=255)
    a = np.asarray(img, float) / 255
    rows = []
    for r in range(int((FLOOR - TOP_LIMIT) // CELL) + 1):
        y1, y0 = FLOOR - r * CELL, FLOOR - (r + 1) * CELL
        sl = a[int((y0 - top + 0.15 * CELL) * sc):int((y1 - top - 0.15 * CELL) * sc)]
        rows.append(float(sl.mean()) if sl.size else 0.0)
    return rows


# -------------------------------------------------------------------- simulation

def simulate(seed: int, attempt: int = 0, force: bool = False):
    style = random.Random(seed + 170_000)
    rng = random.Random(seed * 7907 + attempt + 171)
    order = list(range(len(PALETTE)))
    style.shuffle(order)
    world = World()
    frames = []  # (topology version, X copy, pending clear, lines so far)
    snaps = {}
    events, landings, clears = [], [], []
    pending = None  # (row, time it pops)
    lines = 0
    finish = None
    next_spawn, n_spawned = 0.4, 0
    last_kind = None
    max_squash = 0.0
    step = 0
    pop_parts = []
    prng = random.Random(seed)
    while True:
        t = step * DT
        if step % SUB == 0:
            fi = step // SUB
            if world.version not in snaps:
                snaps[world.version] = [(b, b.off) for b in world.bodies]
            frames.append((world.version, world.X.copy(), pending, lines))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > MAX_T:
                if not force:
                    return None
                finish = t
            if finish is None and fi % 3 == 0 and pending is None and world.bodies:
                full = [r for r, f in enumerate(band_fill(world)) if f >= FILL]
                if full:
                    pending = (full[0], t + FLASH)
            if world.bodies and fi % 2 == 0:  # squash: height of each cell against its rest size
                P = world.X[world.cells]
                hgt = P[:, 6:, 1].mean(1) - P[:, :3, 1].mean(1)
                max_squash = max(max_squash, float(1 - hgt.min() / CELL))
        if finish is None and pending is not None and t >= pending[1]:
            row = pending[0]
            y0, y1 = FLOOR - (row + 1) * CELL, FLOOR - row * CELL
            dead = set()
            for k, b in enumerate(world.bodies):
                cen = world.X[b.cell_idx + b.off].mean(1)
                last = lines + 1 >= LINE_GOAL and not b.landed  # the finale also pops a piece still in the air
                for n, (x, y) in enumerate(cen):
                    if last or y0 - 0.1 * CELL <= y <= y1 + 0.1 * CELL:
                        dead.add((k, n))
                        pop_parts.extend(particles_burst(prng, t, float(x), float(y), PALETTE[b.colors[n]], n=16,
                                                         speed=(200, 850), life=(0.5, 1.0), size=(5, 11)))
            world.remove_cells(dead)
            lines += 1
            clears.append((t, row, len(dead)))
            events.append({"t": t, "kind": "boom", "note": lines, "amp": 1.0})
            pending = None
            if lines >= LINE_GOAL:
                finish = t
        if finish is None and t >= next_spawn:
            landed = [world.X[b.off:b.off + len(b.keys), 1].min() for b in world.bodies if b.landed]
            if landed and min(landed) < TOP_LIMIT:
                if not force:
                    return None  # topped out
                finish = t
            kind = rng.choice([k for k in KINDS if k != last_kind])
            last_kind = kind
            o, c0 = pick_drop(occupancy(world), kind, rng)
            b = Body(o, [order[n_spawned % len(order)]] * 4)
            w = (max(c for c, _ in o) + 1) * CELL
            hh = (max(r for _, r in o) + 1) * CELL
            rel = np.array([(gx * H, gy * H) for gx, gy in b.keys]) - (w / 2, hh / 2)
            tilt = rng.uniform(-0.05, 0.05)
            cs, sn = math.cos(tilt), math.sin(tilt)
            rel = np.stack([rel[:, 0] * cs - rel[:, 1] * sn, rel[:, 0] * sn + rel[:, 1] * cs], 1)
            X = rel + (LEFT + c0 * CELL + w / 2 + rng.uniform(-0.12, 0.12) * CELL, SPAWN_Y)
            X[:, 0] = np.clip(X[:, 0], LEFT + 1, RIGHT - 1)
            world.add(b, X, np.tile([0.0, 250.0], (len(X), 1)))
            n_spawned += 1
            next_spawn = t + SPAWN_EVERY
        for _ in world.step():
            landings.append(t)
            events.append({"t": t, "kind": "plop", "note": 2 + len(landings) % 5, "amp": 1.0})
            events.append({"t": t + 0.01, "kind": "hit", "note": len(landings) % 9, "amp": 0.35})
        step += 1

    nf = len(frames)
    events = sorted((e for e in events if e["t"] <= nf / FPS), key=lambda e: e["t"])
    clear_ts = [c[0] for c in clears]

    def chaikin(pts, it=2):
        for _ in range(it):
            q = np.roll(pts, -1, 0)
            pts = np.stack([0.75 * pts + 0.25 * q, 0.25 * pts + 0.75 * q], 1).reshape(-1, 2)
        return pts

    def face(P9, u0, v0, u1, v1, n=3):
        g = P9.reshape(S + 1, S + 1, 2)  # [j][i]

        def f(u, v):
            gx, gy = u * S, v * S
            i, j = min(S - 1, int(gx)), min(S - 1, int(gy))
            fu, fv = gx - i, gy - j
            return (g[j, i] * (1 - fu) * (1 - fv) + g[j, i + 1] * fu * (1 - fv) + g[j + 1, i] * (1 - fu) * fv
                    + g[j + 1, i + 1] * fu * fv)
        pts = [f(u0 + (u1 - u0) * k / n, v0) for k in range(n)]
        pts += [f(u1, v0 + (v1 - v0) * k / n) for k in range(n)]
        pts += [f(u1 - (u1 - u0) * k / n, v1) for k in range(n)]
        pts += [f(u0, v1 - (v1 - v0) * k / n) for k in range(n)]
        return chaikin(np.array(pts))

    def draw(cv, i):
        t = i / FPS
        ver, X, pend, _ = frames[i]
        for c in range(1, COLS):
            x = LEFT + c * CELL
            cv.line([(x, FLOOR - 11 * CELL), (x, FLOOR)], (20, 20, 32), 2)
        for r in range(1, 11):
            y = FLOOR - r * CELL
            cv.line([(LEFT, y), (RIGHT, y)], (20, 20, 32), 2)
        fl_row, fl = None, 0.0
        if pend is not None:
            fl_row = pend[0]
            fl = 0.5 + 0.5 * math.sin((pend[1] - t) * 45)
            y0 = FLOOR - (fl_row + 1) * CELL
            cv.rect(LEFT, y0, RIGHT, y0 + CELL, fill=lerp(BG, WHITE, 0.12 * fl))
        for b, off in snaps.get(ver, []):
            dark = lerp(PALETTE[b.colors[0]], (0, 0, 0), 0.45)
            cv.poly([tuple(p) for p in chaikin(X[b.loop + off])], fill=dark)
            for n, ci in enumerate(b.cell_idx):
                col = PALETTE[b.colors[n]]
                P9 = X[ci + off]
                f = 0.0
                if fl_row is not None:
                    cy = P9[:, 1].mean()
                    if FLOOR - (fl_row + 1.1) * CELL <= cy <= FLOOR - (fl_row - 0.1) * CELL:
                        f = fl
                cv.poly([tuple(p) for p in face(P9, 0.08, 0.08, 0.92, 0.92)], fill=lerp(col, WHITE, f))
                cv.poly([tuple(p) for p in face(P9, 0.18, 0.18, 0.5, 0.42, 2)],
                        fill=lerp(lerp(col, WHITE, 0.45), WHITE, f))
        draw_particles(cv, pop_parts, t, gravity=1400.0)
        cv.line([(LEFT - 10, FLOOR - 11 * CELL), (LEFT - 10, FLOOR + 10), (RIGHT + 10, FLOOR + 10),
                 (RIGHT + 10, FLOOR - 11 * CELL)], (90, 90, 115), 8)

    def overlay(txt, i):
        t = i / FPS
        n = frames[i][3]
        txt(540, 1815, f"LINES  {n} / {LINE_GOAL}", size=64, fill=GREY if n < LINE_GOAL else (255, 230, 90))
        for ct in clear_ts:
            if 0 <= t - ct < 0.8 and ct < finish:
                txt(540, 395, "CLEAR!", size=int(80 * min(1.0, 0.6 + (t - ct) * 4)), fill=WHITE)
        if t >= finish:
            size = int(160 * min(1.0, 0.6 + (t - finish) * 3))
            txt(540, 640, f"{LINE_GOAL} LINES!", size=size, fill=(255, 230, 90))

    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    return LabSim("jelly_blocks", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Soft-body falling blocks: every piece is real jelly physics, squishing and slumping into the "
                  "gaps until the rows fill up and pop.",
                  info={"clears": clears, "landings": landings, "max_squash": max_squash, "spawned": n_spawned,
                        "frames": [(snaps[v], X) for v, X, _, _ in frames[:: FPS // 4]]})


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if len(sim.info["clears"]) != LINE_GOAL:
        return False, "line goal not reached"
    return True, "ok"
