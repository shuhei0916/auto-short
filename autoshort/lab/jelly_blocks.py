"""Jelly blocks: soft-body falling blocks that squish, wobble and end in one big 4-line clear.

Every piece is a spring-mass mesh (a lattice of points joined by springs, with
internal pressure that keeps its area), so a piece that lands splats, bulges
sideways and wobbles back, and the impact runs down through the stack. The
stacking itself is planned on a grid so the finale is exact: the bottom four rows
are filled around one open well, a few pieces settle on top, then the long piece
drops into the well and all four rows pop. Everything above falls and splats.
"""
from __future__ import annotations

import math
import random

import numpy as np

from . import length_ok
from .base import BG, FPS, GREY, WHITE, LabSim, draw_particles, lerp, particles_burst

COLS = 8
CELL = 112.0
LEFT = (1080 - COLS * CELL) / 2
RIGHT = LEFT + COLS * CELL
FLOOR = 1690.0
S = 3  # lattice points per cell side: the mesh resolution
SUB = 10
G_FALL = 4200.0
G_CASCADE = 2600.0  # what is left after the clear drops a little gentler
V_MAX = 2000.0  # terminal speed of a falling piece
HOVER = 0.75
GAP = 0.35
WAIT = 1.1  # extra suspense before the long piece
SPAWN_Y = 560.0
CLEAR_DELAY = 0.55  # landing of the long piece -> the rows pop
TAIL = 3.2
EXTRA = (2, 3)  # pieces that rest on top and fall after the clear

# mesh physics, per unit mass (px, s)
K_SPRING, C_SPRING = 9000.0, 6.0
K_PRESS = 16000.0
K_FALL, C_FALL = 2600.0, 70.0  # a falling piece follows its path closely
K_REST, C_REST = 150.0, 4.0  # a settled piece is only loosely held in its slot
G_REST = 900.0
MIN_STRAIN = 0.7  # no spring is ever squeezed below this fraction of its length

SHAPES = {
    "I": [(0, 0), (1, 0), (2, 0), (3, 0)],
    "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "T": [(0, 0), (1, 0), (2, 0), (1, 1)],
    "S": [(0, 0), (1, 0), (1, 1), (2, 1)],
    "Z": [(1, 0), (2, 0), (0, 1), (1, 1)],
    "L": [(0, 0), (1, 0), (2, 0), (2, 1)],
    "J": [(0, 0), (1, 0), (2, 0), (0, 1)],
}
KINDS = list(SHAPES)
PALETTE = [(255, 80, 90), (255, 150, 50), (255, 215, 60), (80, 220, 110), (60, 215, 235), (80, 130, 255),
           (200, 100, 255)]
HOOKS = ["WAIT FOR THE 4 LINES", "SOFT BLOCKS, ONE BIG CLEAR", "JELLY BLOCKS: WAIT FOR IT"]
TITLES = ["Jelly blocks squish into a 4-line clear", "Soft-body falling blocks - wait for the big clear",
          "What if falling blocks were made of jelly?"]


def _norm(cells):
    mc, mr = min(c for c, _ in cells), min(r for _, r in cells)
    return tuple(sorted((c - mc, r - mr) for c, r in cells))


def orientations(kind):
    out, cells = [], SHAPES[kind]
    for _ in range(4):
        n = _norm(cells)
        if n not in out:
            out.append(n)
        cells = [(r, -c) for c, r in cells]
    return out


def hard_drop(board, cells):
    """Drop a shape straight down from the top onto the board; return where it rests."""
    cells = [(c, r + 100) for c, r in cells]
    while all(r > 0 and (c, r - 1) not in board for c, r in cells):
        cells = [(c, r - 1) for c, r in cells]
    return sorted(cells)


def full_rows(board):
    rows = sorted({r for _, r in board})
    return [r for r in rows if all((c, r) in board for c in range(COLS))]


