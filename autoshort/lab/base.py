"""Shared pieces for the experimental "lab" formats.

A lab format turns a seed into a LabSim: per-frame state plus two draw callbacks
(scene at 2x supersampling, then text at full size) and a list of sound events.
Nothing here is wired into the daily schedule; `FORMATS` in sim.py is untouched.
"""
from __future__ import annotations

import colorsys
import functools
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import imageio_ffmpeg
from PIL import Image, ImageDraw

from ..render import _font as _latin_font

JP_FONT = Path(__file__).resolve().parents[2] / "assets/fonts/MPLUSRounded1c-ExtraBold.ttf"


@functools.lru_cache(maxsize=None)
def _jp_font(size: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(JP_FONT), size)


SYMBOL_FONT = Path(__file__).resolve().parents[2] / "assets/fonts/NotoSansSymbols-wght.ttf"


@functools.lru_cache(maxsize=None)
def _symbol_font(size: int):
    from PIL import ImageFont

    f = ImageFont.truetype(str(SYMBOL_FONT), size)
    f.set_variation_by_name("Black")
    return f


def _font(size: int, s: str = ""):
    """Anton for Latin text (house style); a rounded Japanese font when the text needs it;
    a symbol font for strings made only of symbols such as the zodiac signs."""
    if s and all(0x2600 <= ord(ch) <= 0x26FF for ch in s):
        return _symbol_font(size)
    if any(ord(ch) > 0x2FFF for ch in s):
        return _jp_font(size)
    return _latin_font(size)

W, H = 1080, 1920
FPS = 60
SS = 2
TAU = math.tau
BG = (10, 10, 18)
WHITE = (255, 255, 255)
GREY = (200, 200, 210)


def rgb(h: float, s: float = 0.75, v: float = 1.0) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def lerp(a, b, f: float):
    f = max(0.0, min(1.0, f))
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


# Team colours for the formats with a winner. Names are what viewers type in comments.
TEAMS = [
    ("RED", (255, 70, 80)),
    ("BLUE", (70, 140, 255)),
    ("GREEN", (60, 220, 110)),
    ("YELLOW", (255, 210, 50)),
    ("PURPLE", (180, 100, 255)),
    ("ORANGE", (255, 140, 40)),
    ("PINK", (255, 110, 200)),
    ("CYAN", (60, 225, 235)),
]


@dataclass
class LabSim:
    fmt: str
    seed: int
    attempt: int
    n_frames: int
    finish_t: float
    events: list[dict]  # {t, kind: hit|boom|twang|tick, note?: int, amp?: float}
    draw: Callable  # draw(canvas, i)
    overlay: Callable  # overlay(text, i)
    hook: str
    title: str
    blurb: str
    winner: str | None = None
    info: dict = field(default_factory=dict)
    bg: Callable | None = None  # bg(i) -> colour

    @property
    def duration(self) -> float:
        return self.n_frames / FPS


class Canvas:
    """Draws in 1080x1920 coordinates onto a supersampled image."""

    def __init__(self, img: Image.Image):
        self.img = img
        self.d = ImageDraw.Draw(img)

    def circle(self, x, y, r, fill=None, outline=None, width=1):
        if r <= 0:
            return
        s = SS
        self.d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s],
                       fill=fill, outline=outline, width=int(width * s))

    def line(self, pts, fill, width=4):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=max(1, int(width * SS)), joint="curve")

    def poly(self, pts, fill=None, outline=None):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill, outline=outline)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1, radius=0):
        box = [x0 * SS, y0 * SS, x1 * SS, y1 * SS]
        if radius:
            self.d.rounded_rectangle(box, radius * SS, fill=fill, outline=outline, width=int(width * SS))
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=int(width * SS))

    def arc(self, x, y, r, start_deg, end_deg, fill, width):
        s = SS
        self.d.arc([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], start_deg, end_deg,
                   fill=fill, width=int(width * s))

    def ball(self, x, y, r, color):
        self.circle(x, y, r, color)
        self.circle(x, y, max(r * 0.72, r - 14), WHITE)


class Text:
    """Full-resolution text layer with the house style (Anton, black outline)."""

    def __init__(self, img: Image.Image):
        self.d = ImageDraw.Draw(img)

    def __call__(self, x, y, s, size=54, fill=WHITE, anchor="mm", stroke=5, max_w=1000):
        f = _font(size, s)
        if max_w:
            while size > 30 and f.getlength(s) > max_w:
                size -= 4
                f = _font(size, s)
        self.d.text((x, y), s, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0))

    def hook(self, s):
        self(W / 2, 290, s, size=84, max_w=880)

    def counter(self, label, value, color=WHITE):
        self(W / 2, 1500, label, size=54, fill=GREY)
        self(W / 2, 1610, value, size=150, fill=color)


def particles_burst(rng, t0, x, y, color, n=60, speed=(150, 650), life=(0.5, 1.0), size=(3, 7)):
    out = []
    for _ in range(n):
        a = rng.uniform(0, TAU)
        sp = rng.uniform(*speed)
        out.append({"t0": t0, "x": x, "y": y, "vx": sp * math.cos(a), "vy": sp * math.sin(a),
                    "life": rng.uniform(*life), "size": rng.uniform(*size), "color": color})
    return out


def draw_particles(c: Canvas, parts, t, bg=BG, gravity=900.0):
    for q in parts:
        age = t - q["t0"]
        if 0 <= age < q["life"]:
            f = 1 - age / q["life"]
            px = q["x"] + q["vx"] * age
            py = q["y"] + q["vy"] * age + 0.5 * gravity * age * age
            c.circle(px, py, q["size"] * f, lerp(bg, q["color"], f))


def render_lab(sim: LabSim, audio: Path, out: Path, only_frames: list[int] | None = None):
    """Pipe frames to ffmpeg. With only_frames, return those frames as images instead."""
    shots = []
    proc = log = None
    if only_frames is None:
        log = open(out.with_suffix(".ffmpeg.log"), "wb")
        proc = subprocess.Popen(
            [
                imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-i", str(audio),
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                str(out),
            ],
            stdin=subprocess.PIPE, stdout=log, stderr=log,
        )
    frames = only_frames if only_frames is not None else range(sim.n_frames)
    try:
        for i in frames:
            bg = sim.bg(i) if sim.bg else BG
            img = Image.new("RGB", (W * SS, H * SS), bg)
            sim.draw(Canvas(img), i)
            frame = img.reduce(SS)
            txt = Text(frame)
            txt.hook(sim.hook)
            sim.overlay(txt, i)
            if proc:
                proc.stdin.write(frame.tobytes())
            else:
                shots.append(frame)
    finally:
        if proc:
            proc.stdin.close()
            code = proc.wait()
            log.close()
            if code != 0:
                raise RuntimeError(f"ffmpeg failed, see {out.with_suffix('.ffmpeg.log')}")
            out.with_suffix(".ffmpeg.log").unlink(missing_ok=True)
    return shots
