"""Jelly blocks in 3D: glossy see-through gummy pieces drop into a clear case and squish into place.

The physics is the jelly_blocks lab format's soft-body simulation (shape-matching lattices that
collide, squash and slump; each free fall is found by trial so the pieces end snugly in a
gap-free layout). Blender only gives it a body: every piece is a rounded gummy mesh whose
vertices follow its simulated lattice, with a little sideways bulge when squashed, rendered
with Cycles in a bright room. The video ends with SUBSCRIBE!

Run with a Python that has bpy:  python -m autoshort.blender.jelly3d --seed 90001 --out preview
"""
from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import time
from pathlib import Path

import bpy  # noqa: I001  (bpy must come before bmesh)
import bmesh
import imageio_ffmpeg
import numpy as np
from mathutils import Matrix
from PIL import Image

from ..lab import find_lab_sim
from ..lab.base import FPS as SIM_FPS
from ..lab.base import Text
from ..lab.jelly_blocks import CELL, COLS, FLOOR, S

FPS = 30  # rendered frames per second; the file is written at 60 fps
STEP = SIM_FPS // FPS
DEPTH = 0.97  # front-to-back size of a gummy, in cells
CANDY = [(1.0, 0.12, 0.18), (1.0, 0.5, 0.05), (1.0, 0.85, 0.1), (0.2, 0.85, 0.25), (0.1, 0.7, 1.0),
         (0.25, 0.3, 1.0), (0.7, 0.2, 1.0)]
HOOKS = ["WILL THE JELLY FIT?", "SQUISHY BLOCKS, PERFECT FIT", "WAIT FOR THE LAST ONE"]


def to_world(P):
    """2D simulation pixels (y down) -> Blender units (one cell = 1, z up, floor at 0)."""
    return (P[:, 0] - 540.0) / CELL, (FLOOR - P[:, 1]) / CELL


def material(name, rgb):
    """Clear, glossy candy: a coated glass skin with coloured gummy inside."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.08
    b.inputs["IOR"].default_value = 1.4
    b.inputs["Transmission Weight"].default_value = 0.92
    b.inputs["Subsurface Weight"].default_value = 0.08
    b.inputs["Coat Weight"].default_value = 0.8
    b.inputs["Coat Roughness"].default_value = 0.03
    vol = nt.nodes.new("ShaderNodeVolumeAbsorption")
    vol.inputs["Color"].default_value = (*rgb, 1)
    vol.inputs["Density"].default_value = 1.5
    nt.links.new(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return m


def plain(name, rgb, rough=0.6, glass=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    if glass:
        b.inputs["Transmission Weight"].default_value = 1.0
        b.inputs["IOR"].default_value = 1.45
    return m


def box(name, loc, size, mat=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if mat:
        o.data.materials.append(mat)
    return o


class Gummy:
    """A rounded gummy mesh bound to one simulated jelly body."""

    def __init__(self, body, name, colour):
        self.body = body
        bm = bmesh.new()
        for c, r in body.cells:  # piece-local cells, rows counted downwards
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((c + 0.5, 0, -(r + 0.5))))
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        rm = o.modifiers.new("remesh", "REMESH")  # one closed skin over the cells
        rm.mode = "VOXEL"
        rm.voxel_size = 0.07
        bpy.ops.object.modifier_apply(modifier="remesh")
        sm = o.modifiers.new("round", "SMOOTH")  # soften the corners into a gummy
        sm.factor, sm.iterations = 1.0, 14
        bpy.ops.object.modifier_apply(modifier="round")
        bpy.ops.object.shade_smooth()
        o.select_set(False)
        o.data.materials.append(material(name + "_m", colour))
        self.obj = o
        V = np.array([v.co[:] for v in me.vertices])
        # shrink a hair so neighbouring pieces never touch, then bind each vertex to its cell's lattice
        cells = set(body.cells)
        u, w = V[:, 0], -V[:, 2]
        self.y = V[:, 1] * (DEPTH / max(1e-6, np.ptp(V[:, 1])))
        n, m = len(V), len(body.keys)
        W = np.zeros((n, m))
        cs = np.array(sorted(cells), float)
        for k in range(n):
            uu, ww = 0.985 * (u[k] - 0.5) + 0.5, 0.985 * (w[k] - 0.5) + 0.5
            c, r = math.floor(uu), math.floor(ww)
            if (c, r) not in cells:  # nearest cell of the piece
                d = (cs[:, 0] + 0.5 - uu) ** 2 + (cs[:, 1] + 0.5 - ww) ** 2
                c, r = (int(v) for v in cs[int(np.argmin(d))])
            gx, gy = (uu - c) * S, (ww - r) * S
            i, j = min(S - 1, max(0, int(gx))), min(S - 1, max(0, int(gy)))
            fu, fv = gx - i, gy - j
            for di, dj, wt in ((0, 0, (1 - fu) * (1 - fv)), (1, 0, fu * (1 - fv)), (0, 1, (1 - fu) * fv),
                               (1, 1, fu * fv)):
                W[k, body.index[(c * S + i + di, r * S + j + dj)]] += wt
        self.W = W
        self.rest_area = self._area(body.q)

    def _area(self, P):
        L = P[self.body.loop]
        return 0.5 * abs(np.dot(L[:, 0], np.roll(L[:, 1], -1)) - np.dot(L[:, 1], np.roll(L[:, 0], -1)))

    def pose(self, P):
        """P: this body's lattice points (pixels). Squashed flat, it bulges front to back."""
        X, Z = to_world(self.W @ P)
        bulge = min(1.35, max(0.85, (self.rest_area / max(1.0, self._area(P))) ** 0.5))
        co = np.column_stack([X, self.y * bulge, Z]).ravel()
        me = self.obj.data
        me.vertices.foreach_set("co", co)
        me.update()


