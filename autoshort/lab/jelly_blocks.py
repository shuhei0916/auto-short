"""Jelly blocks: neon soft-body falling blocks that slowly squish and slump into a full board.

Nothing is placed on a grid. Every piece is a small lattice of points held in
shape by shape matching (each cell wants to stay a square, the piece wants to
keep its outline), so it squashes when it lands, sags over gaps, bulges into
holes and gets squeezed by the pieces that land on it. Pieces collide as real
soft bodies: a point of one piece inside another is pushed back out to the
nearest edge. A drop picker aims each new piece at the low spots.

Pieces fall freely; nothing steers them after they are dropped. No rows are
cleared: the goal is a box filled to the line without gaps. Many runs are
simulated and only one where the jelly ends up filling the box is kept. When the bottom rows are full
of jelly, a wave of light sweeps up the board: PERFECT FIT.
"""
from __future__ import annotations

import copy
import math
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from . import length_ok
from .base import FPS, GREY, SS, WHITE, Canvas, LabSim, draw_particles, lerp, particles_burst

COLS = 8
CELL = 112.0
LEFT = (1080 - COLS * CELL) / 2
RIGHT = LEFT + COLS * CELL
FLOOR = 1690.0
ROWS = 5  # fill the box up to this line
FILL_LINE = FLOOR - ROWS * CELL
BOX_TOP = FLOOR - 10 * CELL
S = 2  # lattice points per cell side (3x3 points per cell)
H = CELL / S
SUB = 8
DT = 1 / (FPS * SUB)
GRAVITY = 3400.0
SPAWN_Y = 520.0
SPAWN_V = 250.0
LOOKAHEAD = 6  # drops tried in a copy of the world before each real drop
SPAWN_GAP = 1.25  # after a piece lands, the next one appears
ALPHA_CELL = 0.02  # per substep pull of every cell towards a square: the jelly's stiffness
ALPHA_BODY = 0.003  # per substep pull of the whole piece towards its shape
DAMP = 0.9993
FRICTION = 0.15
ROW_FULL = 0.8  # every row up to the line at least this full of jelly...
MEAN_FULL = 0.9  # ...and on average this full: the board is done
OVER_MAX = 0.75  # no cell centre may sit more than this far above the line at the end
SETTLE = 0.5  # seconds after the last landing before the finish is checked
TAIL = 3.4
MAX_T = 36.0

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
HOOKS = ["CAN JELLY BLOCKS FILL THE BOX?", "WAIT FOR THE PERFECT FIT", "SOFT BLOCKS, REAL PHYSICS"]
TITLES = ["Soft jelly blocks squish into a perfect fit", "Can soft-body blocks fill the box perfectly?",
          "Neon jelly blocks: real soft-body physics"]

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
        self.land_t = None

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
        self.landed_nodes = np.concatenate([np.full(len(b.keys), b.landed) for b in self.bodies])
        self.version += 1

    def add(self, body, X, V):
        self.bodies.append(body)
        self.rebuild(np.concatenate([self.X, X]), np.concatenate([self.V, V]))

    def clone(self):
        w = World()
        w.bodies = [copy.copy(b) for b in self.bodies]
        if w.bodies:
            w.rebuild(self.X.copy(), self.V.copy())
        return w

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
            self.landed_nodes[self.node_body == k] = True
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
    """Classic heuristic on the approximate grid: low, few holes, flat, under the line.

    Returns (orientation, column, score)."""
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
            bump = sum(abs(hs[i] - hs[i + 1]) for i in range(COLS - 1))
            over = sum(1 for _, r in placed if r >= ROWS)
            score = 0.5 * sum(hs) + 3.5 * holes + 0.35 * bump + 30.0 * over + rng.random() * 0.5
            best.append((score, o, c0, over))
    best.sort(key=lambda x: x[0])
    return best[0]


def candidates(occ, kinds, rng, k):
    """The k best-looking (kind, orientation, column) drops by the grid heuristic."""
    out = []
    for kind in kinds:
        heights = [max([r + 1 for c, r in occ if c == col], default=0) for col in range(COLS)]
        for o in orientations(kind):
            w = max(c for c, _ in o) + 1
            hgt = max(r for _, r in o) + 1
            for c0 in range(COLS - w + 1):
                cells = [(c0 + c, hgt - 1 - r) for c, r in o]
                base = max(heights[c] - min(rr for cc, rr in cells if cc == c) for c, _ in cells)
                placed = [(c, r + base) for c, r in cells]
                hs = heights[:]
                for c, r in placed:
                    hs[c] = max(hs[c], r + 1)
                filled = occ | set(placed)
                holes = sum(1 for c in range(COLS) for r in range(hs[c]) if (c, r) not in filled)
                bump = sum(abs(hs[i] - hs[i + 1]) for i in range(COLS - 1))
                over = sum(1 for _, r in placed if r >= ROWS)
                score = 0.5 * sum(hs) + 3.5 * holes + 0.35 * bump + 30.0 * over + rng.random() * 0.3
                out.append((score, kind, o, c0))
    out.sort(key=lambda x: x[0])
    return out[:k]


