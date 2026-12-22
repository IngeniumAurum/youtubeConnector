import http.client
import json
import threading
from datetime import date, datetime, timedelta, timezone

import pytest

from youtube_connector import api, auth, dashboard, recent, sample
from youtube_connector.errors import ConnectorError

END = date.today() - timedelta(days=3)


@pytest.fixture
def ask():
    """Start the real web server on a free port and send it a request."""
    httpd = dashboard.make_server(port=0)
    threading.Thread(target=httpd.serve_forever, args=(.02,), daemon=True).start()

    def send(path, method="GET", host=None):
        c = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=20)
        c.request(method, path, headers={"Host": host} if host else {})
        r = c.getresponse()
        return r.status, r.read().decode(), r.headers
    yield send
    httpd.shutdown()
    httpd.server_close()


def dates(days):
    return (END - timedelta(days=days - 1)).isoformat(), END.isoformat()


@pytest.mark.parametrize("report", api.REPORTS)
def test_sample_reports_have_the_live_shape(google, report):
    live, fake = (m.analytics(report, *dates(28), compare_previous=True) for m in (api, sample))
    assert set(live) == set(fake) and set(live["period"]) == set(fake["period"]) and set(live["previous"]) == set(fake["previous"])
    assert set(live["period"]["rows"][0]) == set(fake["period"]["rows"][0])


def test_other_sample_answers_have_the_live_shape(google):
    assert set(api.channel()) == set(sample.channel())
    live, fake = api.list_videos(), sample.list_videos()
    assert set(live) == set(fake) and set(live["videos"][0]) == set(fake["videos"][0])
    live, fake = api.retention("old1"), sample.retention("sample-01")
    assert set(live) == set(fake) and set(live["curve"][0]) == set(fake["curve"][0])


@pytest.mark.parametrize("days", dashboard.PERIODS)
def test_sample_numbers_agree_with_each_other(days):
    def views(report):
        return sum(r["views"] for r in sample.analytics(report, *dates(days))["period"]["rows"])
    total = views("overview")
    assert total > 0
    for report in set(api.REPORTS) - {"overview", "search_terms"}:
        assert views(report) == total, report
    searches = next(r["views"] for r in sample.analytics("traffic_sources", *dates(days))["period"]["rows"]
                    if r["insightTrafficSourceType"] == "YT_SEARCH")
    assert views("search_terms") <= searches
    lifetime = {v["id"]: int(v["views"]) for v in sample.list_videos(50)["videos"]}
    assert all(r["views"] <= lifetime[r["video"]] for r in sample.analytics("top_videos", *dates(days))["period"]["rows"])


def test_sample_is_labelled_and_needs_no_sign_in(google, ask):
    status, page, _ = ask("/")
    assert status == 200 and 'data-source="sample"' in page and "is invented" in page
    out = json.loads(ask("/api/overview?source=sample&days=28")[1])
    assert "sample" in out["channel"]["data"]["title"]
    assert all("ample" in v["title"] for v in out["uploads"]["data"]["videos"])
    assert not [k for k, v in out.items() if isinstance(v, dict) and "error" in v]
    assert google.calls == []


def test_live_page_only_reads(google, ask):
    google.add("s2", privacyStatus="private", publishAt="2099-02-01T00:00:00Z")
    google.add("s1", privacyStatus="private", publishAt="2099-01-05T00:00:00Z")
    google.add("past", privacyStatus="private", publishAt="2020-01-01T00:00:00Z")
    listed = ["s2", "past", "s1", "old1"]
    answer = google.request

    def request(uri, method="GET", **kw):
        if "/playlistItems" in uri:
            google.calls.append((method, uri, {}, None))
            return google.ok({"items": [{"contentDetails": {"videoId": i}} for i in listed]})
        return answer(uri, method, **kw)
    google.request = request
    out = json.loads(ask("/api/overview?source=live&days=7")[1])
    assert out["channel"]["data"]["title"] == "The Giggle Galaxy"
    assert [v["id"] for v in out["uploads"]["data"]["scheduled"]] == ["s1", "s2"]
    assert all("data" in out[r] for r in api.REPORTS)
    asked = [c[2] for c in google.calls if c[1].endswith("/reports")]
    assert {q["endDate"] for q in asked} >= {END.isoformat()}
    assert json.loads(ask("/api/retention?source=live&video=old1")[1])["data"]["curve"]
    assert google.calls and google.writes() == []