def _tile(region, rng, budget):
    """Exact cover of `region` by tetrominoes (backtracking), random piece order."""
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
            # anchor the shape's first cell (lowest row, leftmost) on (c0, r0)
            ac, ar = min(o, key=lambda q: (q[1], q[0]))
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
    """A drop order in which every piece falls straight into its slot (or None)."""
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
    rng = random.Random(seed * 7907 + attempt + 170)
    for _ in range(200):
        well = rng.choice([0, COLS - 1, rng.randrange(COLS)])
        region = [(c, r) for r in range(4) for c in range(COLS) if c != well]
        pieces = _tile(region, rng, [4000])
        if not pieces:
            continue
        ordered = _order(pieces, rng)
        if not ordered:
            continue
        board = {q for _, cells in ordered for q in cells}
        extra = []
        for _ in range(rng.choice(EXTRA)):
            for _ in range(50):
                k = rng.choice(KINDS)
                o = rng.choice(orientations(k))
                w = max(c for c, _ in o) + 1
                c0 = rng.randrange(COLS - w + 1)
                cells = hard_drop(board, [(c + c0, r) for c, r in o])
                if all(c != well for c, _ in cells) and max(r for _, r in cells) <= 6:
                    board |= set(cells)
                    extra.append((k, cells))
                    break
        drops = [{"kind": k, "cells": sorted(cells)} for k, cells in ordered + extra]
        drops.append({"kind": "I", "cells": [(well, r) for r in range(4)]})
        for d in drops:
            d["turns"] = 0 if d["kind"] == "O" else rng.choice([1, 1, 2, -1])
        drops[-1]["turns"] = 1  # the long piece hangs flat, then swings upright
        return {"well": well, "drops": drops}
    raise RuntimeError("no plan")


# ---------------------------------------------------------------- soft bodies

def lattice_xy(gx, gy):
    return LEFT + gx * CELL / S, FLOOR - gy * CELL / S


class Body:
    """One connected jelly piece. Its lattice is in global grid units at its slot."""

    _uid = 0

    def __init__(self, kind, cells, color_kind):
        Body._uid += 1
        self.uid = Body._uid
        self.kind = kind
        self.color_kind = color_kind
        self.cells = sorted(cells)
        keys = set()
        for c, r in self.cells:
            for i in range(S + 1):
                for j in range(S + 1):
                    keys.add((c * S + i, r * S + j))
        self.keys = sorted(keys)
        self.index = {k: n for n, k in enumerate(self.keys)}
        rest = np.array([lattice_xy(*k) for k in self.keys])
        bx0, by0 = min(c for c, _ in self.cells), min(r for _, r in self.cells)
        bx1, by1 = max(c for c, _ in self.cells) + 1, max(r for _, r in self.cells) + 1
        self.center = np.array(lattice_xy((bx0 + bx1) * S / 2, (by0 + by1) * S / 2))
        self.local = rest - self.center
        self.rest = rest
        self.height = (by1 - by0) * CELL
        # springs: sides and diagonals of every small square
        sp = set()
        for c, r in self.cells:
            for i in range(S):
                for j in range(S):
                    a, b = (c * S + i, r * S + j), (c * S + i + 1, r * S + j)
                    d, e = (c * S + i, r * S + j + 1), (c * S + i + 1, r * S + j + 1)
                    for p, q in ((a, b), (a, d), (b, e), (d, e), (a, e), (b, d)):
                        sp.add((min(p, q), max(p, q)))
        self.springs = np.array([(self.index[p], self.index[q]) for p, q in sorted(sp)])
        self.loop = self._outline()
        self.area0 = self._area(rest[self.loop])
        self.state = None  # function t -> (dx, dy, theta); None once settled
        self.land_t = None

    def _outline(self):
        cs = set(self.cells)
        nxt = {}
        for c, r in self.cells:
            sides = [((c, r), (1, 0), (c, r - 1)), ((c + 1, r), (0, 1), (c + 1, r)),
                     ((c + 1, r + 1), (-1, 0), (c, r + 1)), ((c, r + 1), (0, -1), (c - 1, r))]
            for (sx, sy), (ux, uy), nb in sides:
                if nb in cs:
                    continue
                for k in range(S):
                    p = (sx * S + ux * k, sy * S + uy * k)
                    nxt[p] = (sx * S + ux * (k + 1), sy * S + uy * (k + 1))
        start = min(nxt)
        loop, p = [start], nxt[start]
        while p != start:
            loop.append(p)
            p = nxt[p]
        return np.array([self.index[p] for p in loop])

    @staticmethod
    def _area(pts):
        x, y = pts[:, 0], pts[:, 1]
        return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))

    def target(self, t):
        if self.state is None:
            return self.rest
        dx, dy, th = self.state(t)
        c, s = math.cos(th), math.sin(th)
        rot = self.local @ np.array([[c, s], [-s, c]])
        return rot + self.center + (dx, dy)


