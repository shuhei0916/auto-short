"""Jelly blocks: neon soft-body falling blocks that squish and snap into a perfectly full box.

Every piece is a small lattice of points held in shape by shape matching (each
cell wants to stay a square, the piece wants to keep its outline), so it
squashes when it lands, wobbles and gets squeezed by the pieces that land on it.
Pieces collide as real soft bodies: a point of one piece inside another is
pushed back out to the nearest edge.

A gap-free layout of the box is planned first. Each piece is then dropped from
above its slot and falls freely; nothing steers it. Its starting position, tilt
and speed are found by working the physics backwards by trial: the drop is
tried in a copy of the world from several starts and the one that lands the
piece snugly in its slot is used. No rows are cleared; when the last piece
settles, a wave of light sweeps up the full box: PERFECT FIT.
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
ROWS = 5  # the planned layout fills the box this high
BOX_TOP = FLOOR - 10 * CELL
S = 2  # lattice points per cell side (3x3 points per cell)
H = CELL / S
SUB = 8
DT = 1 / (FPS * SUB)
GRAVITY = 3400.0
SPAWN_Y = 520.0
SPAWN_V = 250.0
V_MAX = 1600.0  # terminal fall speed
TRIES = 24  # drops tried in a copy of the world before each real drop
LOOK_SECS = 2.6
FIT_GOOD = 0.07  # a trial this close to the slot is taken at once
FIT_MAX = 0.2  # if no trial lands the piece within this (in cells), the run is dropped
SPAWN_GAP = 1.6  # after a piece lands, the next one appears
ALPHA_CELL = 0.02  # per substep pull of every cell towards a square: the jelly's stiffness
ALPHA_BODY = 0.003  # per substep pull of the whole piece towards its shape
DAMP = 0.9993
INNER_DAMP = 0.995  # per substep, on motion relative to the piece
FRICTION = 0.15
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
        air = ~self.landed_nodes
        if air.any():  # air drag: a falling piece tops out at V_MAX
            V[air, 1] = np.minimum(V[air, 1], V_MAX)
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
        # internal damping: a piece's wobble (motion relative to the piece itself) dies down, so a
        # landing squishes and jiggles but does not spring the piece back up into the air
        nb = len(self.bodies)
        cnt = np.bincount(self.node_body, minlength=nb)[:, None]
        vm = np.stack([np.bincount(self.node_body, V[:, 0], nb), np.bincount(self.node_body, V[:, 1], nb)], 1) / cnt
        V[:] = vm[self.node_body] + (V - vm[self.node_body]) * INNER_DAMP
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


# -------------------------------------------------------------------- the plan

def _tile(region, rng, budget):
    """Exact cover of `region` (cells as (column, row from the floor)) by tetrominoes, random order."""
    pieces = []
    free = set(region)

    def rec():
        budget[0] -= 1
        if budget[0] < 0:
            return False
        if not free:
            return True
        c0, r0 = min(free, key=lambda q: (q[1], q[0]))
        opts = [(k, o) for k in KINDS for o in orientations(k)]
        rng.shuffle(opts)
        for k, o in opts:
            ac, ar = min(o, key=lambda q: (q[1], q[0]))  # anchor the lowest-leftmost cell on (c0, r0)
            cells = [(c0 + c - ac, r0 + r - ar) for c, r in o]
            if all(q in free for q in cells):
                free.difference_update(cells)
                pieces.append((k, cells))
                if rec():
                    return True
                pieces.pop()
                free.update(cells)
        return False

    return pieces if rec() else None


def _order(pieces, rng):
    """A drop order in which every piece can fall straight down into its slot (or None)."""
    n = len(pieces)
    after = {i: set() for i in range(n)}  # i must come after these
    for i, (_, a) in enumerate(pieces):
        for j, (_, b) in enumerate(pieces):
            if i != j and any(ca == cb and ra > rb for ca, ra in a for cb, rb in b):
                after[i].add(j)
    done, order = set(), []
    while len(order) < n:
        ready = [i for i in range(n) if i not in done and after[i] <= done]
        if not ready:
            return None
        ready.sort(key=lambda i: min(r for _, r in pieces[i][1]))
        i = ready[0] if rng.random() < 0.6 else rng.choice(ready)
        done.add(i)
        order.append(i)
    return [pieces[i] for i in order]


def plan(seed: int, attempt: int = 0):
    """A gap-free layout of the box up to the line, and an order to drop it in."""
    rng = random.Random(seed * 7907 + attempt + 171)
    region = [(c, r) for r in range(ROWS) for c in range(COLS)]
    for _ in range(200):
        pieces = _tile(region, rng, [5000])
        if pieces and len({k for k, _ in pieces}) >= 5:
            ordered = _order(pieces, rng)
            if ordered:
                return [{"kind": k, "cells": sorted(cells)} for k, cells in ordered]
    raise RuntimeError("no plan")


def make_piece(slot, colour, dx=0.0, tilt=0.0, vy=SPAWN_V):
    """A jelly piece shaped like its slot, hanging above it (shifted dx cells, tilted), falling at vy."""
    cmin, rmax = min(c for c, _ in slot), max(r for _, r in slot)
    b = Body([(c - cmin, rmax - r) for c, r in slot], [colour] * 4)
    b.target = np.array([(LEFT + (c + 0.5) * CELL, FLOOR - (r + 0.5) * CELL) for c, r in slot])
    rest = np.array([(gx * H, gy * H) for gx, gy in b.keys]) + (LEFT + cmin * CELL, FLOOR - (rmax + 1) * CELL)
    cen = rest.mean(0)
    cs, sn = math.cos(tilt), math.sin(tilt)
    rel = rest - cen
    rel = np.stack([rel[:, 0] * cs - rel[:, 1] * sn, rel[:, 0] * sn + rel[:, 1] * cs], 1)
    X = rel + (cen[0] + dx * CELL, SPAWN_Y)
    X[:, 0] = np.clip(X[:, 0], LEFT + 1, RIGHT - 1)
    return b, X, np.tile([0.0, vy], (len(X), 1))


def fit_error(world):
    """How far the jelly is from its planned layout, in cells: the worst piece's mean sideways
    offset plus how unevenly its row sits. A whole row sinking together (the stack squashed by its
    own weight) still counts as a perfect fit."""
    cen, tgt = [], []
    owner = []
    for k, b in enumerate(world.bodies):
        cen.append(world.X[b.cell_idx + b.off].mean(1))
        tgt.append(b.target)
        owner += [k] * len(b.cells)
    cen, tgt, owner = np.concatenate(cen), np.concatenate(tgt), np.array(owner)
    d = cen - tgt
    rows = np.round((FLOOR - tgt[:, 1]) / CELL - 0.5).astype(int)
    sink = np.array([np.median(d[rows == r, 1]) for r in rows])
    e = np.hypot(d[:, 0], d[:, 1] - sink)
    return max(float(e[owner == k].mean()) for k in range(len(world.bodies))) / CELL


def try_drop(world, piece, secs=LOOK_SECS):
    """Drop the piece in a copy of the world and see how well everything ends up in its slot."""
    w = world.clone()
    b, X, V = piece
    w.add(copy.copy(b), X, V)
    for _ in range(int(secs / DT)):
        w.step()
    return fit_error(w)


# -------------------------------------------------------------------- simulation

def simulate(seed: int, attempt: int = 0, force: bool = False):
    style = random.Random(seed + 170_000)
    rng = random.Random(seed * 7907 + attempt + 171)
    order = list(range(len(PALETTE)))
    style.shuffle(order)
    world = World()
    frames = []  # (topology version, X copy, pieces landed)
    snaps = {}
    events, landings = [], []
    finish = None
    next_spawn, n_spawned = 0.3, 0
    drops = plan(seed, attempt)
    fits = []
    max_squash = 0.0
    step = 0
    sparks = []
    prng = random.Random(seed)
    while True:
        t = step * DT
        if step % SUB == 0:
            fi = step // SUB
            if world.version not in snaps:
                snaps[world.version] = [(b, b.off) for b in world.bodies]
            frames.append((world.version, world.X.copy(), len(landings)))
            if finish is not None and t >= finish + TAIL:
                break
            if finish is None and t > MAX_T:
                if not force:
                    return None
                finish = t
            all_down = world.bodies and all(b.landed for b in world.bodies)
            if (finish is None and n_spawned == len(drops) and all_down and t - landings[-1] >= SETTLE):
                finish = t
                events.append({"t": t, "kind": "boom", "note": 0, "amp": 1.0})
            if world.bodies and fi % 2 == 0:  # squash: height of each cell against its rest size
                P = world.X[world.cells]
                hgt = P[:, 6:, 1].mean(1) - P[:, :3, 1].mean(1)
                max_squash = max(max_squash, float(1 - hgt.min() / CELL))
        waiting = any(not b.landed for b in world.bodies)
        if finish is None and not waiting and t >= next_spawn and n_spawned < len(drops):
            # work the physics backwards by trial: drop the piece in a copy of the world from a few
            # starting positions, angles and speeds, and use the one that lands snugly in its slot.
            # The real drop then falls freely, exactly as in the trial.
            slot = drops[n_spawned]["cells"]
            colour = order[n_spawned % len(order)]
            best = None
            for k in range(TRIES):
                if k == 0:
                    dx, tilt, vy = 0.0, 0.0, SPAWN_V
                else:
                    dx, tilt, vy = rng.uniform(-0.7, 0.7), rng.uniform(-0.15, 0.15), rng.uniform(0, 700)
                piece = make_piece(slot, colour, dx, tilt, vy)
                err = try_drop(world, piece)
                if best is None or err < best[0]:
                    best = (err, piece)
                if err < FIT_GOOD:
                    break
            if best[0] > FIT_MAX and not force:
                return None  # no way found to drop this piece snugly
            b, X, V = best[1]
            world.add(b, X, V)
            b.spawn_t = t
            fits.append(best[0])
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
        # the box
        lc.line([(LEFT - 10, BOX_TOP), (LEFT - 10, FLOOR + 10), (RIGHT + 10, FLOOR + 10), (RIGHT + 10, BOX_TOP)],
                (110, 120, 255), 6)
        md.line([((LEFT - 10) * SS, BOX_TOP * SS), ((LEFT - 10) * SS, (FLOOR + 10) * SS),
                 ((RIGHT + 10) * SS, (FLOOR + 10) * SS), ((RIGHT + 10) * SS, BOX_TOP * SS)], fill=255, width=6 * SS)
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
        pct = int(100 * frames[i][2] / len(drops))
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
                  info={"plan": drops, "fits": fits, "fit_end": fit_error(world), "landings": landings, "max_squash": max_squash, "spawned": n_spawned,
                        "frames": [(snaps[v], X) for v, X, _ in frames[:: FPS // 4]],
                        "all_frames": [(snaps[v], X) for v, X, _ in frames]},
                  bg=bg)


def quality_ok(sim):
    ok = length_ok(sim, 18, 38)
    if not ok[0]:
        return ok
    if max(sim.info["fits"]) > FIT_MAX or sim.info["fit_end"] > FIT_MAX:
        return False, "a piece did not end up in its slot"
    return True, "ok"
