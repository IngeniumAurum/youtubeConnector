"""Checks made before anything is sent to YouTube."""
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .errors import ConnectorError

PRIVACY = ("public", "unlisted", "private")
VIDEO_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/x-m4v",
               ".webm": "video/webm", ".mkv": "video/x-matroska"}
IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def tag_length(tags):
    """YouTube counts separators, and quotes around tags with spaces."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(len(tags) - 1, 0)


def text_problems(title=None, description=None, tags=None):
    out = []
    if title is not None:
        if not title.strip():
            out.append("Title is empty.")
        if len(title) > 100:
            out.append(f"Title is {len(title)} characters; the limit is 100.")
    if description is not None and len(description) > 5000:
        out.append(f"Description is {len(description)} characters; the limit is 5000.")
    for name, text in (("Title", title), ("Description", description)):
        if text and re.search("[<>]", text):
            out.append(f"{name} contains < or >, which YouTube rejects.")
    if tags is not None and tag_length(tags) > 500:
        out.append(f"Tags count as {tag_length(tags)} characters; the limit is 500.")
    return out


def release_time(text, now=None):
    """Return a UTC time string. A past time would publish at once, so leave room."""
    now = now or datetime.now(timezone.utc)
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ConnectorError("Release time must look like 2027-01-05T18:00:00+05:30.") from None
    if when.tzinfo is None:
        raise ConnectorError("Release time needs a time zone, such as +05:30.")
    if when < now + timedelta(minutes=15):
        raise ConnectorError("Release time must be at least 15 minutes from now.")
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def require(problems):
    if problems:
        raise ConnectorError(" ".join(problems))


def media_file(path, types, max_bytes=None):
    p = Path(path).expanduser()
    if p.suffix.lower() not in types:
        raise ConnectorError(f"{p.name} must be one of: {', '.join(types)}")
    if not p.is_file():
        raise ConnectorError(f"File not found on this computer: {path}")
    p = p.resolve()
    if p.suffix.lower() not in types:
        raise ConnectorError("That name points to a different kind of file.")
    size = p.stat().st_size
    if size == 0:
        raise ConnectorError(f"{p.name} is empty.")
    if max_bytes and size > max_bytes:
        raise ConnectorError(f"{p.name} is {size / 1e6:.1f} MB; the limit is {max_bytes / 1e6:.0f} MB.")
    return p, types[p.suffix.lower()]


def fingerprint(path):
    s = os.stat(path)
    return [str(path), s.st_size, s.st_mtime_ns]


def code_for(payload):
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def gate(action, payload, preview, confirm):
    """Preview first. The code matches only the exact version that was previewed.

    Returns a preview to show, or None when the confirmed action may go ahead.
    """
    code = code_for([action, payload])
    if confirm == code:
        return None
    out = {"status": "needs_approval", "nothing_changed_yet": True, "preview": preview, "confirm": code,
           "next": "Show this preview to the user. After a clear yes, call again with the same values and this confirm code."}
    if confirm:
        out["note"] = "The confirm code does not match, because something changed since the preview. Show this new one."
    return out