class Playlist:
    """Uploads in pages, where every page after the first starts `overlap` videos too early, as YouTube's can."""

    def __init__(self, count, overlap=0, lost=()):
        self.ids, self.overlap, self.lost, self.sizes = [f"v{i:03}" for i in range(count)], overlap, lost, []

    def list_videos(self, size, token=None):
        first = int(token or 0)
        self.sizes.append(size)
        page = self.ids[max(0, first - self.overlap):][:size]
        if first:  # the videos that the overlap pushes out are never listed at this page size
            page = [i for i in page if self.ids.index(i) < len(self.ids) - self.overlap or size != 50]
        more = first + size < len(self.ids)
        return {"videos": [{**upload(i, "1", f"2026-01-01T00:{self.ids.index(i) % 60:02}:00Z"), "privacy": "public",
                            "scheduled_for": None} for i in page if i not in self.lost],
                "next_page_token": str(first + size) if more else None}


def test_repeated_uploads_are_dropped_and_skipped_ones_found():
    reader = Playlist(92, overlap=5)
    out = dashboard._uploads(reader, 92)
    ids = [v["id"] for v in out["videos"]]
    assert sorted(ids) == reader.ids and out["short"] is None and not out["more"]
    dates = [v["published_at"] for v in out["videos"]]
    assert dates == sorted(dates, reverse=True)


def test_a_short_list_is_reported():
    out = dashboard._uploads(Playlist(48, lost={"v001", "v002", "v003"}), 48)
    assert len(out["videos"]) == 45 and out["short"] == {"listed": 45, "total": 48}


def test_a_complete_list_is_read_once_and_a_long_one_up_to_a_limit():
    reader = Playlist(60)
    assert dashboard._uploads(reader, 60)["short"] is None and reader.sizes == [50, 50]
    reader = Playlist(900)
    out = dashboard._uploads(reader, 900)
    assert out["more"] and out["short"] is None and len(reader.sizes) == 4


@pytest.mark.parametrize("late", [0, 1, 2])
def test_period_ends_on_the_last_counted_day(google, late):
    google.last_day = (END - timedelta(days=late)).isoformat()
    out = dashboard.overview("live", 7)
    assert out["end"] == google.last_day
    for part in ("period", "previous"):
        p = out["overview"]["data"][part]
        assert (date.fromisoformat(p["end"]) - date.fromisoformat(p["start"])).days == 6


def test_quiet_channel_keeps_the_usual_end(google, monkeypatch):
    monkeypatch.setattr(dashboard.SOURCES["live"], "analytics", lambda *a, **k: {"period": {"rows": []}})
    assert dashboard._last_day(dashboard.SOURCES["live"], END) == END


def test_not_signed_in_says_so_and_never_shows_sample_numbers(monkeypatch, tmp_path, ask):
    monkeypatch.setenv("YOUTUBE_CONNECTOR_HOME", str(tmp_path))
    out = json.loads(ask("/api/overview?source=live&days=28")[1])
    assert "Not signed in" in out["error"] and "login" in out["error"]
    assert set(out) == {"source", "days", "error"}


def test_one_failed_report_leaves_the_rest(google, ask, monkeypatch):
    real = api.analytics

    def analytics(report, *args, **kwargs):
        if report == "devices":
            raise ConnectorError("No devices today.")
        return real(report, *args, **kwargs)
    monkeypatch.setattr(dashboard.SOURCES["live"], "analytics", analytics)
    out = json.loads(ask("/api/overview?source=live&days=28")[1])
    assert out["devices"] == {"error": "No devices today."} and "data" in out["countries"]


def test_dashboard_can_reach_only_reading_functions():
    assert set(vars(dashboard.SOURCES["live"])) == {"channel", "list_videos", "analytics", "retention"}


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_only_get_is_answered(ask, method):
    assert ask("/api/overview?source=sample", method)[0] == 501


