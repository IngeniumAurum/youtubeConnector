"""Invented numbers for the dashboard, in the same shapes that `api` returns.

Every report is added up from one table of views per video per day, so the numbers agree with each other. They say nothing
about the real channel.
"""
import math
import random
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache

from .api import REPORTS, VIEW_CHANGE
from .errors import ConnectorError

# id, title, days since release, seconds long, daily views once settled, average share watched, made for kids
VIDEOS = [
    ("sample-01", "Sample episode: The Wobbly Cake", 11, 552, 9, .46, True),
    ("sample-02", "Sample Short: Splat!", 16, 34, 16, .81, False),
    ("sample-03", "Sample episode: The Robot Who Sneezed", 25, 611, 7, .39, False),
    ("sample-04", "Sample Short: Dance Glitch", 33, 41, 13, .74, False),
    ("sample-05", "Sample race: Muddy Hill Cup", 47, 498, 10, .43, True),
    ("sample-06", "Sample song: Ten Bouncy Ducks", 62, 156, 21, .63, True),
    ("sample-07", "Sample Short: Zoom Zoom", 74, 28, 9, .86, False),
    ("sample-08", "Sample chase: The Last Acorn", 95, 387, 12, .52, True),
    ("sample-09", "Sample episode: Balloon Trouble", 121, 574, 8, .41, True),
    ("sample-10", "Sample podcast: How Do Rockets Steer?", 150, 1845, 4, .24, False),
    ("sample-11", "Sample Short: Oops Again", 204, 22, 11, .9, False),
    ("sample-12", "Sample episode: The Very First Mess", 290, 530, 6, .44, True),
]
SCHEDULED = [("sample-13", "Sample episode: The Upside-Down House", 2, 590), ("sample-14", "Sample Short: Boing!", 5, 31),
             ("sample-15", "Sample race: Snowy Loop", 9, 512)]
SPLITS = {  # invented shares of all views
    "traffic_sources": {"SHORTS": 34, "YT_SEARCH": 22, "RELATED_VIDEO": 18, "SUBSCRIBER": 9, "YT_CHANNEL": 6, "EXT_URL": 5,
                        "PLAYLIST": 4, "NO_LINK_OTHER": 2},
    "search_terms": {"sample: funny cake cartoon": 7, "sample: cartoon for kids": 5, "sample: duck song": 4,
                     "sample: racing cars cartoon": 3, "sample: how do rockets steer": 2, "sample: squirrel chase": 1},
    "countries": {"IN": 31, "US": 22, "GB": 11, "CA": 8, "AU": 6, "PH": 6, "DE": 5, "BR": 4, "ZA": 4, "AE": 3},
    "devices": {"MOBILE": 58, "TV": 19, "DESKTOP": 12, "TABLET": 11},
}


def channel():
    lifetime = [_lifetime(v) for v in VIDEOS]
    return {"id": "sample", "title": "The Giggle Galaxy (sample data)", "handle": None, "subscribers": "684",
            "views": str(sum(n["views"] for n in lifetime)), "videos": str(len(VIDEOS))}


def list_videos(limit=25, page_token=None):
    now = datetime.now(timezone.utc)
    rows = [_video(v[0], v[1], _at(date.today() + timedelta(days=v[2])), v[3], now) for v in reversed(SCHEDULED)]
    for v in VIDEOS:
        n = _lifetime(v)
        rows.append({**_video(v[0], v[1], None, v[3], _at(_released(v))), "privacy": "public", "made_for_kids": v[6],
                     "views": str(n["views"]), "likes": str(n["likes"]), "comments": None if v[6] else str(n["comments"])})
    first = int(page_token or 0)
    more = first + limit < len(rows)
    return {"videos": rows[first:first + limit], "next_page_token": str(first + limit) if more else None}


def history(now):
    """Notes from 24 and 48 hours ago, in the shape that `recent.load` returns."""
    today, notes = date.today(), []
    for ago in (2, 1):
        views = {v[0]: _lifetime(v)["views"] - _total(_cells([v], today - timedelta(days=ago), today - timedelta(days=1)))["views"]
                 for v in VIDEOS}
        notes.append({"at": now - timedelta(days=ago), "views": views})
    return notes


def analytics(report="overview", start_date=None, end_date=None, video_id=None, compare_previous=False):
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    out = {"report": report, "notes": [],
           "period": {"start": start_date, "end": end_date, "rows": _rows(report, start, end)}}
    first = start
    if compare_previous:
        last = start - timedelta(days=1)
        first = last - (end - start)
        out["previous"] = {"start": first.isoformat(), "end": last.isoformat(), "rows": _rows(report, first, last)}
    if first < VIEW_CHANGE <= end:
        out["notes"].append("YouTube changed view counting on 27 August 2026. Compare engagedViews across that date, not views.")
    return out