def make_piece(o, c0, colour, tilt, jitter):
    b = Body(o, [colour] * 4)
    w = (max(c for c, _ in o) + 1) * CELL
    hh = (max(r for _, r in o) + 1) * CELL
    rel = np.array([(gx * H, gy * H) for gx, gy in b.keys]) - (w / 2, hh / 2)
    cs, sn = math.cos(tilt), math.sin(tilt)
    rel = np.stack([rel[:, 0] * cs - rel[:, 1] * sn, rel[:, 0] * sn + rel[:, 1] * cs], 1)
    X = rel + (LEFT + c0 * CELL + w / 2 + jitter * CELL, SPAWN_Y)
    X[:, 0] = np.clip(X[:, 0], LEFT + 1, RIGHT - 1)
    return b, X, np.tile([0.0, SPAWN_V], (len(X), 1))


def gaps(world):
    """How badly the jelly fills the box: empty area under the surface plus jelly above the line."""
    sc = 0.125
    w, h = int(COLS * CELL * sc), int((ROWS + 3) * CELL * sc)
    top = FLOOR - h / sc
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    ring = [0, 1, 2, 5, 8, 7, 6, 3]
    for b in world.bodies:
        for ci in b.cell_idx:
            pts = world.X[ci[ring] + b.off]
            d.polygon([((x - LEFT) * sc, (y - top) * sc) for x, y in pts], fill=255)
    a = np.asarray(img) > 127
    line = int((FILL_LINE - top) * sc)
    has = a.any(0)
    first = np.where(has, a.argmax(0), h)
    below = np.arange(h)[:, None] >= first[None, :]
    holes = float((below & ~a).sum())
    over = float(a[:line].sum())
    return (holes + 3.0 * over) / (CELL * sc) ** 2  # in cells


def lookahead(world, b, X, V, secs=1.3):
    w = world.clone()
    w.add(copy.copy(b), X, V)
    for _ in range(int(secs / DT)):
        w.step()
    return gaps(w)


def row_fill(world):
    """Fraction of each grid row up to the line (counted from the floor) covered by settled jelly."""
    sc = 0.25
    w, h = int(COLS * CELL * sc), int((ROWS + 1) * CELL * sc)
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
    for r in range(ROWS):
        y1, y0 = FLOOR - r * CELL, FLOOR - (r + 1) * CELL
        sl = a[int((y0 - top + 0.15 * CELL) * sc):int((y1 - top - 0.15 * CELL) * sc)]
        rows.append(float(sl.mean()))
    return rows


# -------------------------------------------------------------------- simulation

