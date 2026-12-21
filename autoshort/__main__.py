"""CLI: python -m autoshort make|batch|upload"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from .audio import build_audio
from .render import render_video
from .schedule import HISTORY_DIR, meta_path_for
from .lab import find_lab_sim
from .lab.audio import build_lab_audio
from .lab.base import render_lab
from .sim import DAILY_FORMATS, FORMATS, LAB_DAILY, find_good_sim

HOOKS = {"ring_escape": [
    "CAN IT ESCAPE {n} RINGS?",
    "{n} RINGS. ONE BALL.",
    "HOW FAST CAN IT BREAK OUT?",
    "WAIT FOR THE LAST RING...",
    "GUESS THE ESCAPE TIME",
], "ball_grow": [
    "IT GROWS EVERY BOUNCE",
    "HOW MANY BOUNCES TO FILL IT?",
    "GUESS THE FINAL COUNT",
    "BIGGER EVERY BOUNCE...",
], "plinko": [
    "WHERE WILL {n} BALLS LAND?",
    "{n} BALLS. WATCH THE PILE.",
    "GUESS THE SHAPE",
    "WHICH SLOT WINS?",
]}
TITLES = {"ring_escape": [
    "Can the ball escape {n} spinning rings?",
    "{n} rings vs 1 ball - how long does it take?",
    "Guess how long until it escapes ({n} rings)",
    "The last ring is the hardest... ({n} rings)",
], "ball_grow": [
    "The ball grows every bounce - guess the final count",
    "How many bounces until it fills the circle?",
    "Bigger every bounce... until there is no room left",
], "plinko": [
    "Where will {n} balls land? Guess the shape",
    "{n} balls, one peg board - which slot wins?",
    "Watch the pile grow into a bell curve",
]}
BLURBS = {
    "ring_escape": "Every bounce plays a note. Every gap it finds destroys a ring.",
    "ball_grow": "Every bounce plays a note and makes the ball bigger. It ends when there is no room left.",
    "plinko": "Balls fall through a field of pegs and pile up. Which slot wins? It always ends as a bell curve.",
}


# Keep the queue filled this far ahead so a late or missing cron run never leaves a slot empty.
QUEUE_AHEAD_HOURS = 40


def due_slots(now, count: int, taken=frozenset(), ahead_hours: int = QUEUE_AHEAD_HOURS) -> list:
    """Free publish slots within the next `ahead_hours`, at most `count`.

    The daily workflow runs several times a day as a backup; runs after the first
    find the queue full and add nothing, so the posting rate stays at 2 a day.
    """
    from datetime import timedelta

    from .schedule import next_slots

    limit = now + timedelta(hours=ahead_hours)
    return [s for s in next_slots(now, count, taken=taken) if s <= limit]


SWORD_EVERY_OTHER_FROM = 70  # 2026-12-14: sword was the hit, owner approved ~1 a day
# The other daily slot from seed 70. tank_battle, jelly_blocks and ring_drop were added
# 2026-12-15 (owner). New formats come early; many_rings and ring_drop are kept apart.
OTHERS_FROM_70 = (
    "tank_battle", "ring_escape", "ring_drop", "ball_grow", "jelly_blocks",
    "plinko", "many_rings", "shrinking_circle", "elimination",
)
# 2026-12-21: sword's daily posts fell to the level of the other formats, so the owner
# asked to go back to one sword in three posts. Seeds before this keep their format.
SWORD_EVERY_THIRD_FROM = 83


def format_for(seed: int) -> str:
    """Formats alternate by seed so each gets equal exposure for comparison.

    From seed 70 every odd seed is sword (one of the two daily slots) and the even
    seeds cycle through the remaining formats. From seed 83 every third seed is sword
    and the others continue the same cycle where seed 82 left it.
    """
    if seed < SWORD_EVERY_OTHER_FROM:
        return FORMATS[seed % len(FORMATS)]
    if seed < SWORD_EVERY_THIRD_FROM:
        if seed % 2:
            return "sword"
        return OTHERS_FROM_70[(seed - SWORD_EVERY_OTHER_FROM) // 2 % len(OTHERS_FROM_70)]
    k = seed - SWORD_EVERY_THIRD_FROM
    if k % 3 == 2:
        return "sword"
    start = (SWORD_EVERY_THIRD_FROM - SWORD_EVERY_OTHER_FROM + 1) // 2  # others used before 83
    return OTHERS_FROM_70[(start + k - k // 3) % len(OTHERS_FROM_70)]


def make(seed: int, out_dir: Path, fmt: str | None = None, history: Path = HISTORY_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    history.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    fmt = fmt or format_for(seed)
    if fmt in LAB_DAILY:
        return _make_lab(seed, out_dir, fmt, history, t0)
    sim = find_good_sim(seed, fmt)
    p = sim.params
    rng = random.Random(seed)
    hook = rng.choice(HOOKS[fmt]).format(n=p.n_rings)
    title = rng.choice(TITLES[fmt]).format(n=p.n_rings)

    base = out_dir / f"{fmt}_{seed:05d}"
    wav, mp4 = base.with_suffix(".wav"), base.with_suffix(".mp4")
    build_audio(sim, wav)
    render_video(sim, wav, mp4, hook)
    wav.unlink()

    meta = {
        "format": fmt,
        "seed": seed,
        "title": f"{title} #shorts",
        "description": BLURBS[fmt] + "\n"
        "A new simulation every day.\n\n#shorts #satisfying #simulation #bouncingball #physics",
        "tags": ["satisfying", "simulation", "bouncing ball", "physics", "asmr", "shorts"],
        "hook": hook,
        "duration": round(sim.duration, 2),
        "finish_t": round(sim.finish_t, 2),
        "bounces": sum(e["kind"] == "bounce" for e in sim.events),
        "params": p.to_dict(),
        "uploaded": None,
    }
    meta_path_for(mp4, history).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"{mp4}  {sim.duration:.1f}s  (rendered in {time.time() - t0:.0f}s)")
    return mp4


def _make_lab(seed: int, out_dir: Path, fmt: str, history: Path, t0: float) -> Path:
    sim = find_lab_sim(fmt, seed)
    base = out_dir / f"{fmt}_{seed:05d}"
    wav, mp4 = base.with_suffix(".wav"), base.with_suffix(".mp4")
    build_lab_audio(sim, wav)
    render_lab(sim, wav, mp4)
    wav.unlink()
    meta = {
        "format": fmt,
        "seed": seed,
        "title": sim.title[:100],
        "description": sim.blurb + "\n"
        "A new simulation every day.\n\n#shorts #satisfying #simulation #bouncingball #physics",
        "tags": ["satisfying", "simulation", "bouncing ball", "physics", "asmr", "shorts"],
        "hook": sim.hook,
        "duration": round(sim.duration, 2),
        "finish_t": round(sim.finish_t, 2),
        "bounces": sum(e["kind"] in ("hit", "tick", "twang") for e in sim.events),
        "params": {"attempt": sim.attempt, **{k: v for k, v in sim.info.items() if isinstance(v, (int, float, str))}},
        "uploaded": None,
    }
    meta_path_for(mp4, history).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"{mp4}  {sim.duration:.1f}s  (rendered in {time.time() - t0:.0f}s)")
    return mp4


def main() -> None:
    ap = argparse.ArgumentParser(prog="autoshort")
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("make", help="render one video")
    m.add_argument("--seed", type=int, required=True)
    m.add_argument("--format", choices=DAILY_FORMATS, help="default: alternates by seed")
    m.add_argument("--out", type=Path, default=Path("out"))

    b = sub.add_parser("batch", help="render several videos")
    b.add_argument("--start-seed", type=int, required=True)
    b.add_argument("--count", type=int, default=5)
    b.add_argument("--out", type=Path, default=Path("out"))

    u = sub.add_parser("upload", help="upload a rendered video to YouTube")
    u.add_argument("video", type=Path)
    u.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    u.add_argument("--publish-at", help="RFC3339 time, e.g. 2026-11-20T12:00:00Z (forces private until then)")

    d = sub.add_parser("daily", help="render the next videos and schedule them on YouTube")
    d.add_argument("--count", type=int, default=2)
    d.add_argument("--out", type=Path, default=Path("out"))
    d.add_argument("--no-upload", action="store_true")

    lb = sub.add_parser("lab", help="render trial videos of the experimental formats (not scheduled)")
    lb.add_argument("--format", action="append", help="lab format name (repeatable); default: all")
    lb.add_argument("--seed", type=int, default=90001)
    lb.add_argument("--out", type=Path, default=Path("preview"))

    ft = sub.add_parser("fortune", help="daily fortune short for the 運勢バトル占い channel")
    ft.add_argument("action", choices=["daily", "make", "auth", "analytics"])
    ft.add_argument("--date", help="YYYY-MM-DD for make (default: next publish date)")
    ft.add_argument("--out", type=Path, default=Path("out"))
    ft.add_argument("--no-upload", action="store_true")

    sub.add_parser("analytics", help="write analytics/latest.json from YouTube stats")
    sub.add_parser("auth", help="redo the YouTube sign-in and refresh secrets/token.json")

    wk = sub.add_parser("weekly", help="write the weekly report email (HTML + text)")
    wk.add_argument("--notes", type=Path, help="JSON with conclusion/done/next lists and branch")
    wk.add_argument("--out", type=Path, default=Path("out/weekly"))
    wk.add_argument("--today", help="YYYY-MM-DD (default: today UTC)")
    wk.add_argument("--repo", default="shuhei0916/auto-short")

    a = ap.parse_args()
    if a.cmd == "make":
        make(a.seed, a.out, a.format)
    elif a.cmd == "batch":
        for s in range(a.start_seed, a.start_seed + a.count):
            make(s, a.out)
    elif a.cmd == "daily":
        from datetime import datetime, timezone

        from .schedule import next_seed, taken_slots, to_rfc3339

        seed = next_seed(HISTORY_DIR)
        slots = due_slots(datetime.now(timezone.utc), a.count, taken=taken_slots(HISTORY_DIR))
        if not slots:
            print(f"Queue already filled for the next {QUEUE_AHEAD_HOURS} h; nothing to do.")
        for i, slot in enumerate(slots):
            video = make(seed + i, a.out)
            if not a.no_upload:
                from .upload import upload

                upload(video, publish_at=to_rfc3339(slot))
    elif a.cmd == "lab":
        from .lab.make import LAB_FORMATS, make_lab

        for fmt in a.format or LAB_FORMATS:
            make_lab(fmt, a.seed, a.out)
    elif a.cmd == "fortune":
        from datetime import date, datetime, timezone

        from . import fortune

        if a.action == "auth":
            fortune.auth()
        elif a.action == "analytics":
            fortune.collect_analytics()
        elif a.action == "make":
            d = date.fromisoformat(a.date) if a.date else fortune.jst_date(fortune.publish_slot(datetime.now(timezone.utc)))
            fortune.make(d, a.out, a.out / "fortune_history")
        else:
            fortune.daily(datetime.now(timezone.utc), a.out, upload=None if a.no_upload else fortune.upload)
    elif a.cmd == "auth":
        from .upload import reauthenticate

        reauthenticate()
    elif a.cmd == "analytics":
        from .analytics import collect

        collect()
    elif a.cmd == "weekly":
        from datetime import datetime, timezone

        from .weekly import run

        today = a.today or datetime.now(timezone.utc).date().isoformat()
        for p in run(a.notes, a.out, today, a.repo):
            print(p)
    elif a.cmd == "upload":
        from .upload import upload

        upload(a.video, a.privacy, a.publish_at)


if __name__ == "__main__":
    main()
