"""Daily fortune short for the second channel (運勢バトル占い).

Kept apart from the Bounce Theory pipeline on purpose:
- its own YouTube token (secrets/fortune_token.json locally, FORTUNE_YT_TOKEN_JSON in CI),
- its own history folder (fortune_history/, one JSON per date),
- a channel check before every upload, so a mixed-up token can never post here
  to Bounce Theory or the other way round.

The video for a date is fully determined by that date (seed = YYYYMMDD).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .lab.fortune_war import quality_ok, simulate

CHANNEL_HANDLE = "@運勢バトル占い"
JST = timezone(timedelta(hours=9))
PUBLISH_HOUR_JST = 7
MARGIN = timedelta(hours=1)
HISTORY = Path("fortune_history")
SECRETS = Path("secrets")
TOKEN_FILE = SECRETS / "fortune_token.json"
TOKEN_ENV = "FORTUNE_YT_TOKEN_JSON"
WEEKDAYS = "月火水木金土日"
TAGS = ["占い", "星座占い", "12星座", "今日の運勢", "運勢ランキング", "星座ランキング", "shorts"]


# --- dates and metadata ---------------------------------------------------------

def publish_slot(now: datetime) -> datetime:
    """The next 07:00 JST that is at least MARGIN away, in UTC."""
    day = now.astimezone(JST).date()
    while True:
        slot = datetime(day.year, day.month, day.day, PUBLISH_HOUR_JST, tzinfo=JST)
        if slot >= now + MARGIN:
            return slot.astimezone(timezone.utc)
        day += timedelta(days=1)


def jst_date(t: datetime) -> date:
    return t.astimezone(JST).date()


def day_label(d: date) -> str:
    return f"{d.month}月{d.day}日({WEEKDAYS[d.weekday()]})"


def seed_for(d: date) -> int:
    return int(d.strftime("%Y%m%d"))


def find_sim(d: date, max_attempts: int = 60):
    seed = seed_for(d)
    for attempt in range(max_attempts):
        sim = simulate(seed, attempt, day=day_label(d))
        if quality_ok(sim)[0]:
            return sim
    raise RuntimeError(f"{d}: no acceptable run in {max_attempts} attempts")


def metadata(sim, d: date) -> dict:
    names, ranking, fortunes = sim.info["teams"], sim.info["ranking"], sim.info["fortunes"]
    label = f"{d.month}月{d.day}日"
    title = f"【12星座占い】{label}の運勢ランキング 1位は…？ #shorts"
    lines = [f"{r + 1}位 {names[k]}：{fortunes[r]}" for r, k in enumerate(ranking)]
    description = "\n".join([
        f"{day_label(d)}の12星座運勢ランキング。",
        "12星座が陣取りバトル！★を取るとボールが増える。陣地が広いほど運気アップ。",
        "毎朝7時に更新。あなたの星座は何位だった？コメントで教えてね。",
        "",
        "▼今日のランキング",
        *lines,
        "",
        "#占い #星座占い #今日の運勢 #12星座 #shorts",
    ])
    return {
        "format": sim.fmt,
        "date": d.isoformat(),
        "seed": sim.seed,
        "attempt": sim.attempt,
        "title": title,
        "description": description,
        "tags": TAGS,
        "hook": sim.hook,
        "duration": round(sim.duration, 2),
        "ranking": [names[k] for k in ranking],
        "uploaded": None,
    }


def history_path(d: date, history: Path = HISTORY) -> Path:
    return history / f"{d.isoformat()}.json"


# --- render ---------------------------------------------------------------------

def make(d: date, out_dir: Path, history: Path = HISTORY) -> Path:
    from .lab.audio import build_lab_audio
    from .lab.base import render_lab

    out_dir.mkdir(parents=True, exist_ok=True)
    history.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sim = find_sim(d)
    base = out_dir / f"fortune_{d.isoformat()}"
    wav, mp4 = base.with_suffix(".wav"), base.with_suffix(".mp4")
    build_lab_audio(sim, wav)
    render_lab(sim, wav, mp4)
    wav.unlink()
    history_path(d, history).write_text(json.dumps(metadata(sim, d), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{mp4}  {sim.duration:.1f}s  (rendered in {time.time() - t0:.0f}s)")
    return mp4


CATCH_UP_UNTIL_JST = 18  # a missed 07:00 video is still worth publishing until this hour


def _uploaded(meta_path: Path) -> bool:
    return meta_path.exists() and bool(json.loads(meta_path.read_text(encoding="utf-8")).get("uploaded"))


def missed_today(now: datetime, history: Path = HISTORY) -> date | None:
    """Today's JST date if its 07:00 video is not uploaded and can no longer be scheduled
    (07:00 is past or less than MARGIN away) but is still worth publishing now."""
    local = now.astimezone(JST)
    d = local.date()
    slot = datetime(d.year, d.month, d.day, PUBLISH_HOUR_JST, tzinfo=JST)
    if slot >= now + MARGIN or local.hour >= CATCH_UP_UNTIL_JST:
        return None
    return None if _uploaded(history_path(d, history)) else d


def daily(now: datetime, out_dir: Path, history: Path = HISTORY, upload=None) -> Path | None:
    """Make sure today and tomorrow both have a video. Safe to run any number of times a day.

    GitHub's cron can fire many hours late or not at all, so every run checks both dates:
    - today's 07:00 video, if missing and 07:00 is past (or too close), is published right away;
    - the next 07:00 slot (today's if still far enough away, else tomorrow's) is scheduled
      unless it is already uploaded.
    """
    video = None
    today = missed_today(now, history)
    if today is not None:
        print(f"{today}: missed this morning, publishing now")
        video = make(today, out_dir, history)
        if upload is not None:
            upload(video, history_path(today, history), publish_at=None)
    slot = publish_slot(now)
    for _ in range(2):  # the next slot and, if it is today's, tomorrow's too
        d = jst_date(slot)
        meta_path = history_path(d, history)
        if _uploaded(meta_path):
            print(f"{d}: already uploaded")
        else:
            video = make(d, out_dir, history)
            if upload is not None:
                upload(video, meta_path, publish_at=slot.strftime("%Y-%m-%dT%H:%M:%SZ"))
        if d != now.astimezone(JST).date():
            break
        slot += timedelta(days=1)
    return video


# --- YouTube (separate token, channel check) -------------------------------------

def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").strip().lower()


def check_channel(channel: dict) -> None:
    got = channel["snippet"].get("customUrl", "")
    if _norm(got) != _norm(CHANNEL_HANDLE):
        raise SystemExit(f"Token belongs to {got} ({channel['snippet'].get('title')}), "
                         f"not {CHANNEL_HANDLE}. Refusing to upload.")


def _credentials(interactive: bool = False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    from .upload import SCOPES

    env = os.environ.get(TOKEN_ENV)
    if env:
        creds = Credentials.from_authorized_user_info(json.loads(env), SCOPES)
        if not creds.valid:
            creds.refresh(Request())
        return creds
    if interactive:
        client = SECRETS / "client_secret.json"
        if not client.exists():
            raise SystemExit(f"Missing {client} (the same OAuth client file Bounce Theory uses).")
        # prompt=consent + select_account so Google shows the account/channel picker.
        flow = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent select_account")
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        return creds
    if not TOKEN_FILE.exists():
        raise SystemExit(f"No {TOKEN_FILE}. Run: python -m autoshort fortune auth")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _service(interactive: bool = False):
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=_credentials(interactive))


def _my_channel(yt) -> dict:
    items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        raise SystemExit("This Google sign-in has no YouTube channel.")
    return items[0]


def auth() -> None:
    """Sign in for the fortune channel and save secrets/fortune_token.json (Bounce Theory's token is untouched)."""
    if os.environ.get(TOKEN_ENV):
        raise SystemExit(f"Unset {TOKEN_ENV} first.")
    SECRETS.mkdir(exist_ok=True)
    TOKEN_FILE.unlink(missing_ok=True)
    channel = _my_channel(_service(interactive=True))
    print(f"Signed in. Channel: {channel['snippet'].get('customUrl')} ({channel['snippet'].get('title')})")
    try:
        check_channel(channel)
    except SystemExit as e:
        TOKEN_FILE.unlink(missing_ok=True)
        raise SystemExit(f"{e}\nRun auth again and pick the 運勢バトル占い channel in the Google screen.")
    print(f"Token saved to {TOKEN_FILE.resolve()}")
    print(f"Copy its contents into the GitHub secret {TOKEN_ENV}.")


def upload(video: Path, meta_path: Path, publish_at: str | None = None) -> str:
    from googleapiclient.http import MediaFileUpload

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta.get("uploaded"):
        raise SystemExit(f"Already uploaded: {meta['uploaded']['url']}")
    yt = _service()
    check_channel(_my_channel(yt))
    status = {"privacyStatus": "private" if publish_at else "public", "selfDeclaredMadeForKids": False}
    if publish_at:
        status["publishAt"] = publish_at
    body = {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": "24",  # Entertainment
            "defaultLanguage": "ja",
            "defaultAudioLanguage": "ja",
        },
        "status": status,
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    url = f"https://youtube.com/shorts/{resp['id']}"
    meta["uploaded"] = {"id": resp["id"], "url": url, "at": dt.datetime.now(dt.timezone.utc).isoformat(),
                        "publish_at": publish_at}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(url)
    return url


# --- analytics -------------------------------------------------------------------

ANALYTICS_DIR = Path("fortune_analytics")


def report(metas: list[dict], stats: dict, retention: dict, today: str, channel: dict | None = None) -> dict:
    """Per-video numbers for the fortune channel, with each video's date and No.1 sign."""
    from .analytics import build_report

    rep = build_report(metas, stats, retention, today, channel)
    by_id = {m["uploaded"]["id"]: m for m in metas if m.get("uploaded")}
    for v in rep["videos"]:
        m = by_id[v["id"]]
        v["date"] = m.get("date")
        v["first"] = (m.get("ranking") or [None])[0]
    return rep


def _fetch_by_day(analytics, start: str, end: str) -> list[dict]:
    """Channel views and subscribers gained/lost per day (YouTube Analytics lags 2-3 days)."""
    resp = analytics.reports().query(
        ids="channel==MINE", startDate=start, endDate=end, dimensions="day",
        metrics="views,subscribersGained,subscribersLost", sort="day",
    ).execute()
    cols = [h["name"] for h in resp.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in resp.get("rows", [])]


def collect_analytics(history: Path = HISTORY, out_dir: Path = ANALYTICS_DIR) -> Path:
    from googleapiclient.discovery import build

    from .analytics import _collect_comments, _fetch_channel, _fetch_retention, _fetch_stats, upsert_daily

    metas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(history.glob("*.json"))]
    ids = [m["uploaded"]["id"] for m in metas if m.get("uploaded")]
    today = dt.date.today().isoformat()
    creds = _credentials()
    yt = build("youtube", "v3", credentials=creds)
    check_channel(_my_channel(yt))
    channel = _fetch_channel(yt)
    stats = _fetch_stats(yt, ids)
    _collect_comments(yt, metas, stats, today, out_dir)
    rep = report(metas, stats,
                 _fetch_retention(build("youtubeAnalytics", "v2", credentials=creds), "2026-11-25", today),
                 today, channel)
    rep["by_day"] = _fetch_by_day(build("youtubeAnalytics", "v2", credentials=creds), "2026-11-30", today)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "latest.json"
    path.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    daily_csv = out_dir / "channel_daily.csv"
    old = daily_csv.read_text(encoding="utf-8") if daily_csv.exists() else ""
    daily_csv.write_text(upsert_daily(old, today, channel["subscribers"], channel["views"], len(ids)),
                         encoding="utf-8")
    print(f"{path}: {len(rep['videos'])} videos, {channel['subscribers']} subscribers")
    return path