@pytest.mark.parametrize("path,status", [("/api/overview?source=other", 400), ("/api/overview?source=sample&days=9999", 400),
                                         ("/api/retention?source=sample&video=a;b", 400), ("/../cli.py", 404), ("/api/upload", 404)])
def test_unexpected_requests_are_refused(ask, path, status):
    assert ask(path)[0] == status


def test_other_host_names_are_refused(ask):
    assert ask("/api/overview?source=sample", host="evil.example")[0] == 403
    assert ask("/", host="localhost:1234")[0] == 200


def test_busy_port_is_explained():
    with dashboard.make_server(port=0) as first:
        with pytest.raises(ConnectorError, match="in use"):
            dashboard.make_server(port=first.server_port)


def test_page_files_are_packaged(ask):
    for path, kind in (("/style.css", "text/css"), ("/app.js", "text/javascript")):
        status, body, headers = ask(path)
        assert status == 200 and body and headers["Content-Type"].startswith(kind)
        assert "default-src 'none'" in headers["Content-Security-Policy"]


# ---------- last 24 and 48 hours ----------

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)


def upload(vid, views, published="2026-01-01T00:00:00Z"):
    return {"id": vid, "title": vid, "url": None, "views": views, "published_at": published}


def note(hours, **views):
    return {"at": NOW - timedelta(hours=hours), "views": views}


def test_recent_views_are_the_difference_from_the_nearest_note():
    out = recent.summary([upload("a", "150"), upload("b", "20")], [note(49, a=90, b=20), note(30, a=1, b=1), note(23, a=110, b=20)], NOW)
    assert [(w["views"], w["covers_hours"], w["complete"]) for w in out["windows"]] == [(40, 23, True), (60, 49, True)]
    assert out["videos"] == [{"id": "a", "title": "a", "url": None, "h24": 40, "h48": 60}]


def test_short_history_is_shown_as_partial_with_the_time_it_completes():
    day, two = recent.summary([upload("a", "15")], [note(5, a=10)], NOW)["windows"]
    assert (day["views"], day["covers_hours"], day["complete"]) == (5, 5, False)
    assert day["ready_at"] == (NOW + timedelta(hours=19)).isoformat() and two["ready_at"] == (NOW + timedelta(hours=43)).isoformat()


@pytest.mark.parametrize("notes", [[], [note(0.5, a=10)], [note(90, a=1)]])
def test_no_usable_history_is_unknown_not_zero(notes):
    out = recent.summary([upload("a", "15")], notes, NOW)
    assert [w["views"] for w in out["windows"]] == [None, None] and out["videos"] == []


def test_new_video_counts_in_full_but_unknown_past_does_not():
    videos = [upload("new", "30", "2026-12-22T06:00:00Z"), upload("old", "5000"), upload("hidden", None)]
    assert recent.summary(videos, [note(24)], NOW)["windows"][0]["views"] == 30


def test_notes_are_private_spaced_out_and_dropped_when_old(google):
    for hours in (120, 50, 1, 0.95, 0):
        recent.record([upload("a", "7")], NOW - timedelta(hours=hours))
    assert [n["at"] for n in recent.load()] == [NOW - timedelta(hours=h) for h in (50, 1, 0)]
    assert recent._path().stat().st_mode & 0o777 == 0o600
    recent._path().write_text("broken")
    assert recent.load() == []


def test_live_page_notes_totals_and_sample_does_not(google, ask):
    out = json.loads(ask("/api/overview?source=sample&days=7")[1])["recent"]["data"]
    assert all(w["complete"] and w["views"] > 0 for w in out["windows"])
    assert recent.load() == []
    assert json.loads(ask("/api/overview?source=live&days=7")[1])["recent"]["data"]["windows"][0]["views"] is None
    assert recent.load()[0]["views"] == {"old1": 12} and google.writes() == []


def test_hourly_notes_need_a_sign_in(google):
    done = threading.Event()
    done.set()
    dashboard._record_hourly(done)
    assert google.calls == [] and recent.load() == []
    auth.token_path().write_text("{}")
    dashboard._record_hourly(done)
    assert len(recent.load()) == 1 and google.writes() == []
