import json
from datetime import date, datetime, timezone

import pytest

from autoshort import fortune


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_publish_slot_is_the_next_7am_jst_with_a_margin():
    # 22:30 JST on 11-30 -> 07:00 JST on 12-01 (= 22:00 UTC on 11-30)
    assert fortune.publish_slot(utc(2026, 11, 30, 13, 30)) == utc(2026, 11, 30, 22, 0)
    # A late run at 06:30 JST is too close to 07:00, so it goes to the next morning.
    assert fortune.publish_slot(utc(2026, 11, 30, 21, 30)) == utc(2026, 12, 1, 22, 0)
    # 03:00 JST still makes the same morning.
    assert fortune.publish_slot(utc(2026, 11, 30, 18, 0)) == utc(2026, 11, 30, 22, 0)


def test_jst_date_of_a_slot_and_its_label():
    slot = utc(2026, 11, 30, 22, 0)
    assert fortune.jst_date(slot) == date(2026, 12, 1)
    assert fortune.day_label(date(2026, 12, 1)) == "12月1日(火)"
    assert fortune.day_label(date(2026, 12, 6)) == "12月6日(日)"


def test_seed_is_the_date_so_every_day_is_different_and_reproducible():
    assert fortune.seed_for(date(2026, 12, 1)) == 20261201
    assert fortune.seed_for(date(2026, 12, 2)) != fortune.seed_for(date(2026, 12, 1))


def test_check_channel_refuses_the_wrong_channel():
    fortune.check_channel({"snippet": {"customUrl": "@運勢バトル占い", "title": "運勢バトル占い"}})
    with pytest.raises(SystemExit, match="bouncetheory"):
        fortune.check_channel({"snippet": {"customUrl": "@bouncetheory-x7k", "title": "Bounce Theory"}})


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    hist = tmp_path_factory.mktemp("hist")
    d = date(2026, 12, 1)
    sim = fortune.find_sim(d)
    meta = fortune.metadata(sim, d)
    return sim, meta, d, out, hist


def test_sim_is_deterministic_per_date_and_shows_the_date(made):
    sim, _, d, _, _ = made
    again = fortune.find_sim(d)
    assert (sim.attempt, sim.events, sim.info["ranking"]) == (again.attempt, again.events, again.info["ranking"])
    assert "12月1日(火)" in sim.hook


def test_metadata_is_japanese_with_date_and_full_ranking(made):
    sim, meta, _, _, _ = made
    assert "12月1日" in meta["title"] and "#shorts" in meta["title"]
    assert len(meta["title"]) <= 100
    names = sim.info["teams"]
    first = names[sim.info["ranking"][0]]
    last = names[sim.info["ranking"][-1]]
    assert f"1位 {first}" in meta["description"] and f"12位 {last}" in meta["description"]
    assert all(f in meta["description"] for f in sim.info["fortunes"])
    assert "占い" in meta["tags"] and meta["date"] == "2026-12-01"
    assert meta["uploaded"] is None


def test_daily_skips_a_date_that_is_already_uploaded(tmp_path, monkeypatch):
    hist = tmp_path / "hist"
    hist.mkdir()
    (hist / "2026-12-01.json").write_text(json.dumps({"uploaded": {"id": "x"}}), encoding="utf-8")

    def boom(*a, **k):
        raise AssertionError("should not render")

    monkeypatch.setattr(fortune, "make", boom)
    assert fortune.daily(utc(2026, 11, 30, 13, 30), tmp_path / "out", hist, upload=boom) is None


def test_daily_renders_and_uploads_with_the_slot(tmp_path, monkeypatch):
    hist = tmp_path / "hist"
    calls = []

    def fake_make(d, out, history):
        history.mkdir(parents=True, exist_ok=True)
        (history / f"{d.isoformat()}.json").write_text(json.dumps({"uploaded": None}), encoding="utf-8")
        return out / "v.mp4"

    monkeypatch.setattr(fortune, "make", fake_make)
    fortune.daily(utc(2026, 11, 30, 13, 30), tmp_path / "out", hist,
                  upload=lambda video, meta_path, publish_at: calls.append((video.name, meta_path.name, publish_at)))
    assert calls == [("v.mp4", "2026-12-01.json", "2026-11-30T22:00:00Z")]


def _fake_make(d, out, history):
    history.mkdir(parents=True, exist_ok=True)
    (history / f"{d.isoformat()}.json").write_text(json.dumps({"uploaded": None}), encoding="utf-8")
    return out / f"{d.isoformat()}.mp4"


def test_daily_catches_up_a_missed_morning_by_publishing_today_now(tmp_path, monkeypatch):
    # The 22:30 JST cron never fired; the next run comes at 13:00 JST on 12/2.
    hist = tmp_path / "hist"
    calls = []
    monkeypatch.setattr(fortune, "make", _fake_make)
    fortune.daily(utc(2026, 12, 2, 4, 0), tmp_path / "out", hist,
                  upload=lambda video, meta_path, publish_at: calls.append((meta_path.name, publish_at)))
    assert calls == [("2026-12-02.json", None), ("2026-12-03.json", "2026-12-02T22:00:00Z")]


