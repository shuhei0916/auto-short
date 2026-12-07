from autoshort.comments import build_comments, parse_thread

THREAD = {
    "id": "T1",
    "snippet": {
        "videoId": "A",
        "totalReplyCount": 1,
        "topLevelComment": {"id": "C1", "snippet": {
            "textOriginal": "nice!", "authorDisplayName": "@fan", "authorChannelId": {"value": "UCfan"},
            "likeCount": 3, "publishedAt": "2026-12-01T10:00:00Z"}},
    },
    "replies": {"comments": [{"id": "R1", "snippet": {
        "textOriginal": "thanks", "authorDisplayName": "@me", "authorChannelId": {"value": "UCme"},
        "likeCount": 0, "publishedAt": "2026-12-01T11:00:00Z"}}]},
}


def test_parse_thread_flattens_top_comment_and_replies_and_marks_owner():
    rows = parse_thread(THREAD, owner_channel_id="UCme")
    assert rows == [
        {"id": "C1", "video": "A", "author": "@fan", "text": "nice!", "likes": 3,
         "published": "2026-12-01T10:00:00Z", "reply_to": None, "by_owner": False},
        {"id": "R1", "video": "A", "author": "@me", "text": "thanks", "likes": 0,
         "published": "2026-12-01T11:00:00Z", "reply_to": "C1", "by_owner": True},
    ]


def test_build_comments_attaches_video_info_and_counts_viewer_comments():
    metas = [{"format": "plinko", "title": "t1", "uploaded": {"id": "A"}},
             {"format": "sword", "title": "t2", "uploaded": {"id": "B"}},
             {"format": "sword", "title": "never uploaded", "uploaded": None}]
    rows = parse_thread(THREAD, owner_channel_id="UCme")
    rep = build_comments(metas, rows, today="2026-12-07")
    assert rep["generated"] == "2026-12-07"
    assert rep["total"] == 2 and rep["from_viewers"] == 1
    assert rep["by_format"] == {"plinko": 1}
    c = rep["comments"][0]
    assert c["format"] == "plinko" and c["title"] == "t1" and c["url"] == "https://youtube.com/shorts/A"


def test_newest_comments_come_first():
    metas = [{"format": "plinko", "title": "t1", "uploaded": {"id": "A"}}]
    old = {"id": "1", "video": "A", "author": "x", "text": "a", "likes": 0,
           "published": "2026-12-01T00:00:00Z", "reply_to": None, "by_owner": False}
    new = dict(old, id="2", published="2026-12-03T00:00:00Z")
    assert [c["id"] for c in build_comments(metas, [old, new], "2026-12-07")["comments"]] == ["2", "1"]
