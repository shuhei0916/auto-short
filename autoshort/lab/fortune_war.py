"""Fortune war: today's fortune ranking decided by a territory fight.

Every team (12 zodiac signs, or 16 MBTI types) starts with one ball in its own
block of the board. A ball moves freely through its own colour; when it touches
another colour it paints that cell and bounces (the color_war rule). Stars pop up
on the board and a ball that grabs one splits in two, so the number of balls keeps
growing. A live ranking by territory share reorders as the fight goes on. When
time runs out the final order is today's fortune ranking, shown with a one-line
fortune for each team.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image

from . import length_ok
from .base import FPS, SS, TAU, WHITE, LabSim, lerp
from .teams import TEAM_SETS, fortunes_for

NC, NR = 25, 33  # board cells (tall board, live ranking beside it)
CELL = 29.0
BW, BH = NC * CELL, NR * CELL  # 725 x 957
X0, Y0 = 22.0, 420.0
RANK_X0, RANK_X1 = X0 + BW + 14, 1058.0
SUB = 5
BR = 11.0
BATTLE = 24.0
RESULT = 9.5
REVEAL0, REVEAL_STEP = 1.6, 0.32
MAX_BALLS = 5  # per team
STAR_R = 19.0
FIRST_STAR, STAR_EVERY, MAX_STARS = 1.5, 0.9, 4
BG_BOARD = (16, 14, 30)
GOLD = (255, 215, 90)
HOOKS = ["{day}の運勢 {label}バトル"]
TITLES = ["【{label}占い】今日の運勢ランキング 1位は…？ #shorts",
          "{label}で陣取りバトル！今日の運勢ランキング #shorts"]


def _blocks(n: int) -> tuple[int, int]:
    """Columns x rows of the starting blocks, as square as possible (12 -> 3x4, 16 -> 4x4)."""
    best = None
    for gc in range(1, n + 1):
        if n % gc == 0:
            gr = n // gc
            if gr >= gc and (best is None or gr - gc < best[1] - best[0]):
                best = (gc, gr)
    return best


def _order(counts, prev):
    """Teams sorted by territory, ties keep the previous order."""
    pos = {k: j for j, k in enumerate(prev)}
    return sorted(range(len(counts)), key=lambda k: (-counts[k], pos[k]))


def _live_order(counts, prev, margin=2):
    """Like _order, but a team only overtakes when it leads by `margin` cells (no flicker)."""
    order = list(prev)
    changed = True
    while changed:
        changed = False
        for j in range(len(order) - 1):
            a, b = order[j], order[j + 1]
            if counts[b] >= counts[a] + margin:
                order[j], order[j + 1] = b, a
                changed = True
    return order


def simulate(seed: int, attempt: int = 0, team_set: str = "zodiac", day: str = "今日"):
    """`day` is the label on screen, e.g. "12月1日(月)" for the daily channel."""
    ts = TEAM_SETS[team_set]
    n = len(ts.members)
    names = [m.name for m in ts.members]
    icons = [m.icon for m in ts.members]
    cols = [m.color for m in ts.members]
    rng = random.Random(seed * 7919 + attempt + 4545)
    gc, gr = _blocks(n)
    # Shuffle which team starts in which block so the same sign isn't always in a corner.
    home = list(range(n))
    rng.shuffle(home)
    grid = np.zeros((NR, NC), dtype=np.int16)
    for r in range(NR):
        for c in range(NC):
            grid[r, c] = home[(r * gr // NR) * gc + (c * gc // NC)]
    init_grid = grid.copy()
    balls = []  # [team, x, y, dx, dy]
    for b in range(n):
        k = home[b]
        bx, by = b % gc, b // gc
        cx, cy = (bx + 0.5) * BW / gc, (by + 0.5) * BH / gr
        a = rng.uniform(0, TAU)
        balls.append([k, cx, cy, math.cos(a), math.sin(a)])
    counts = [int((grid == k).sum()) for k in range(n)]
    dt = 1 / (FPS * SUB)
    frames, counts_f, order_f, slots_f, stars_f, nballs_f = [], [], [], [], [], []
    events, flips, splits = [], [], []
    stars = []  # [x, y, t_born]
    next_star = FIRST_STAR
    order = _order(counts, list(range(n)))
    slots = [float(order.index(k)) for k in range(n)]
    swaps = 0
    step, t = 0, 0.0
    end = BATTLE + RESULT
    last_tick = -1.0
    while True:
        if step % SUB == 0:
            new = _live_order(counts, order) if t < BATTLE else _order(counts, order)
            swaps += sum(1 for j in range(n) if new[j] != order[j]) // 2
            order = new
            for k in range(n):
                slots[k] += (order.index(k) - slots[k]) * 0.18
            frames.append([(b[0], b[1], b[2]) for b in balls])
            counts_f.append(tuple(counts))
            order_f.append(tuple(order))
            slots_f.append(tuple(slots))
            stars_f.append([tuple(s) for s in stars])
            nballs_f.append(len(balls))
            if t >= end:
                break
        t += dt
        step += 1
        if t >= BATTLE:
            continue
        if t >= next_star and len(stars) < MAX_STARS and t < BATTLE - 2.0:
            stars.append([rng.uniform(STAR_R * 2, BW - STAR_R * 2), rng.uniform(STAR_R * 2, BH - STAR_R * 2), t])
            next_star = t + STAR_EVERY
        speed = 630 + 17 * t
        for b in list(balls):
            k = b[0]
            b[1] += b[3] * speed * dt
            b[2] += b[4] * speed * dt
            if b[1] < BR:
                b[1], b[3] = BR, abs(b[3])
            if b[1] > BW - BR:
                b[1], b[3] = BW - BR, -abs(b[3])
            if b[2] < BR:
                b[2], b[4] = BR, abs(b[4])
            if b[2] > BH - BR:
                b[2], b[4] = BH - BR, -abs(b[4])
            for axis, sgn in ((0, 1), (0, -1), (1, 1), (1, -1)):
                px = b[1] + (sgn * BR if axis == 0 else 0)
                py = b[2] + (sgn * BR if axis == 1 else 0)
                c, r = int(px // CELL), int(py // CELL)
                if 0 <= c < NC and 0 <= r < NR and grid[r, c] != k:
                    counts[grid[r, c]] -= 1
                    counts[k] += 1
                    grid[r, c] = k
                    flips.append((t, r, c, k))
                    if axis == 0:
                        b[3] = -sgn * abs(b[3])
                    else:
                        b[4] = -sgn * abs(b[4])
                    a = math.atan2(b[4], b[3]) + rng.uniform(-0.08, 0.08)
                    if abs(math.cos(a)) < 0.15 or abs(math.sin(a)) < 0.15:  # no near-axis loops
                        a += 0.3
                    b[3], b[4] = math.cos(a), math.sin(a)
                    if t - last_tick > 0.045:
                        last_tick = t
                        events.append({"t": t, "kind": "tick", "note": 2 + (k * 5) % 12, "amp": 0.45})
                    break
            # stars: a ball that grabs one splits in two
            for s in stars:
                if (b[1] - s[0]) ** 2 + (b[2] - s[1]) ** 2 < (STAR_R + BR) ** 2:
                    stars.remove(s)
                    if sum(1 for q in balls if q[0] == k) < MAX_BALLS:
                        a = math.atan2(b[4], b[3]) + rng.choice([-1, 1]) * rng.uniform(0.7, 1.4)
                        balls.append([k, b[1], b[2], math.cos(a), math.sin(a)])
                        splits.append((t, k, s[0], s[1]))
                        events.append({"t": t, "kind": "hit", "note": 10 + len(splits) % 5, "amp": 0.9})
                    break
    finish = BATTLE
    final = counts_f[-1]
    ranking = list(order_f[-1])
    fortunes = fortunes_for(n, seed)
    events.append({"t": finish, "kind": "boom", "note": 0})
    for j in range(n):  # reveal from last place up to first
        rank = n - 1 - j
        events.append({"t": finish + REVEAL0 + REVEAL_STEP * j, "kind": "hit" if rank == 0 else "tick",
                       "note": 3 + j, "amp": 1.0 if rank == 0 else 0.6})
    events.sort(key=lambda e: e["t"])
    nf = len(frames)
    dark = [lerp(BG_BOARD, c, 0.58) for c in cols]
    hook = random.Random(seed).choice(HOOKS).format(label=ts.label, day=day)
    title = random.Random(seed + 1).choice(TITLES).format(label=ts.label)

    # --- drawing -----------------------------------------------------------------
    px = int(CELL * SS)
    gap = np.ones((px, px, 1), dtype=np.float32)
    gap[:2, :] = gap[-2:, :] = gap[:, :2] = gap[:, -2:] = 0.55
    gap_tile = np.tile(gap, (NR, NC, 1))
    pal_dark = np.array(dark, dtype=np.float32)
    pal_bright = np.array(cols, dtype=np.float32)
    state = {"i": -1, "fi": 0, "grid": init_grid.copy()}

    def grid_at(i):
        if i < state["i"]:
            state.update(i=-1, fi=0, grid=init_grid.copy())
        tt = i / FPS
        g = state["grid"]
        while state["fi"] < len(flips) and flips[state["fi"]][0] <= tt:
            _, r, c, k = flips[state["fi"]]
            g[r, c] = k
            state["fi"] += 1
        state["i"] = i
        return g

    def board_image(g, winner_glow):
        pal = pal_dark.copy()
        if winner_glow > 0:
            w = ranking[0]
            pal[w] = pal_dark[w] + (pal_bright[w] - pal_dark[w]) * winner_glow
        big = np.repeat(np.repeat(pal[g], px, axis=0), px, axis=1) * gap_tile
        return Image.fromarray(big.astype(np.uint8))

    def draw(c, i):
        tt = i / FPS
        if tt < finish + REVEAL0 - 0.3:
            g = grid_at(i)
            glow = min(1.0, (tt - finish) / 0.5) if tt >= finish else 0.0
            c.rect(X0 - 6, Y0 - 6, X0 + BW + 6, Y0 + BH + 6, fill=(40, 36, 70), radius=10)
            c.img.paste(board_image(g, glow), (int(X0 * SS), int(Y0 * SS)))
            for sx, sy, born in stars_f[i]:
                pulse = 1 + 0.12 * math.sin((tt - born) * 9)
                _star(c, X0 + sx, Y0 + sy, STAR_R * pulse * min(1.0, (tt - born) / 0.2), GOLD)
            for k, x, y in frames[i]:
                c.circle(X0 + x, Y0 + y, BR + 3, fill=WHITE)
                c.circle(X0 + x, Y0 + y, BR, fill=cols[k])
            # split flashes
            for st, k, sx, sy in splits:
                age = tt - st
                if 0 <= age < 0.5:
                    c.circle(X0 + sx, Y0 + sy, 14 + 70 * age, outline=lerp(cols[k], BG_BOARD, age / 0.5), width=5)
            # live ranking rows
            rows = _rank_rows(n)
            for k in range(n):
                y = Y0 + slots_f[i][k] * rows
                c.rect(RANK_X0, y + 3, RANK_X1, y + rows - 3, fill=lerp(BG_BOARD, cols[k], 0.32), radius=8)
                c.circle(RANK_X0 + 64, y + rows / 2, rows * 0.37, fill=cols[k])
        else:
            # result card background
            c.rect(30, 400, 1050, 1640, fill=(24, 20, 44), outline=GOLD, width=3, radius=24)
            rows = (1560 - 500) / n
            for j in range(n):
                rank = n - 1 - j
                shown = tt - (finish + REVEAL0 + REVEAL_STEP * j)
                if shown < 0:
                    continue
                k = ranking[rank]
                y = 500 + rank * rows
                f = min(1.0, shown / 0.2)
                fill = lerp((24, 20, 44), lerp((24, 20, 44), cols[k], 0.35 if rank else 0.6), f)
                c.rect(54, y + 4, 1026, y + rows - 4, fill=fill, radius=12)
                c.circle(100, y + rows / 2, rows * 0.33, fill=cols[k])

    def overlay(txt, i):
        tt = i / FPS
        txt(540, 372, "陣地が多いほど運気アップ！", size=40, fill=GOLD)
        if tt < finish + REVEAL0 - 0.3:
            rows = _rank_rows(n)
            fs = int(rows * 0.42)
            for k in range(n):
                y = Y0 + slots_f[i][k] * rows + rows / 2
                txt(RANK_X0 + 24, y, f"{order_f[i].index(k) + 1}", size=fs, anchor="mm", stroke=4)
                txt(RANK_X0 + 64, y, icons[k], size=int(rows * 0.46), anchor="mm", stroke=3, max_w=rows * 0.62)
                txt(RANK_X0 + 102, y, names[k], size=fs, anchor="lm", stroke=4, max_w=RANK_X1 - RANK_X0 - 110)
            yb = Y0 + BH + 50
            if tt < finish:
                txt(540, yb + 30, f"{max(0.0, finish - tt):.1f}", size=100, fill=(220, 220, 235))
                recent = [s for s in splits if 0 <= tt - s[0] < 1.0]
                if recent:
                    st, k, _, _ = recent[-1]
                    txt(540, yb + 140, f"{names[k]} ボール+1！", size=64, fill=cols[k])
                elif tt < 2.5:
                    txt(540, yb + 140, "★をとるとボールが増える！", size=56, fill=GOLD)
            else:
                k = ranking[0]
                txt(540, yb + 20, f"{day}の1位は…", size=56)
                txt(540, yb + 130, f"{names[k]}！", size=110, fill=cols[k])
        else:
            txt(540, 455, f"{day}の運勢ランキング（{ts.label}）", size=50, fill=GOLD)
            rows = (1560 - 500) / n
            big = min(52, int(rows * 0.46))
            small = min(36, int(rows * 0.32))
            for j in range(n):
                rank = n - 1 - j
                if tt < finish + REVEAL0 + REVEAL_STEP * j:
                    continue
                k = ranking[rank]
                y = 500 + rank * rows
                fill = GOLD if rank == 0 else WHITE
                txt(100, y + rows / 2, icons[k], size=int(rows * 0.4), anchor="mm", stroke=3, max_w=rows * 0.5)
                txt(150, y + rows * 0.32, f"{rank + 1}位", size=big, anchor="lm", fill=fill, stroke=4)
                txt(270, y + rows * 0.32, names[k], size=big, anchor="lm", fill=fill, stroke=4, max_w=300)
                txt(150, y + rows * 0.72, fortunes[rank], size=small, anchor="lm", stroke=3, max_w=850)

    order_per_frame = order_f
    return LabSim("fortune_war", seed, attempt, nf, finish, events, draw, overlay, hook, title,
                  f"{ts.label}が陣取りバトル。★でボールが増える。陣地の広さで今日の運勢ランキングが決まります。",
                  winner=None,
                  info={"final": final, "ranking": ranking, "fortunes": fortunes, "teams": names,
                        "cells": NC * NR, "team_set": team_set, "splits": splits,
                        "balls_per_frame": nballs_f, "order_per_frame": order_per_frame, "rank_swaps": swaps})


def _rank_rows(n: int) -> float:
    return BH / n


def _star(c, x, y, r, color):
    pts = []
    for j in range(10):
        a = -math.pi / 2 + j * math.pi / 5
        rr = r if j % 2 == 0 else r * 0.45
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    c.poly(pts, fill=color)


def quality_ok(sim):
    ok = length_ok(sim, 25, 40)
    if not ok[0]:
        return ok
    f = sorted(sim.info["final"], reverse=True)
    if f[0] == f[1]:
        return False, "tie for first"
    if f[0] > 2.2 * sum(f) / len(f):
        return False, "too one-sided"
    if len(sim.info["splits"]) < 8:
        return False, "too few splits"
    if sim.info["rank_swaps"] < 20:
        return False, "ranking too static"
    return True, "ok"
