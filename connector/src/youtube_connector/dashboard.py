"""A read-only dashboard: a web page served on this computer only."""
import json
import re
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import parse_qs, urlsplit

import httplib2
from google.auth.exceptions import GoogleAuthError
from googleapiclient.errors import HttpError

from . import api, auth, recent, sample
from .errors import ConnectorError, describe_http_error

PORT = 8765
PERIODS = (7, 28, 90)
PAGES = 4  # of 50 uploads each
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript")}


class Reader:
    """The only calls the dashboard can make. Do not add one that changes the channel."""

    def __init__(self, module):
        self.channel, self.list_videos = module.channel, module.list_videos
        self.analytics, self.retention = module.analytics, module.retention


SOURCES = {"sample": Reader(sample), "live": Reader(api)}


def _attempt(fn, *args, **kwargs):
    """One failed report must not empty the whole page."""
    try:
        return {"data": fn(*args, **kwargs)}
    except ConnectorError as e:
        return {"error": str(e)}
    except HttpError as e:
        return {"error": describe_http_error(e)}
    except (OSError, httplib2.HttpLib2Error, GoogleAuthError) as e:
        return {"error": f"Could not reach YouTube ({type(e).__name__})."}


def _uploads(reader):
    videos, token = [], None
    for _ in range(PAGES):
        page = reader.list_videos(50, token)
        videos += page["videos"]
        token = page["next_page_token"]
        if not token:
            break
    now = datetime.now(timezone.utc)
    waiting = [v for v in videos if v["privacy"] == "private" and v["scheduled_for"]
               and datetime.fromisoformat(v["scheduled_for"].replace("Z", "+00:00")) > now]
    waiting.sort(key=lambda v: datetime.fromisoformat(v["scheduled_for"].replace("Z", "+00:00")))
    return {"videos": videos, "scheduled": waiting, "more": bool(token)}


def _recent(source, videos):
    now = datetime.now(timezone.utc)
    if source == "sample":
        return recent.summary(videos, sample.history(now), now)
    out = recent.summary(videos, recent.load(), now)
    recent.record(videos, now)
    return out


def _record_hourly(stop):
    """Note the view totals while the dashboard runs, whichever data the page shows."""
    while True:
        if auth.token_path().exists():
            uploads = _attempt(_uploads, SOURCES["live"])
            if "data" in uploads:
                _attempt(recent.record, uploads["data"]["videos"], datetime.now(timezone.utc))
        if stop.wait(3600):
            return


def overview(source, days):
    """Everything on the page except the retention curve."""
    reader = SOURCES[source]
    # The newest days are often incomplete, so stop three days back, as the connector does.
    end = date.today() - timedelta(days=3)
    start = end - timedelta(days=days - 1)
    out = {"source": source, "days": days, "start": start.isoformat(), "end": end.isoformat()}
    channel = _attempt(reader.channel)
    if "error" in channel:  # not signed in, or no connection: every other call would fail the same way
        return {**out, "error": channel["error"]}
    with ThreadPoolExecutor(4) as pool:
        jobs = {"uploads": pool.submit(_attempt, _uploads, reader)}
        for report in api.REPORTS:
            jobs[report] = pool.submit(_attempt, reader.analytics, report, start.isoformat(), end.isoformat(),
                                       compare_previous=report in ("overview", "shorts_vs_long"))
        out.update(channel=channel, **{name: job.result() for name, job in jobs.items()})
    uploads = out["uploads"]
    out["recent"] = _attempt(_recent, source, uploads["data"]["videos"]) if "data" in uploads else uploads
    return out


class Handler(BaseHTTPRequestHandler):
    """Answers GET only. Any other method gets the standard library's 501."""

    start_source = "sample"

    def do_GET(self):
        # A web site could point its own name at this computer; refuse any name but ours.
        if urlsplit(f"//{self.headers.get('Host', '')}").hostname not in ("127.0.0.1", "localhost"):
            return self._send(403, b"Open the dashboard at the address it printed.", "text/plain")
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path in FILES:
            name, kind = FILES[url.path]
            body = files(__package__).joinpath("dashboard_page", name).read_bytes()
            if name == "index.html":
                body = body.replace(b"{{source}}", self.start_source.encode())
            return self._send(200, body, kind)
        if url.path not in ("/api/overview", "/api/retention"):
            return self._send(404, b"Not found", "text/plain")
        source, days, video = query.get("source"), query.get("days", "28"), query.get("video", "")
        if source not in SOURCES:
            return self._json({"error": "source must be sample or live."}, 400)
        if url.path == "/api/retention":
            if not re.fullmatch(r"[\w-]{1,32}", video, re.ASCII):
                return self._json({"error": "That is not a video id."}, 400)
            return self._json(_attempt(SOURCES[source].retention, video))
        if days not in map(str, PERIODS):
            return self._json({"error": f"days must be one of {', '.join(map(str, PERIODS))}."}, 400)
        return self._json(overview(source, int(days)))

    def _json(self, value, status=200):
        self._send(status, json.dumps(value).encode(), "application/json")

    def _send(self, status, body, kind):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def make_server(source="sample", port=PORT):
    handler = type("Handler", (Handler,), {"start_source": source})
    try:
        return ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError:
        raise ConnectorError(f"Port {port} is in use. The dashboard may already be open at http://127.0.0.1:{port}. "
                             "Otherwise add --port with another number.") from None


def run(source="sample", port=PORT, open_browser=True):
    with make_server(source, port) as httpd:
        url = f"http://127.0.0.1:{httpd.server_port}"
        print(f"Dashboard with {source} data: {url}\nPress Control-C to stop.", flush=True)
        if open_browser:
            webbrowser.open(url)
        stop = threading.Event()
        threading.Thread(target=_record_hourly, args=(stop,), daemon=True).start()
        try:
            httpd.serve_forever()
        finally:
            stop.set()