def _ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def _fall_time(dy0, v0=150.0, g=G_FALL):
    """Time to fall from dy0 (<0, above the slot) to 0 under g, capped at V_MAX."""
    d = -dy0
    t_cap = (V_MAX - v0) / g
    d_cap = v0 * t_cap + 0.5 * g * t_cap * t_cap
    if d <= d_cap:
        return (-v0 + math.sqrt(v0 * v0 + 2 * g * d)) / g
    return t_cap + (d - d_cap) / V_MAX


def _fall_dy(dy0, tau, v0=150.0, g=G_FALL):
    t_cap = (V_MAX - v0) / g
    if tau <= t_cap:
        return dy0 + v0 * tau + 0.5 * g * tau * tau
    return dy0 + v0 * t_cap + 0.5 * g * t_cap * t_cap + V_MAX * (tau - t_cap)


def drop_path(body, t0, x_from, turns, hover):
    """Hover (slide across, turn), then fall into the slot. Returns (state fn, landing time, turn times)."""
    dy_h = SPAWN_Y - body.center[1]
    dx0 = x_from - body.center[0]
    v_h = 60.0
    dy1 = dy_h + v_h * hover
    t1 = t0 + hover
    t_land = t1 + _fall_time(dy1, v_h)
    n_turns = abs(turns)
    turn_ts = [t0 + 0.12 + k * 0.22 for k in range(n_turns)]
    th0 = -turns * math.pi / 2
    sgn = 1 if turns > 0 else -1

    def state(t):
        if t < t1:
            e = _ease((t - t0 - 0.15) / (hover - 0.25))
            th = th0 + sgn * sum(_ease((t - ts) / 0.14) for ts in turn_ts) * math.pi / 2
            return dx0 * (1 - e), dy_h + v_h * (t - t0), th
        if t < t_land:
            return 0.0, min(0.0, _fall_dy(dy1, t - t1, v_h)), 0.0
        return 0.0, 0.0, 0.0

    return state, t_land, turn_ts