def retention(video_id, start_date=None, end_date=None):
    v = next((v for v in VIDEOS if v[0] == video_id), None)
    if v is None:
        raise ConnectorError("There is no sample video with that id.")
    rng, level, curve = random.Random(video_id), 1.04, []
    cliffs = {rng.randint(15, 85): rng.uniform(.03, .07) for _ in range(3)}
    floor = max(.04, v[5] - .3)
    for i in range(1, 101):
        level -= (level - floor) * (.07 if i < 8 else .012) + cliffs.get(i, 0) - rng.uniform(0, .004)
        curve.append({"elapsedVideoTimeRatio": i / 100, "audienceWatchRatio": round(max(level, .02), 4),
                      "relativeRetentionPerformance": round(min(1, max(0, .5 + (v[5] - .5) / 2 + rng.uniform(-.05, .05))), 3)})
    drops = sorted(({"at": b["elapsedVideoTimeRatio"], "lost": round(a["audienceWatchRatio"] - b["audienceWatchRatio"], 4)}
                    for a, b in zip(curve, curve[1:])), key=lambda d: -d["lost"])[:5]
    return {"title": v[1], "duration": _iso(v[3]), "curve": curve, "biggest_drops": [d for d in drops if d["lost"] > 0],
            "notes": ["`at` is the share of the video that has played: 0.25 is a quarter of the way in."]}


# ---------- the table behind it ----------

def _released(v):
    return date.today() - timedelta(days=v[2])


def _at(day):
    return datetime.combine(day, time(13, 30), timezone.utc)


def _iso(seconds):
    return f"PT{seconds // 60}M{seconds % 60}S" if seconds >= 60 else f"PT{seconds}S"


def _video(vid, title, release, seconds, published):
    return {"id": vid, "title": title, "published_at": published.strftime("%Y-%m-%dT%H:%M:%SZ"), "duration": _iso(seconds),
            "privacy": "private", "scheduled_for": release.strftime("%Y-%m-%dT%H:%M:%SZ") if release else None,
            "made_for_kids": False, "views": "0", "likes": "0", "comments": "0", "url": None}


@lru_cache(maxsize=20_000)
def _cell(v, day, released):
    """One video on one day."""
    age = (day - released).days
    if age < 0:
        return None
    rng = random.Random(f"{v[0]} {day.isoformat()}")
    engaged = round(v[4] * (1 + 5 * math.exp(-age / 5)) * (1.3 if day.weekday() >= 5 else 1) * rng.uniform(.6, 1.4))
    short = _is_short(v)
    views = round(engaged * ((1.45 if short else 1.12) if day >= VIEW_CHANGE else 1))
    return {"views": views, "engagedViews": engaged, "minutes": engaged * v[3] * v[5] * rng.uniform(.93, 1.07) / 60,
            "share": v[5] * 100, "subscribersGained": sum(rng.random() < .012 for _ in range(engaged)),
            "likes": sum(rng.random() < .035 for _ in range(engaged)),
            "comments": 0 if v[6] else sum(rng.random() < .006 for _ in range(engaged))}


def _is_short(v):
    return "Short:" in v[1]


def _cells(videos, start, end):
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    return [c for v in videos for d in days if (c := _cell(v, d, _released(v)))]


def _lifetime(v):
    return _total(_cells([v], _released(v), date.today() - timedelta(days=1)))


def _total(cells):
    t = {k: sum(c[k] for c in cells) for k in ("views", "engagedViews", "minutes", "subscribersGained", "likes", "comments")}
    engaged = t["engagedViews"]
    return {"views": t["views"], "engagedViews": engaged, "estimatedMinutesWatched": round(t["minutes"]),
            "averageViewDuration": round(t["minutes"] * 60 / engaged) if engaged else 0,
            "averageViewPercentage": round(sum(c["share"] * c["engagedViews"] for c in cells) / engaged, 2) if engaged else 0,
            "subscribersGained": t["subscribersGained"], "likes": t["likes"], "comments": t["comments"]}


def _rows(report, start, end):
    if report not in REPORTS:
        raise ConnectorError(f"Report must be one of: {', '.join(REPORTS)}")
    dimension, metrics, _ = REPORTS[report]
    if report == "overview":
        return [_total(_cells(VIDEOS, start, end))]
    if report == "daily":
        days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
        return [{"day": d.isoformat(), **_total(_cells(VIDEOS, d, d))} for d in days]
    if report == "top_videos":
        rows = [{"video": v[0], **_total(cells), "title": v[1]} for v in VIDEOS if (cells := _cells([v], start, end))]
        return sorted(rows, key=lambda r: -r["views"])
    if report == "shorts_vs_long":
        kinds = (("shorts", [v for v in VIDEOS if _is_short(v)]), ("videoOnDemand", [v for v in VIDEOS if not _is_short(v)]))
        return [{"creatorContentType": k, **_total(_cells(vs, start, end))} for k, vs in kinds]
    whole, shares = _total(_cells(VIDEOS, start, end)), SPLITS[report]
    # The search terms are only part of the search traffic; every other split covers all views.
    parts = 100 if report == "search_terms" else sum(shares.values())
    counts = {k: whole["views"] * s // parts for k, s in shares.items()}
    if report != "search_terms":
        counts[next(iter(counts))] += whole["views"] - sum(counts.values())
    rows = []
    for name, views in counts.items():
        part = views / whole["views"] if whole["views"] else 0
        row = {dimension: name, "views": views, "engagedViews": round(whole["engagedViews"] * part),
               "estimatedMinutesWatched": round(whole["estimatedMinutesWatched"] * part),
               "averageViewDuration": whole["averageViewDuration"], "averageViewPercentage": whole["averageViewPercentage"]}
        rows.append({k: row[k] for k in (dimension, *metrics)})
    return sorted(rows, key=lambda r: -r["views"])
