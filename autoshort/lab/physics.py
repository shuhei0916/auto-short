"""Small 2-D ball physics helpers shared by the lab formats."""
from __future__ import annotations

import math


class Ball:
    __slots__ = ("x", "y", "vx", "vy", "r", "alive", "id")

    def __init__(self, x, y, vx, vy, r, id=0):
        self.x, self.y, self.vx, self.vy, self.r = x, y, vx, vy, r
        self.alive = True
        self.id = id

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    def set_speed(self, s: float) -> None:
        v = self.speed
        if v > 0:
            self.vx *= s / v
            self.vy *= s / v


def collide(a: Ball, b: Ball) -> float:
    """Elastic collision, masses ~ r^2. Returns the closing speed (0 if no contact)."""
    dx, dy = b.x - a.x, b.y - a.y
    d = math.hypot(dx, dy)
    if d == 0 or d >= a.r + b.r:
        return 0.0
    nx, ny = dx / d, dy / d
    vn = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
    ma, mb = a.r * a.r, b.r * b.r
    overlap = a.r + b.r - d
    a.x -= nx * overlap * mb / (ma + mb)
    a.y -= ny * overlap * mb / (ma + mb)
    b.x += nx * overlap * ma / (ma + mb)
    b.y += ny * overlap * ma / (ma + mb)
    if vn <= 0:
        return 0.0
    j = 2 * vn / (ma + mb)
    a.vx -= j * mb * nx
    a.vy -= j * mb * ny
    b.vx += j * ma * nx
    b.vy += j * ma * ny
    return vn


def inside_circle(b: Ball, R: float, min_inward: float = 0.0, cx: float = 0.0, cy: float = 0.0) -> bool:
    """Keeps b inside a circle of radius R. Returns True on a bounce."""
    x, y = b.x - cx, b.y - cy
    d = math.hypot(x, y)
    if d == 0 or d + b.r < R:
        return False
    nx, ny = x / d, y / d
    vn = b.vx * nx + b.vy * ny
    b.x, b.y = cx + nx * (R - b.r), cy + ny * (R - b.r)
    if vn <= 0:
        return False
    b.vx -= 2 * vn * nx
    b.vy -= 2 * vn * ny
    inward = -(b.vx * nx + b.vy * ny)
    if inward < min_inward:
        b.vx -= nx * (min_inward - inward)
        b.vy -= ny * (min_inward - inward)
    return True


def angle_in_gap(x: float, y: float, gap_start: float, gap: float, r: float, R: float) -> bool:
    rel = (math.atan2(y, x) - gap_start) % math.tau
    margin = math.asin(min(1.0, r / R))
    return margin < rel < gap - margin