def simulate(seed: int, attempt: int = 0, force: bool = False):
    style = random.Random(seed + 170_000)
    rng = random.Random(seed * 7907 + attempt + 171)
    order = list(range(len(PALETTE)))
    style.shuffle(order)
    world = World()
    frames = []  # (topology version, X copy, fill per row)
    snaps = {}
    events, landings = [], []
    finish = None
    next_spawn, n_spawned = 0.3, 0
    last_kind = None
    max_squash = 0.0
    fill = [0.0] * ROWS
    step = 0
    sparks = []
    prng = random.Random(seed)
    while True:
        t = step * DT
        if step % SUB == 0:
            fi = step // SUB
            if world.version not in snaps:
                snaps[world.version] = [(b, b.off) for b in world.bodies]
            if fi % 3 == 0 and world.bodies:
                fill = row_fill(world)
            frames.append((world.version, world.X.copy(), list(fill)))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and (t > MAX_T or n_spawned > 18):
                if not force:
                    return None
                finish = t
            all_down = world.bodies and all(b.landed for b in world.bodies)
            if (finish is None and all_down and landings and t - landings[-1] >= SETTLE
                    and min(fill) >= ROW_FULL and sum(fill) / ROWS >= MEAN_FULL):
                top = min(float(world.X[b.cell_idx + b.off].mean(1)[:, 1].min()) for b in world.bodies)
                if top < FILL_LINE - OVER_MAX * CELL and not force:
                    return None  # full, but a piece sticks out over the line: not a clean finish
                finish = t
                events.append({"t": t, "kind": "boom", "note": 0, "amp": 1.0})
            if world.bodies and fi % 2 == 0:  # squash: height of each cell against its rest size
                P = world.X[world.cells]
                hgt = P[:, 6:, 1].mean(1) - P[:, :3, 1].mean(1)
                max_squash = max(max_squash, float(1 - hgt.min() / CELL))
        waiting = any(not b.landed for b in world.bodies)
        if finish is None and not waiting and t >= next_spawn:
            cen_y = [float(world.X[b.cell_idx + b.off].mean(1)[:, 1].min()) for b in world.bodies]
            if cen_y and min(cen_y) < FILL_LINE - OVER_MAX * CELL:
                if not force:
                    return None  # piled too high: not a clean fill
                finish = t
            elif (lambda f: min(f) < ROW_FULL or sum(f) / ROWS < MEAN_FULL)(row_fill(world)):
                # look ahead: try the best-looking drops in a copy of the world, keep the one that
                # leaves the fewest gaps. Once dropped, the piece falls freely.
                tilt, jitter = rng.uniform(-0.05, 0.05), rng.uniform(-0.1, 0.1)
                colour = order[n_spawned % len(order)]
                best = None
                for _, kind, o, c0 in candidates(occupancy(world), [k for k in KINDS if k != last_kind], rng,
                                                 LOOKAHEAD):
                    trial = make_piece(o, c0, colour, tilt, jitter)
                    g = lookahead(world, *trial)
                    if best is None or g < best[0]:
                        best = (g, kind, trial)
                _, last_kind, (b, X, V) = best
                world.add(b, X, V)
                b.spawn_t = t
                n_spawned += 1
        for k in world.step():
            b = world.bodies[k]
            b.land_t = t
            landings.append(t)
            next_spawn = t + SPAWN_GAP
            events.append({"t": t, "kind": "plop", "note": 2 + len(landings) % 5, "amp": 1.0})
            events.append({"t": t + 0.01, "kind": "hit", "note": len(landings) % 9, "amp": 0.3})
            P = world.X[b.off:b.off + len(b.keys)]
            bot = P[P[:, 1] > P[:, 1].max() - 20]
            for x, y in bot[:: max(1, len(bot) // 4)]:
                sparks.extend(particles_burst(prng, t, float(x), float(y), lerp(PALETTE[b.colors[0]], WHITE, 0.4),
                                              n=5, speed=(80, 320), life=(0.3, 0.6), size=(2, 5)))
        step += 1

    nf = len(frames)
    events = sorted((e for e in events if e["t"] <= nf / FPS), key=lambda e: e["t"])
    for k in range(8):  # the light wave climbs the rows
        events.append({"t": finish + 0.12 + k * 0.09, "kind": "tick", "note": 7 + k, "amp": 0.6})
    events.sort(key=lambda e: e["t"])

    # ---------------------------------------------------------------- neon drawing
    srng = random.Random(seed + 5)
    stars = [(srng.uniform(0, 1080), srng.uniform(0, 1920), srng.uniform(8, 30), srng.uniform(1.2, 3.2),
              srng.uniform(0, math.tau), srng.choice(PALETTE)) for _ in range(70)]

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

    def bg(i):
        return (8, 6, 22)

    def draw(cv, i):
        t = i / FPS
        ver, X, _ = frames[i]
        img = cv.img
        size = img.size
        # background: drifting motes of light
        for x, y, sp, r, ph, col in stars:
            yy = (y - sp * t) % 1920
            tw = 0.25 + 0.2 * math.sin(t * 1.7 + ph)
            cv.circle(x + 12 * math.sin(t * 0.6 + ph), yy, r, lerp((8, 6, 22), col, tw))
        # the neon layer: everything here also glows
        layer = Image.new("RGB", size, (0, 0, 0))
        mask = Image.new("L", size, 0)
        lc = Canvas(layer)
        md = ImageDraw.Draw(mask)

        def poly(pts, fill):
            pts = [(float(x) * SS, float(y) * SS) for x, y in pts]
            lc.d.polygon(pts, fill=fill)
            md.polygon(pts, fill=255)

        for c in range(1, COLS):
            x = LEFT + c * CELL
            cv.line([(x, BOX_TOP), (x, FLOOR)], (20, 18, 48), 2)
        for r in range(1, 10):
            y = FLOOR - r * CELL
            cv.line([(LEFT, y), (RIGHT, y)], (20, 18, 48), 2)
        wave = (t - finish) * 1300 if t >= finish else None
        done = min(1.0, max(0.0, (t - finish - 0.9) / 0.4)) if t >= finish else 0.0
        for b, off in snaps.get(ver, []):
            col = PALETTE[b.colors[0]]
            flash = 0.0
            lt = getattr(b, "land_t", None)
            if lt is not None and 0 <= t - lt < 0.5:
                flash = 1 - (t - lt) / 0.5
            pulse = done * (0.55 + 0.25 * math.sin((t - finish) * 6))
            glow_c = lerp(col, WHITE, 0.15 + 0.5 * flash + 0.3 * pulse)
            outline = chaikin(X[b.loop + off])
            poly(outline, lerp((0, 0, 0), col, 0.85))
            for n, ci in enumerate(b.cell_idx):
                P9 = X[ci + off]
                w = 0.0
                if wave is not None:
                    cy = FLOOR - P9[:, 1].mean()
                    w = max(0.0, 1 - abs(cy - wave) / 150)
                inner = lerp(lerp((0, 0, 0), col, 0.5 + 0.3 * flash + 0.3 * pulse), WHITE, 0.85 * w)
                poly(face(P9, 0.10, 0.10, 0.90, 0.90), lerp(glow_c, WHITE, w))
                poly(face(P9, 0.2, 0.2, 0.8, 0.8), inner)
                poly(face(P9, 0.26, 0.24, 0.48, 0.36, 2), lerp(col, WHITE, 0.55 + 0.4 * w))
        draw_particles(lc, sparks, t, bg=(0, 0, 0), gravity=600.0)
        # box and the fill line
        lc.line([(LEFT - 10, BOX_TOP), (LEFT - 10, FLOOR + 10), (RIGHT + 10, FLOOR + 10), (RIGHT + 10, BOX_TOP)],
                (110, 120, 255), 6)
        md.line([((LEFT - 10) * SS, BOX_TOP * SS), ((LEFT - 10) * SS, (FLOOR + 10) * SS),
                 ((RIGHT + 10) * SS, (FLOOR + 10) * SS), ((RIGHT + 10) * SS, BOX_TOP * SS)], fill=255, width=6 * SS)
        lit = done > 0
        for k in range(16):
            x0 = LEFT + k * (RIGHT - LEFT) / 16
            seg = [(x0 + 6, FILL_LINE), (x0 + (RIGHT - LEFT) / 16 - 6, FILL_LINE)]
            lc.line(seg, (255, 230, 90) if lit else (90, 90, 150), 4)
            md.line([(x * SS, y * SS) for x, y in seg], fill=255, width=4 * SS)
        small = layer.resize((size[0] // 8, size[1] // 8), Image.BILINEAR)
        glow = small.filter(ImageFilter.GaussianBlur(5)).resize(size, Image.BILINEAR)
        glow = ImageEnhance.Brightness(glow).enhance(1.6 + 1.2 * done)
        img.paste(ImageChops.add(img, glow), (0, 0))
        img.paste(layer, (0, 0), mask)
        if wave is not None and wave < (ROWS + 1) * CELL:
            y = FLOOR - wave
            cv.line([(LEFT, y), (RIGHT, y)], WHITE, 6)

    def overlay(txt, i):
        t = i / FPS
        fill_now = frames[i][2]
        pct = min(99, int(100 * sum(fill_now) / ROWS / MEAN_FULL))  # 100% only once the board is done
        if t >= finish:
            pct = 100
            size = int(140 * min(1.0, 0.6 + (t - finish - 0.5) * 3)) if t >= finish + 0.5 else 0
            if size:
                txt(540, 700, "PERFECT FIT!", size=size, fill=(255, 230, 90))
        txt(540, 1815, f"FILLED  {pct}%", size=64, fill=(255, 230, 90) if t >= finish else GREY)

    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    return LabSim("jelly_blocks", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Neon soft-body falling blocks: every piece is real jelly physics, drifting down, squishing and "
                  "slumping into the gaps until the box is perfectly full.",
                  info={"landings": landings, "max_squash": max_squash, "spawned": n_spawned, "fill": fill,
                        "frames": [(snaps[v], X) for v, X, _ in frames[:: FPS // 4]]},
                  bg=bg)


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    f = sim.info["fill"]
    if min(f) < ROW_FULL or sum(f) / ROWS < MEAN_FULL:
        return False, "board not filled"
    return True, "ok"