def build(sim):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    # room: a pale floor and wall, a clear acrylic case
    box("floor", (0, 2, -0.25), (60, 30, 0.5), plain("floor", (0.85, 0.83, 0.8), 0.35))
    box("wall", (0, 7, 8), (60, 0.5, 30), plain("wall", (0.9, 0.88, 0.85), 0.8))
    acrylic = plain("acrylic", (0.95, 0.97, 1.0), 0.02, glass=True)
    half, depth = COLS / 2 + 0.06, 0.75
    for sx in (-1, 1):
        box(f"side{sx}", (sx * (half + 0.06), 0, 3.5), (0.12, 2 * depth + 0.2, 7.0), acrylic)
    box("back", (0, depth + 0.05, 3.5), (2 * half + 0.24, 0.1, 7.0), acrylic)
    box("base", (0, 0, -0.06), (2 * half + 0.24, 2 * depth + 0.2, 0.12), plain("base", (0.95, 0.95, 0.97), 0.3))
    # light and camera
    sc.world = bpy.data.worlds.new("room")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.93, 0.92, 0.9, 1)
    bg.inputs[1].default_value = 0.8
    key = bpy.data.objects.new("key", bpy.data.lights.new("key", "AREA"))
    sc.collection.objects.link(key)
    key.location = (-5, -10, 14)
    key.rotation_euler = (math.radians(50), 0, math.radians(-25))
    key.data.energy = 3500
    key.data.size = 4
    rim = bpy.data.objects.new("rim", bpy.data.lights.new("rim", "AREA"))
    sc.collection.objects.link(rim)
    rim.location = (6, 5, 10)
    rim.rotation_euler = (math.radians(-40), math.radians(30), 0)
    rim.data.energy = 1500
    rim.data.size = 6
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.lens = 90
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36
    cam.location = (0, -42, 10.5)
    cam.rotation_euler = (math.radians(84), 0, 0)
    sc.camera = cam
    return sc


def scenes(sim):
    """Per rendered frame: [(body, lattice points)] for the bodies in play."""
    out = []
    for snap, X in sim.info["all_frames"][::STEP]:
        out.append([(b, X[off:off + len(b.keys)]) for b, off in snap])
    return out


def render(sim, out_dir: Path, res=(720, 1280), samples=16, frames=None):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 6
    sc.cycles.transmission_bounces = 6
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.image_settings.file_format = "PNG"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(sim.seed + 33)
    order = list(range(len(CANDY)))
    rng.shuffle(order)
    gummies = {}
    shots = scenes(sim)
    todo = frames if frames is not None else range(len(shots))
    t0 = time.time()
    for n, f in enumerate(todo):
        path = out_dir / f"f{f:04d}.png"
        live = set()
        for b, P in shots[f]:
            if id(b) not in gummies:
                gummies[id(b)] = Gummy(b, f"p{len(gummies)}", CANDY[order[len(gummies) % len(order)]])
            gummies[id(b)].pose(P)
            live.add(id(b))
        for k, g in gummies.items():
            g.obj.hide_render = k not in live
        if path.exists():
            continue
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        if n % 10 == 0:
            print(f"frame {f}/{len(shots)} {time.time() - t0:.0f}s", flush=True)
    return len(shots)


def compose(sim, frames_dir: Path, out: Path, n_frames):
    """Upscale, add the hook and SUBSCRIBE!, the soundtrack, and write 1080x1920 at 60 fps."""
    from ..lab.audio import build_lab_audio

    hook = random.Random(sim.seed).choice(HOOKS)
    finish = sim.finish_t * FPS
    comp = frames_dir / "comp"
    comp.mkdir(exist_ok=True)
    for f in range(n_frames):
        im = Image.open(frames_dir / f"f{f:04d}.png").convert("RGB").resize((1080, 1920), Image.LANCZOS)
        txt = Text(im)
        txt.hook(hook)
        if f >= finish:
            age = (f - finish) / FPS
            size = int(170 * min(1.0, 0.55 + age * 2.5))
            txt(540, 700, "SUBSCRIBE!", size=size, fill=(255, 60, 70), stroke=8)
        im.save(comp / f"c{f:04d}.png")
    wav = out.with_suffix(".wav")
    build_lab_audio(sim, wav)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-framerate", str(FPS),
                    "-i", str(comp / "c%04d.png"), "-i", str(wav), "-r", "60", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                    str(out)], check=True)
    wav.unlink()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=90001)
    ap.add_argument("--out", default="preview")
    ap.add_argument("--samples", type=int, default=12)
    ap.add_argument("--res", default="540x960")
    ap.add_argument("--stills", default="", help="comma-separated frames to render only (check the look)")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sim = find_lab_sim("jelly_blocks", a.seed)
    print(json.dumps({"seed": a.seed, "attempt": sim.attempt, "seconds": round(sim.duration, 1),
                      "fit_end": round(sim.info["fit_end"], 3), "sim_s": round(time.time() - t0)}), flush=True)
    build(sim)
    res = tuple(int(v) for v in a.res.split("x"))
    frames_dir = out / f"jelly3d_{a.seed:05d}_frames"
    if a.stills:
        render(sim, frames_dir, res, a.samples, [int(f) for f in a.stills.split(",")])
        return
    n = render(sim, frames_dir, res, a.samples)
    mp4 = out / f"jelly3d_{a.seed:05d}.mp4"
    compose(sim, frames_dir, mp4, n)
    print(mp4, round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
