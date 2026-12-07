"""Collects viewer comments into <analytics dir>/comments.json (read by the weekly report).

commentThreads.list needs the youtube.force-ssl scope, which our OAuth tokens do not
have (youtube.readonly gets 403 insufficientPermissions). Public comments can instead
be read with a plain API key: set YT_API_KEY. Without it nothing is fetched.
Only videos whose statistics show comments are queried, to save API quota.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _row(c: dict, video: str, reply_to: str | None, owner_channel_id: str | None) -> dict:
    s = c["snippet"]
    return {
        "id": c["id"],
        "video": video,
        "author": s.get("authorDisplayName", ""),
        "text": s.get("textOriginal") or s.get("textDisplay", ""),
        "likes": int(s.get("likeCount", 0)),
        "published": s.get("publishedAt"),
        "reply_to": reply_to,
        "by_owner": bool(owner_channel_id) and (s.get("authorChannelId") or {}).get("value") == owner_channel_id,
    }


def parse_thread(thread: dict, owner_channel_id: str | None = None) -> list[dict]:
    sn = thread["snippet"]
    top = sn["topLevelComment"]
    rows = [_row(top, sn["videoId"], None, owner_channel_id)]
    for r in (thread.get("replies") or {}).get("comments", []):
        rows.append(_row(r, sn["videoId"], top["id"], owner_channel_id))
    return rows


def build_comments(metas: list[dict], rows: list[dict], today: str) -> dict:
    by_id = {m["uploaded"]["id"]: m for m in metas if m.get("uploaded")}
    comments = []
    for r in rows:
        m = by_id.get(r["video"], {})
        comments.append({**r, "format": m.get("format"), "title": m.get("title"), "date": m.get("date"),
                         "url": f"https://youtube.com/shorts/{r['video']}"})
    comments.sort(key=lambda c: c["published"] or "", reverse=True)
    viewers = [c for c in comments if not c["by_owner"]]
    by_format: dict[str, int] = {}
    for c in viewers:
        by_format[c["format"]] = by_format.get(c["format"], 0) + 1
    return {"generated": today, "total": len(comments), "from_viewers": len(viewers),
            "by_format": by_format, "comments": comments}


def fetch_rows(youtube, video_ids: list[str], owner_channel_id: str | None = None) -> list[dict]:
    from googleapiclient.errors import HttpError

    rows = []
    for vid in video_ids:
        token = None
        while True:
            try:
                resp = youtube.commentThreads().list(part="snippet,replies", videoId=vid, maxResults=100,
                                                     textFormat="plainText", pageToken=token).execute()
            except HttpError as e:  # comments disabled, video removed, ...
                reason = e.error_details[0].get("reason") if getattr(e, "error_details", None) else ""
                print(f"comments: skip {vid}: {e.resp.status} {reason}")
                break
            for t in resp.get("items", []):
                rows.extend(parse_thread(t, owner_channel_id))
            token = resp.get("nextPageToken")
            if not token:
                break
    return rows


def _log_hidden(youtube, ids: list[str], stats: dict) -> None:
    """Counted comments the API does not return are usually held for review or on made-for-kids videos."""
    for i in range(0, len(ids), 50):
        resp = youtube.videos().list(part="status", id=",".join(ids[i : i + 50])).execute()
        for item in resp.get("items", []):
            st = item["status"]
            print(f"comments: none returned for {item['id']} (count {stats[item['id']]['comments']}, "
                  f"madeForKids={st.get('madeForKids')}, selfDeclared={st.get('selfDeclaredMadeForKids')})")


def collect(youtube, metas: list[dict], stats: dict, today: str, out_dir: Path) -> Path | None:
    key = os.environ.get("YT_API_KEY")
    if not key:
        print("comments: YT_API_KEY not set; skipped (OAuth token lacks the comments scope)")
        return None
    from googleapiclient.discovery import build

    me = youtube.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    ids = [vid for vid, s in stats.items() if s.get("comments")]
    rows = fetch_rows(build("youtube", "v3", developerKey=key), ids, me)
    _log_hidden(youtube, [v for v in ids if not any(r["video"] == v for r in rows)], stats)
    rep = build_comments(metas, rows, today)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "comments.json"
    path.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{path}: {rep['total']} comments ({rep['from_viewers']} from viewers) on {len(ids)} videos")
    return path
