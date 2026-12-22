import http.client
import json
import threading
from datetime import date, timedelta

import pytest

from youtube_connector import api, dashboard, sample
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


def test_uploads_are_read_page_by_page_up_to_a_limit():
    class Endless:
        pages = 0

        def list_videos(self, limit, token):
            self.pages += 1
            return {"videos": [], "next_page_token": "more"}
    reader = Endless()
    assert dashboard._uploads(reader)["more"] and reader.pages == dashboard.PAGES


def test_not_signed_in_says_so_and_never_shows_sample_numbers(monkeypatch, tmp_path, ask):
    monkeypatch.setenv("YOUTUBE_CONNECTOR_HOME", str(tmp_path))
    out = json.loads(ask("/api/overview?source=live&days=28")[1])
    assert "Not signed in" in out["error"] and "login" in out["error"]
    assert set(out) == {"source", "days", "start", "end", "error"}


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