def test_daily_does_not_catch_up_today_in_the_evening(tmp_path, monkeypatch):
    hist = tmp_path / "hist"
    calls = []
    monkeypatch.setattr(fortune, "make", _fake_make)
    fortune.daily(utc(2026, 12, 2, 13, 30), tmp_path / "out", hist,
                  upload=lambda video, meta_path, publish_at: calls.append((meta_path.name, publish_at)))
    assert calls == [("2026-12-03.json", "2026-12-02T22:00:00Z")]


def test_daily_does_not_redo_today_when_it_is_already_uploaded(tmp_path, monkeypatch):
    hist = tmp_path / "hist"
    hist.mkdir()
    (hist / "2026-12-02.json").write_text(json.dumps({"uploaded": {"id": "x"}}), encoding="utf-8")
    calls = []
    monkeypatch.setattr(fortune, "make", _fake_make)
    fortune.daily(utc(2026, 12, 2, 4, 0), tmp_path / "out", hist,
                  upload=lambda video, meta_path, publish_at: calls.append((meta_path.name, publish_at)))
    assert calls == [("2026-12-03.json", "2026-12-02T22:00:00Z")]


def test_daily_publishes_today_now_when_a_late_run_lands_just_before_7am(tmp_path, monkeypatch):
    # 12/5: the 22:30 JST cron fired at 06:30 JST, too close to 07:00 to schedule.
    # Today must still go out (now), and tomorrow gets scheduled.
    hist = tmp_path / "hist"
    calls = []
    monkeypatch.setattr(fortune, "make", _fake_make)
    fortune.daily(utc(2026, 12, 4, 21, 30), tmp_path / "out", hist,
                  upload=lambda video, meta_path, publish_at: calls.append((meta_path.name, publish_at)))
    assert calls == [("2026-12-05.json", None), ("2026-12-06.json", "2026-12-05T22:00:00Z")]


def test_daily_before_dawn_schedules_today_and_tomorrow(tmp_path, monkeypatch):
    # A run at 03:00 JST that finds this morning's video missing schedules it and tomorrow's.
    hist = tmp_path / "hist"
    calls = []
    monkeypatch.setattr(fortune, "make", _fake_make)
    fortune.daily(utc(2026, 12, 4, 18, 0), tmp_path / "out", hist,
                  upload=lambda video, meta_path, publish_at: calls.append((meta_path.name, publish_at)))
    assert calls == [("2026-12-05.json", "2026-12-04T22:00:00Z"), ("2026-12-06.json", "2026-12-05T22:00:00Z")]


def test_daily_runs_many_times_a_day_without_duplicates(tmp_path, monkeypatch):
    # Backup cron slots: every run of the day after the first one finds nothing to do.
    hist = tmp_path / "hist"
    calls = []
    monkeypatch.setattr(fortune, "make", _fake_make)

    def up(video, meta_path, publish_at):
        calls.append((meta_path.name, publish_at))
        meta_path.write_text(json.dumps({"uploaded": {"id": meta_path.stem}}), encoding="utf-8")

    for hour in (0, 3, 9, 14, 21):  # 09:00, 12:00, 18:00, 23:00, 06:00(+1) JST
        fortune.daily(utc(2026, 12, 4, hour, 0), tmp_path / "out", hist, upload=up)
    assert calls == [("2026-12-04.json", None), ("2026-12-05.json", "2026-12-04T22:00:00Z"),
                     ("2026-12-06.json", "2026-12-05T22:00:00Z")]


def test_no_date_is_ever_skipped_with_one_run_a_day_at_any_hour(tmp_path, monkeypatch):
    # Whatever hour the run lands each day (even drifting), every date gets a video.
    hist = tmp_path / "hist"
    done = {}
    monkeypatch.setattr(fortune, "make", _fake_make)

    def up(video, meta_path, publish_at):
        done[meta_path.stem] = publish_at
        meta_path.write_text(json.dumps({"uploaded": {"id": meta_path.stem}}), encoding="utf-8")

    hours = [13, 21, 5, 22, 16, 3, 9, 15, 20, 1]  # UTC, one run per UTC day
    for i, h in enumerate(hours):
        fortune.daily(utc(2026, 12, 1 + i, h, 30), tmp_path / "out", hist, upload=up)
    dates = sorted(done)
    assert dates[0] <= "2026-12-02"
    assert dates == [f"2026-12-{d:02d}" for d in range(int(dates[0][-2:]), int(dates[-1][-2:]) + 1)]


def test_report_adds_date_and_first_place_sign():
    metas = [
        {"seed": 20261202, "format": "fortune_war", "title": "b", "date": "2026-12-02",
         "ranking": ["獅子座", "牡羊座"], "uploaded": {"id": "B", "at": "2026-12-02T04:14:00+00:00", "publish_at": None}},
        {"seed": 20261201, "format": "fortune_war", "title": "a", "date": "2026-12-01",
         "ranking": ["蠍座", "獅子座"], "uploaded": {"id": "A", "at": "2026-11-30T14:49:00+00:00",
                                                     "publish_at": "2026-11-30T22:00:00Z"}},
    ]
    rep = fortune.report(metas, {"A": {"views": 10, "likes": 1, "comments": 0}}, {}, "2026-12-07",
                         {"subscribers": 3, "views": 10})
    assert [(v["id"], v["date"], v["first"], v["views"]) for v in rep["videos"]] == [
        ("A", "2026-12-01", "蠍座", 10), ("B", "2026-12-02", "獅子座", 0)]
    assert rep["channel"] == {"subscribers": 3, "views": 10}
