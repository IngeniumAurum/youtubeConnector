"""Views in the last 24 and 48 hours.

YouTube Analytics runs two to three days behind and has no hourly figures. Each video's public view total is close to live,
though, so the dashboard notes the totals about once an hour and subtracts. The notes stay in the private folder.
"""
import json
import threading
from datetime import datetime, timedelta

from . import auth

WINDOWS = (24, 48)
SLACK = timedelta(hours=2)  # how far a note may be from exactly 24 or 48 hours ago
GAP = timedelta(minutes=10)
KEEP = timedelta(days=4)
_lock = threading.Lock()


def _path():
    return auth.home() / f"view_history-{auth.channel_id()}.json"


def load():
    """Earlier notes, oldest first: [{"at": time, "views": {video id: total}}]."""
    try:
        notes = json.loads(_path().read_text(encoding="utf-8"))
        return [{"at": datetime.fromisoformat(n["at"]), "views": dict(n["views"])} for n in notes]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def totals(videos):
    return {v["id"]: int(v["views"]) for v in videos if v["views"] is not None}


def record(videos, now):
    with _lock:
        notes = [n for n in load() if now - KEEP <= n["at"] <= now]
        if notes and now - notes[-1]["at"] < GAP:
            return
        notes.append({"at": now, "views": totals(videos)})
        auth.write_private(_path(), json.dumps([{"at": n["at"].isoformat(), "views": n["views"]} for n in notes]))


def _gains(videos, note):
    """Views since a note. A video missing from it counts only if it was published later; otherwise its past is unknown."""
    out = {}
    for v in videos:
        if v["views"] is None:
            continue
        if v["id"] in note["views"]:
            out[v["id"]] = int(v["views"]) - note["views"][v["id"]]
        elif v["published_at"] and datetime.fromisoformat(v["published_at"].replace("Z", "+00:00")) >= note["at"]:
            out[v["id"]] = int(v["views"])
    return out


def summary(videos, notes, now):
    windows, gains = [], {}
    for hours in WINDOWS:
        want = now - timedelta(hours=hours)
        near = min(notes, key=lambda n: abs(n["at"] - want), default=None)
        complete = near is not None and abs(near["at"] - want) <= SLACK
        if not complete:  # not enough history: use what there is inside the window, if it is worth showing
            near = next((n for n in notes if want < n["at"] <= now - timedelta(hours=1)), None)
        first = near or next((n for n in notes if n["at"] > want), None)
        gains[hours] = _gains(videos, near) if near else {}
        windows.append({"hours": hours, "complete": complete, "views": sum(gains[hours].values()) if near else None,
                        "covers_hours": round((now - near["at"]).total_seconds() / 3600, 1) if near else None,
                        "ready_at": None if complete else ((first["at"] if first else now) + timedelta(hours=hours)).isoformat()})
    rows = [{"id": v["id"], "title": v["title"], "url": v["url"], **{f"h{h}": gains[h].get(v["id"]) for h in WINDOWS}}
            for v in videos]
    rows = [r for r in rows if any(r[f"h{h}"] for h in WINDOWS)]
    rows.sort(key=lambda r: [-(r[f"h{h}"] or 0) for h in WINDOWS])
    return {"windows": windows, "videos": rows[:10]}
