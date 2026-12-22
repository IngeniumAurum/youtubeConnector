import json
import re
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import httplib2
import pytest
from googleapiclient.discovery import build

from youtube_connector import api, auth, uploads

ME = auth.DEFAULT_CHANNEL


class FakeGoogle:
    """Answers like Google's servers, so the real client library runs in the tests."""

    def __init__(self):
        self.calls, self.received, self.videos = [], b"", {}
        self.owner, self.drop_after, self.lose_final = ME, None, False
        self.report_error, self.thumb_status, self.sessions = False, 200, 0
        self.found, self.last_day = [], "9999-12-31"
        self.daily = {}  # video id: (creatorContentType, {date: views}); when set, reports use it
        self.add("old1")

    def add(self, vid, **status):
        self.videos[vid] = {
            "id": vid,
            "snippet": {"channelId": ME, "title": "Old title", "description": "Old text", "tags": ["a", "b"],
                        "categoryId": "1", "publishedAt": "2026-11-01T00:00:00Z"},
            "status": {"privacyStatus": "public", "madeForKids": True, "selfDeclaredMadeForKids": True,
                       "embeddable": True, "uploadStatus": "processed", **status},
            "contentDetails": {"duration": "PT9M"}, "statistics": {"viewCount": "12"}}

    def ok(self, body, status=200, **headers):
        return httplib2.Response({"status": status, **headers}), json.dumps(body).encode()

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]

    def request(self, uri, method="GET", body=None, headers=None, **_):
        u = urlparse(uri)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        self.calls.append((method, u.path, q, body))
        if u.path == "/session":
            return self.chunk(body, headers)
        if u.path.endswith("/reports"):
            if self.report_error and "engagedViews" in q["metrics"]:
                return self.ok({"error": {"message": "unsupported", "errors": [{"reason": "badRequest"}]}}, 400)
            if self.daily:
                return self.daily_report(q)
            names = ([q["dimensions"]] if "dimensions" in q else []) + q["metrics"].split(",")
            rows = [[{"video": "old1", "day": min(q["endDate"], self.last_day)}.get(n, i + 1) for i, n in enumerate(names)]]
            if q.get("dimensions") == "elapsedVideoTimeRatio":
                rows = [[0.01, 1.0, 0.5], [0.02, 0.6, 0.4], [0.03, 0.55, 0.4]]
            return self.ok({"columnHeaders": [{"name": n} for n in names], "rows": rows})
        if "/upload/" in u.path and u.path.endswith("/videos"):
            self.sessions += 1
            self.meta = json.loads(body)
            return self.ok({}, location="https://upload.test/session")
        if "/upload/" in u.path:
            return self.ok({"error": {"message": "no", "errors": [{"reason": "forbidden"}]}}, self.thumb_status) \
                if self.thumb_status != 200 else self.ok({})
        kind = u.path.rsplit("/", 1)[1]
        if kind == "search":
            return self.ok({"items": [{"id": {"videoId": i}} for i in self.found]})
        if kind == "channels" and "id" in q and q["id"] != ME:
            return self.ok({"items": [{"id": i, "statistics": {"subscriberCount": "500"}} for i in q["id"].split(",")]})
        if kind == "channels":
            return self.ok({"items": [{"id": self.owner, "snippet": {"title": "The Giggle Galaxy"}, "statistics": {},
                                       "contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]})
        if kind == "videos" and method == "GET":
            return self.ok({"items": [self.videos[i] for i in q["id"].split(",") if i in self.videos]})
        if kind == "videos":
            new = json.loads(body)
            for part in ("snippet", "status"):
                if part in new:
                    self.videos[new["id"]][part] = {**{"channelId": ME, "publishedAt": "x"}, **new[part]}
            return self.ok(new)
        if kind == "playlistItems" and method == "GET":
            return self.ok({"items": [] if "videoId" in q else [
                {"contentDetails": {"videoId": i}} for i in ([*self.videos] if self.daily else ["old1"])]})
        if kind == "playlists":
            return self.ok({"items": [{"id": "PL", "snippet": {"title": "Season 1", "channelId": ME},
                                       "contentDetails": {"itemCount": 1}}]})
        return self.ok({})

    def release(self, vid, published, views, kind="VIDEO_ON_DEMAND", duration="PT9M", **status):
        """A video with `views` on its release date (Pacific) and on each of the 29 days after."""
        self.add(vid, **status)
        self.videos[vid]["snippet"].update(publishedAt=published, title=vid)
        self.videos[vid]["contentDetails"]["duration"] = duration
        first = datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone(ZoneInfo("America/Los_Angeles")).date()
        self.daily[vid] = (kind, {(first + timedelta(days=i)).isoformat(): views for i in range(30)} if views else {})

    def daily_report(self, q):
        kind, days = self.daily.get(q["filters"].removeprefix("video=="), (None, {}))
        days = {d: n for d, n in days.items() if q["startDate"] <= d <= q["endDate"]}
        metrics = q["metrics"].split(",")
        if q.get("dimensions") == "day,creatorContentType":
            names, rows = ["day", "creatorContentType", *metrics], [[d, kind, n] for d, n in days.items()]
        else:
            assert "dimensions" not in q
            names, rows = metrics, [[sum(days.values())] * len(metrics)] if days else []
        return self.ok({"columnHeaders": [{"name": n} for n in names], "rows": rows})

    def chunk(self, body, headers):
        total = int(re.search(r"/(\d+)$", headers["Content-Range"])[1])
        if not headers["Content-Range"].startswith("bytes */"):
            if self.drop_after is not None and len(self.received) >= self.drop_after:
                raise ConnectionResetError
            start = int(re.match(r"bytes (\d+)-", headers["Content-Range"])[1])
            assert start == len(self.received), "sent the wrong part of the file"
            self.received += body.read() if hasattr(body, "read") else body
            if len(self.received) == total and self.lose_final:
                self.lose_final = False
                self.add("new1")
                raise ConnectionResetError
        if len(self.received) < total:
            extra = {"range": f"bytes=0-{len(self.received) - 1}"} if self.received else {}
            return httplib2.Response({"status": 308, **extra}), b""
        self.add("new1")
        return self.ok({"id": "new1"})


@pytest.fixture
def google(monkeypatch, tmp_path):
    fake = FakeGoogle()
    monkeypatch.setenv("YOUTUBE_CONNECTOR_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("YOUTUBE_CHANNEL_ID", raising=False)
    monkeypatch.setattr(auth, "service", lambda name: build(
        name, {"youtube": "v3", "youtubeAnalytics": "v2"}[name], http=fake, cache_discovery=False))
    monkeypatch.setattr(uploads, "CHUNK", 256 * 1024)
    monkeypatch.setattr(uploads, "_sleep", lambda s: None)
    api._verified.clear()
    uploads._threads.clear()
    return fake


@pytest.fixture
def episode(tmp_path):
    f = tmp_path / "ep's 6.mp4"
    f.write_bytes(bytes(range(256)) * 4096)  # 1 MB
    return f