def simulate(seed: int, attempt: int = 0):
    style = random.Random(seed + 170_000)
    rng = random.Random(seed * 31 + attempt)
    pl = plan(seed, attempt)
    drops = pl["drops"]
    order = list(range(len(PALETTE)))
    style.shuffle(order)
    colors = {i: PALETTE[order[i]] for i in range(len(PALETTE))}  # by drop: neighbours differ

    # schedule every drop
    t = 0.45
    schedule = []
    for n, d in enumerate(drops):
        last = n == len(drops) - 1
        hover = HOVER + (WAIT if last else 0.0)
        schedule.append((t, hover))
        b = Body(d["kind"], d["cells"], d["kind"])
        _, t_land, _ = drop_path(b, t, 540.0, d["turns"], hover)
        t = t_land + GAP
    events = []
    landings, turns_all = [], []

    bodies: list[Body] = []
    P = np.zeros((0, 2))
    V = np.zeros((0, 2))
    topo = {}

    def rebuild():
        """Recreate the global node arrays after bodies appear, settle, split or vanish."""
        nonlocal P, V
        old = {(b.uid, k): i for b, off in topo.get("offsets", []) for k, i in
               ((k, off + n) for n, k in enumerate(b.keys))}
        offsets, n0 = [], 0
        for b in bodies:
            offsets.append((b, n0))
            n0 += len(b.keys)
        newP, newV = np.zeros((n0, 2)), np.zeros((n0, 2))
        for b, off in offsets:
            src = getattr(b, "src", None)
            for n, k in enumerate(b.keys):
                key = (b.uid, k) if src is None else (src[0], (k[0], k[1] + src[1]))
                if key in old:
                    newP[off + n] = P[old[key]]
                    newV[off + n] = V[old[key]]
                else:
                    newP[off + n] = b.init_p[n]
                    newV[off + n] = b.init_v[n]
            b.src = None
        P, V = newP, newV
        springs = [b.springs + off for b, off in offsets]
        topo["offsets"] = offsets
        topo["springs"] = np.concatenate(springs) if springs else np.zeros((0, 2), int)
        sp = topo["springs"]
        allrest = np.concatenate([b.rest for b in bodies]) if bodies else np.zeros((0, 2))
        topo["L0"] = np.linalg.norm(allrest[sp[:, 1]] - allrest[sp[:, 0]], axis=1) if len(sp) else np.zeros(0)
        topo["loops"] = [(b, b.loop + off) for b, off in offsets]
        # contacts between settled pieces: coincident lattice points of different pieces
        owner = {}
        for b in bodies:
            if b.state is None:
                for c, r in b.cells:
                    owner[(c, r)] = b
        at = {}
        for b, off in offsets:
            if b.state is None:
                for n, k in enumerate(b.keys):
                    at.setdefault(k, []).append((b, off + n))
        ca, cb, cn = [], [], []
        for (gx, gy), lst in at.items():
            if len(lst) < 2:
                continue
            for x in range(len(lst)):
                for y in range(x + 1, len(lst)):
                    (ba, ia), (bb, ib) = lst[x], lst[y]
                    da, db = np.zeros(2), np.zeros(2)
                    for ox, oy in ((-1, -1), (0, -1), (-1, 0), (0, 0)):
                        sx, sy = gx + ox, gy + oy
                        own = owner.get((sx // S, sy // S)) if sx >= 0 and sy >= 0 else None
                        v = np.array([ox + 0.5, -(oy + 0.5)])
                        if own is ba:
                            da += v
                        elif own is bb:
                            db += v
                    nrm = db - da
                    ln = np.linalg.norm(nrm)
                    if ln > 1e-9:
                        ca.append(ia)
                        cb.append(ib)
                        cn.append(nrm / ln)
        topo["ca"], topo["cb"] = np.array(ca, int), np.array(cb, int)
        topo["cn"] = np.array(cn).reshape(-1, 2)
        topo["settled"] = np.concatenate([np.full(len(b.keys), b.state is None) for b in bodies]) \
            if bodies else np.zeros(0, bool)
        topo["version"] = topo.get("version", 0) + 1
        topo["draw"] = [(b, off) for b, off in offsets]

    def spawn(n, t0):
        d = drops[n]
        b = Body(d["kind"], d["cells"], n % len(PALETTE))
        start, hover = schedule[n]
        rmax = float(np.max(np.linalg.norm(b.local, axis=1))) + 8
        lo, hi = LEFT + rmax, RIGHT - rmax
        x_from = min(hi, max(lo, b.center[0] + rng.uniform(-1.6, 1.6) * CELL)) if lo < hi else 540.0
        b.state, b.land_t, tts = drop_path(b, start, x_from, d["turns"], hover)
        for tt in tts:
            events.append({"t": tt, "kind": "tick", "note": 7 + n % 3, "amp": 0.5})
        b.init_p = b.target(t0)
        b.init_v = (b.target(t0 + 1e-3) - b.init_p) / 1e-3
        bodies.append(b)
        rebuild()
        return b

    nf_cap = int(40 * FPS)
    dt = 1 / (FPS * SUB)
    frames = []  # (version, P snapshot)
    versions = {}
    extent, squash = [], 0.0
    next_drop, clear_t, cleared, finish = 0, None, [], None
    falling_after = []
    watch = None  # (body, until) for the squash measurement
    step = 0
    while True:
        t = step * dt
        if step % SUB == 0:
            fi = step // SUB
            if fi >= nf_cap:
                return None
            if topo.get("version") not in versions:
                versions[topo.get("version")] = [(b, off) for b, off in topo.get("draw", [])]
            frames.append((topo.get("version"), P.copy()))
            st = topo.get("settled")
            if st is not None and st.any():
                sp_ = P[st]
                extent.append((float(sp_[:, 0].min()), float(sp_[:, 0].max()), float(sp_[:, 1].max())))
            if watch and t < watch[1]:
                b, _ = watch
                off = dict(topo["offsets"]).get(b) if b in dict(topo["offsets"]) else None
                if off is not None:
                    ys = P[off:off + len(b.keys), 1]
                    squash = max(squash, 1 - (ys.max() - ys.min()) / b.height)
            if finish is not None and t >= finish + TAIL:
                break
        # new piece
        if next_drop < len(drops) and t >= schedule[next_drop][0]:
            spawn(next_drop, t)
            next_drop += 1
        # landings
        changed = False
        for b in bodies:
            if b.state is not None and t >= b.land_t:
                b.state = None
                changed = True
                if finish is None:
                    landings.append((b.uid, b.land_t))
                    events.append({"t": b.land_t, "kind": "plop", "note": 2 + len(landings) % 5, "amp": 1.0})
                    events.append({"t": b.land_t + 0.01, "kind": "hit", "note": len(landings) % 8, "amp": 0.35})
                watch = (b, b.land_t + 0.45)
        if changed:
            rebuild()
        # the long piece is in: rows pop
        if clear_t is None and next_drop == len(drops) and bodies and bodies[-1].state is None:
            clear_t = bodies[-1].land_t + CLEAR_DELAY
        if clear_t is not None and finish is None and t >= clear_t:
            finish = clear_t
            board = {q for b in bodies for q in b.cells}
            cleared = full_rows(board)
            top = max(cleared) + 1
            events.append({"t": clear_t, "kind": "boom", "note": 0, "amp": 1.0})
            new_bodies = []
            for b in bodies:
                left = [(c, r) for c, r in b.cells if r not in cleared]
                comps = []
                rest = set(left)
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
                    comps.append(comp)
                for comp in comps:
                    shift = sum(1 for r in cleared if r < min(rr for _, rr in comp))
                    nb_ = Body(b.kind, [(c, r - shift) for c, r in comp], b.color_kind)
                    nb_.src = (b.uid, shift * S)
                    if shift:
                        dy0 = -shift * CELL
                        tl = _fall_time(dy0, 0.0, G_CASCADE)
                        nb_.state = (lambda d0: (lambda tt: (0.0, min(0.0, _fall_dy(d0, tt - clear_t, 0.0, G_CASCADE)),
                                                             0.0)))(dy0)
                        nb_.land_t = clear_t + tl
                        falling_after.append(nb_)
                    new_bodies.append(nb_)
            bodies[:] = new_bodies
            del top
            rebuild()
        # forces
        n = len(P)
        if n:
            T = np.zeros((n, 2))
            VT = np.zeros((n, 2))
            KA = np.zeros((n, 1))
            CA = np.zeros((n, 1))
            for b, off in topo["offsets"]:
                sl = slice(off, off + len(b.keys))
                T[sl] = b.target(t)
                if b.state is not None:
                    VT[sl] = (b.target(t + dt) - T[sl]) / dt
                    KA[sl], CA[sl] = K_FALL, C_FALL
                else:
                    KA[sl], CA[sl] = K_REST, C_REST
            F = KA * (T - P) + CA * (VT - V)
            F[topo["settled"], 1] += G_REST
            sp = topo["springs"]
            if len(sp):
                d = P[sp[:, 1]] - P[sp[:, 0]]
                ln = np.linalg.norm(d, axis=1)
                u = d / np.maximum(ln, 1e-6)[:, None]
                rv = ((V[sp[:, 1]] - V[sp[:, 0]]) * u).sum(1)
                f = (K_SPRING * (ln - topo["L0"]) + C_SPRING * rv)[:, None] * u
                np.add.at(F, sp[:, 0], f)
                np.add.at(F, sp[:, 1], -f)
            for b, lp in topo["loops"]:
                pts = P[lp]
                a = Body._area(pts)
                pr = K_PRESS * (b.area0 - a) / abs(b.area0)
                nx_, pv = np.roll(pts, -1, 0), np.roll(pts, 1, 0)
                grad = 0.5 * np.stack([nx_[:, 1] - pv[:, 1], pv[:, 0] - nx_[:, 0]], 1)
                F[lp] += pr * grad
            V += F * dt
            P += V * dt
            # strain limit: a small square of jelly never folds inside out
            if len(sp):
                for _ in range(2):
                    d = P[sp[:, 1]] - P[sp[:, 0]]
                    ln = np.linalg.norm(d, axis=1)
                    lo_ = MIN_STRAIN * topo["L0"]
                    m = ln < lo_
                    if m.any():
                        u = d[m] / np.maximum(ln[m], 1e-6)[:, None]
                        corr = ((lo_[m] - ln[m]) / 2)[:, None] * u
                        np.add.at(P, sp[m, 0], -corr)
                        np.add.at(P, sp[m, 1], corr)
                        rv = ((V[sp[m, 1]] - V[sp[m, 0]]) * u).sum(1)
                        dv = (np.minimum(rv, 0) / 2)[:, None] * u
                        np.add.at(V, sp[m, 0], dv)
                        np.add.at(V, sp[m, 1], -dv)
            # contacts between settled pieces
            ca, cb, cn = topo["ca"], topo["cb"], topo["cn"]
            if len(ca):
                for _ in range(2):
                    s = ((P[cb] - P[ca]) * cn).sum(1)
                    bad = s < 0
                    if bad.any():
                        corr = (s[bad] / 2)[:, None] * cn[bad]
                        np.add.at(P, ca[bad], corr)
                        np.add.at(P, cb[bad], -corr)
                    rv = ((V[cb] - V[ca]) * cn).sum(1)
                    m = (rv < 0) & (s < 2.0)
                    if m.any():
                        dv = (rv[m] / 2)[:, None] * cn[m]
                        np.add.at(V, ca[m], dv)
                        np.add.at(V, cb[m], -dv)
            # the box
            below = P[:, 1] > FLOOR
            P[below, 1] = FLOOR
            V[below, 1] = np.minimum(V[below, 1], 0) * 0.0
            V[below, 0] *= 0.995
            lo, hi = P[:, 0] < LEFT, P[:, 0] > RIGHT
            P[lo, 0], P[hi, 0] = LEFT, RIGHT
            V[lo, 0] = np.maximum(V[lo, 0], 0)
            V[hi, 0] = np.minimum(V[hi, 0], 0)
        step += 1

    for b in falling_after:
        events.append({"t": b.land_t, "kind": "plop", "note": 4, "amp": 1.0})
        events.append({"t": b.land_t + 0.01, "kind": "hit", "note": 9, "amp": 0.4})
    events = [e for e in events if e["t"] <= len(frames) / FPS]
    events.sort(key=lambda e: e["t"])
    nf = len(frames)

    # ------------------------------------------------------------ drawing
    prng = random.Random(seed)
    parts = []
    # particles for every cell that popped (cells of rows in `cleared` at the moment of the clear)
    pre = None
    for vi, (ver, _) in enumerate(frames):
        if (vi + 1) / FPS >= finish:
            pre = versions[frames[max(0, vi - 1)][0]]
            snap = frames[max(0, vi - 1)][1]
            break
    for b, off in pre:
        for c, r in b.cells:
            if r in cleared:
                gx, gy = c * S + S // 2, r * S + S // 2
                k = b.index.get((gx, gy))
                x, y = snap[off + k] if k is not None else lattice_xy(gx + 0.5, gy + 0.5)
                parts += particles_burst(prng, finish, float(x), float(y), colors[b.color_kind], n=14,
                                         speed=(200, 900), life=(0.5, 1.1), size=(5, 11))

    def chaikin(pts, it=2):
        for _ in range(it):
            q = np.roll(pts, -1, 0)
            pts = np.stack([0.75 * pts + 0.25 * q, 0.25 * pts + 0.75 * q], 1).reshape(-1, 2)
        return pts

    def cell_map(b, off, snap, c, r):
        """Deformed position of a point (u, v in 0..1, v up) inside cell (c, r)."""
        def f(u, v):
            gx, gy = u * S, v * S
            i, j = min(S - 1, int(gx)), min(S - 1, int(gy))
            fu, fv = gx - i, gy - j
            p = [snap[off + b.index[(c * S + i + a, r * S + j + e)]] for a, e in ((0, 0), (1, 0), (0, 1), (1, 1))]
            return (p[0] * (1 - fu) * (1 - fv) + p[1] * fu * (1 - fv) + p[2] * (1 - fu) * fv + p[3] * fu * fv)
        return f

    def ring(f, u0, v0, u1, v1, n=4):
        pts = []
        for k in range(n):
            pts.append(f(u0 + (u1 - u0) * k / n, v0))
        for k in range(n):
            pts.append(f(u1, v0 + (v1 - v0) * k / n))
        for k in range(n):
            pts.append(f(u1 - (u1 - u0) * k / n, v1))
        for k in range(n):
            pts.append(f(u0, v1 - (v1 - v0) * k / n))
        return np.array(pts)

    land_ts = [lt for _, lt in landings]

    def draw(cv, i):
        t = i / FPS
        ver, snap = frames[i]
        # box
        for c in range(1, COLS):
            x = LEFT + c * CELL
            cv.line([(x, FLOOR - 11 * CELL), (x, FLOOR)], (20, 20, 32), 2)
        for r in range(1, 11):
            y = FLOOR - r * CELL
            cv.line([(LEFT, y), (RIGHT, y)], (20, 20, 32), 2)
        flash = 0.0
        if finish is not None and clear_t - CLEAR_DELAY + 0.1 <= t < finish:
            flash = 0.5 + 0.5 * math.sin((t - clear_t) * 40)
        bodies_v = versions.get(ver, [])
        # ghost of where the falling piece will land
        for b, off in bodies_v:
            if b.state is not None and b.land_t - t > 0.15:
                for c, r in b.cells:
                    x0, y1 = lattice_xy(c * S, r * S)
                    x1, y0 = lattice_xy(c * S + S, r * S + S)
                    cv.rect(x0 + 6, y0 + 6, x1 - 6, y1 - 6, outline=lerp(BG, colors[b.color_kind], 0.35),
                            width=3, radius=14)
        for b, off in bodies_v:
            col = colors[b.color_kind]
            dark = lerp(col, (0, 0, 0), 0.45)
            light = lerp(col, WHITE, 0.35)
            outline = chaikin(snap[b.loop + off])
            cv.poly([tuple(p) for p in outline], fill=dark)
            for c, r in b.cells:
                f = cell_map(b, off, snap, c, r)
                fl = flash if r in cleared and finish is not None and t < finish else 0.0
                face = chaikin(ring(f, 0.08, 0.08, 0.92, 0.92))
                cv.poly([tuple(p) for p in face], fill=lerp(col, WHITE, fl))
                gl = chaikin(ring(f, 0.18, 0.58, 0.5, 0.82, 2))
                cv.poly([tuple(p) for p in gl], fill=lerp(light, WHITE, 0.3 + fl))
        draw_particles(cv, parts, t, gravity=1400.0)
        cv.line([(LEFT - 10, FLOOR - 11 * CELL), (LEFT - 10, FLOOR + 10), (RIGHT + 10, FLOOR + 10),
                 (RIGHT + 10, FLOOR - 11 * CELL)], (90, 90, 115), 8)

    def overlay(txt, i):
        t = i / FPS
        if finish is not None and t >= finish:
            age = t - finish
            size = int(170 * min(1.0, 0.6 + age * 3))
            txt(540, 760, "4 LINES!", size=size, fill=(255, 230, 90))
            txt(540, 1820, "LINES  4", size=64, fill=GREY)
        else:
            txt(540, 1820, "LINES  0", size=64, fill=GREY)
            last_start = schedule[-1][0]
            if last_start <= t < last_start + HOVER + WAIT:
                txt(540, 430, "WAIT FOR IT...", size=72, fill=(255, 230, 90))

    hook = random.Random(seed).choice(HOOKS)
    title = random.Random(seed + 1).choice(TITLES)
    return LabSim("jelly_blocks", seed, attempt, nf, finish, events, draw, overlay, hook, title + " #shorts",
                  "Soft-body falling blocks: every piece is a spring-mass jelly that squishes and wobbles, "
                  "then one long piece clears four lines at once.",
                  info={"plan": pl, "cleared": cleared, "clear_t": finish, "landings": land_ts,
                        "extent": extent, "max_squash": squash})


def quality_ok(sim):
    ok = length_ok(sim, 16, 38)
    if not ok[0]:
        return ok
    if sim.info["cleared"] != [0, 1, 2, 3]:
        return False, "no 4-line clear"
    return True, "ok"
