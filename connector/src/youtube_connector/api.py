"""Reading and editing the channel."""
import re
from datetime import date, datetime, time, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from . import auth, rules
from .errors import LOGIN_HINT, ConnectorError

STATUS_FIELDS = ("privacyStatus", "publishAt", "license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids")
SNIPPET_FIELDS = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")
_verified = set()


def youtube():
    """A Data API client, after checking that the sign-in is for the expected channel."""
    yt = auth.service("youtube")
    want = auth.channel_id()
    if want not in _verified:
        items = yt.channels().list(part="id", mine=True).execute().get("items", [])
        if want not in [c["id"] for c in items]:
            raise ConnectorError("The saved sign-in is for a different channel. Nothing was changed. "
                                 f"{LOGIN_HINT} and pick the right channel.")
        _verified.add(want)
    return yt


def channel():
    items = youtube().channels().list(part="snippet,statistics", id=auth.channel_id()).execute().get("items", [])
    if not items:
        raise ConnectorError("YouTube did not return the channel.")
    c = items[0]
    s = c.get("statistics", {})
    return {"id": c["id"], "title": c["snippet"]["title"], "handle": c["snippet"].get("customUrl"),
            "subscribers": s.get("subscriberCount"), "views": s.get("viewCount"), "videos": s.get("videoCount")}


def _videos(yt, ids, parts):
    found = []
    for i in range(0, len(ids), 50):
        found += yt.videos().list(part=parts, id=",".join(ids[i:i + 50]), maxResults=50).execute().get("items", [])
    return found


def _brief(v):
    s, st = v.get("snippet", {}), v.get("status", {})
    n = v.get("statistics", {})
    return {"id": v["id"], "title": s.get("title"), "published_at": s.get("publishedAt"),
            "duration": v.get("contentDetails", {}).get("duration"), "privacy": st.get("privacyStatus"),
            "scheduled_for": st.get("publishAt"), "made_for_kids": st.get("madeForKids"),
            "views": n.get("viewCount"), "likes": n.get("likeCount"), "comments": n.get("commentCount"),
            "url": f"https://youtu.be/{v['id']}"}


def list_videos(limit=25, page_token=None):
    yt = youtube()
    limit = max(1, min(limit, 50))
    me = yt.channels().list(part="contentDetails", id=auth.channel_id()).execute()["items"][0]
    uploads = me["contentDetails"]["relatedPlaylists"]["uploads"]
    page = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=limit, pageToken=page_token).execute()
    ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
    by_id = {v["id"]: _brief(v) for v in _videos(yt, ids, "snippet,contentDetails,status,statistics")}
    return {"videos": [by_id[i] for i in ids if i in by_id], "next_page_token": page.get("nextPageToken")}


def search(query="", channel_id=None, order="relevance", length="any", published_after=None, region=None, limit=10):
    """Public videos from all of YouTube, with the size of each channel so that results can be compared fairly."""
    if not query.strip() and not channel_id:
        raise ConnectorError("Give a query, a channel_id, or both.")
    args = {"part": "id", "type": "video", "order": order, "videoDuration": length, "maxResults": max(1, min(limit, 50))}
    if query.strip():
        args["q"] = query
    if channel_id:
        args["channelId"] = channel_id
    if published_after:
        args["publishedAfter"] = _day(published_after, "published_after").isoformat() + "T00:00:00Z"
    if region:
        args["regionCode"] = region
    yt = youtube()
    ids = [i["id"]["videoId"] for i in yt.search().list(**args).execute().get("items", [])]
    videos = {v["id"]: v for v in _videos(yt, ids, "snippet,contentDetails,statistics,status")} if ids else {}
    owners = list(dict.fromkeys(v["snippet"]["channelId"] for v in videos.values()))
    sizes = {c["id"]: c.get("statistics", {}).get("subscriberCount") for c in yt.channels().list(
        part="statistics", id=",".join(owners), maxResults=50).execute().get("items", [])} if owners else {}
    out = []
    for v in (videos[i] for i in ids if i in videos):
        b, owner = _brief(v), v["snippet"]["channelId"]
        out.append({**{k: b[k] for k in ("id", "title", "url", "published_at", "duration", "made_for_kids", "views", "likes",
                                        "comments")},
                    "channel": v["snippet"].get("channelTitle"), "channel_id": owner,
                    "channel_subscribers": sizes.get(owner), "is_ours": owner == auth.channel_id()})
    return {"videos": out, "notes": ["Empty counts are hidden or turned off, not zero."] if out else ["No videos matched."]}


def own_video(yt, video_id, parts="snippet,status"):
    items = _videos(yt, [video_id], parts)
    if not items:
        raise ConnectorError(f"YouTube cannot find video {video_id}.")
    if items[0]["snippet"]["channelId"] != auth.channel_id():
        raise ConnectorError("That video belongs to another channel.")
    return items[0]


def video(video_id):
    v = own_video(youtube(), video_id, "snippet,status,contentDetails,statistics,processingDetails")
    out = _brief(v)
    out.update(description=v["snippet"].get("description"), tags=v["snippet"].get("tags", []),
               category_id=v["snippet"].get("categoryId"), upload_status=v["status"].get("uploadStatus"),
               failure=v["status"].get("failureReason") or v["status"].get("rejectionReason"),
               processing=v.get("processingDetails", {}).get("processingStatus"))
    return out


def update_video(video_id, title=None, description=None, tags=None, category_id=None, privacy=None,
                 publish_at=None, made_for_kids=None, contains_synthetic_media=None, cancel_schedule=False, confirm=None):
    rules.require(rules.text_problems(title, description, tags))
    if privacy is not None and privacy not in rules.PRIVACY:
        raise ConnectorError("Privacy must be public, unlisted or private.")
    if cancel_schedule and (publish_at is not None or privacy not in (None, "private")):
        raise ConnectorError("cancel_schedule keeps the video private, so do not combine it with publish_at or another privacy.")
    yt = youtube()
    v = own_video(yt, video_id)
    snippet = {k: v["snippet"][k] for k in SNIPPET_FIELDS if k in v["snippet"]}
    status = {k: v["status"][k] for k in STATUS_FIELDS if k in v["status"]}
    status.setdefault("selfDeclaredMadeForKids", v["status"].get("madeForKids", False))
    new_snippet, new_status = dict(snippet), dict(status)
    for key, value in (("title", title), ("description", description), ("tags", tags), ("categoryId", category_id)):
        if value is not None:
            new_snippet[key] = value
    if privacy is not None:
        new_status["privacyStatus"] = privacy
        if privacy != "private":
            new_status.pop("publishAt", None)
    if cancel_schedule:
        new_status.pop("publishAt", None)
    if publish_at is not None:
        if new_status.get("privacyStatus") != "private":
            raise ConnectorError("Only a private video that has never been public can be scheduled.")
        new_status["publishAt"] = rules.release_time(publish_at)
    if made_for_kids is not None:
        new_status["selfDeclaredMadeForKids"] = made_for_kids
    if contains_synthetic_media is not None:
        new_status["containsSyntheticMedia"] = contains_synthetic_media

    body, before, after = {"id": video_id}, {}, {}
    for part, old, new in (("snippet", snippet, new_snippet), ("status", status, new_status)):
        if old != new:
            body[part] = new
            for k in sorted(set(old) | set(new)):
                if old.get(k) != new.get(k):
                    before[k], after[k] = old.get(k), new.get(k)
    if not after:
        out = {"status": "no_change", "video_id": video_id}
        if status.get("publishAt"):
            out.update(scheduled_for=status["publishAt"],
                       note="This video is still scheduled to go public then. To stop that, use cancel_schedule.")
        return out
    if "status" in body and contains_synthetic_media is None:
        raise ConnectorError("Also pass contains_synthetic_media (true or false). YouTube does not reveal the current "
                             "answer, and changing visibility, schedule or audience could clear it. Ask the user.")
    preview = {"video": v["snippet"]["title"], "video_id": video_id, "before": before, "after": after}
    if new_status.get("publishAt"):
        preview["goes_public_at"] = new_status["publishAt"]
    held = rules.gate("update", [body, before], preview, confirm)
    if held:
        return held
    yt.videos().update(part=",".join(k for k in body if k != "id"), body=body).execute()
    return {"status": "updated", "changed": after, "video": video(video_id)}


def set_thumbnail(video_id, image_path, confirm=None):
    path, mime = rules.media_file(image_path, rules.IMAGE_TYPES, 2_000_000)
    yt = youtube()
    v = own_video(yt, video_id)
    held = rules.gate("thumbnail", [video_id, rules.fingerprint(path)],
                      {"video": v["snippet"]["title"], "video_id": video_id, "new_thumbnail": str(path)}, confirm)
    if held:
        return held
    yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(path), mimetype=mime)).execute()
    return {"status": "thumbnail_set", "video_id": video_id}


def playlists():
    yt, out, token = youtube(), [], None
    while True:
        page = yt.playlists().list(part="snippet,contentDetails,status", mine=True, maxResults=50, pageToken=token).execute()
        out += [{"id": p["id"], "title": p["snippet"]["title"], "videos": p["contentDetails"]["itemCount"],
                 "privacy": p.get("status", {}).get("privacyStatus")} for p in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            return {"playlists": out}


def add_to_playlist(video_id, playlist_id, confirm=None):
    yt = youtube()
    v = own_video(yt, video_id)
    lists = yt.playlists().list(part="snippet", id=playlist_id).execute().get("items", [])
    if not lists or lists[0]["snippet"]["channelId"] != auth.channel_id():
        raise ConnectorError("That playlist is not on this channel.")
    if yt.playlistItems().list(part="id", playlistId=playlist_id, videoId=video_id).execute().get("items"):
        return {"status": "already_in_playlist"}
    held = rules.gate("playlist", [video_id, playlist_id],
                      {"video": v["snippet"]["title"], "playlist": lists[0]["snippet"]["title"]}, confirm)
    if held:
        return held
    yt.playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
    return {"status": "added", "video_id": video_id, "playlist_id": playlist_id}


# ---------- analytics ----------

FULL = ["views", "engagedViews", "estimatedMinutesWatched", "averageViewDuration", "averageViewPercentage",
        "subscribersGained", "likes", "comments"]
WATCH = FULL[:5]
SAFE = ["views", "estimatedMinutesWatched"]
REPORTS = {  # name: (dimensions, metrics, extra query settings)
    "overview": (None, FULL, {}),
    "daily": ("day", FULL, {"sort": "day"}),
    "top_videos": ("video", FULL, {"sort": "-views", "maxResults": 25}),
    "shorts_vs_long": ("creatorContentType", FULL, {}),
    "traffic_sources": ("insightTrafficSourceType", WATCH, {"sort": "-views"}),
    "search_terms": ("insightTrafficSourceDetail", WATCH,
                     {"sort": "-views", "maxResults": 25, "filters": "insightTrafficSourceType==YT_SEARCH"}),
    "countries": ("country", WATCH, {"sort": "-views", "maxResults": 25}),
    "devices": ("deviceType", WATCH, {"sort": "-views"}),
}
VIEW_CHANGE = date(2026, 8, 27)
SETTLE_DAYS = 3  # the newest days are often incomplete


def _query(client, **q):
    result = client.reports().query(ids=f"channel=={auth.channel_id()}", **q).execute()
    names = [h["name"] for h in result.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in result.get("rows") or []]


def _query_or_safe(client, metrics, notes, **q):
    """Rows and the metrics they hold: only views and watch time when YouTube refuses the full set."""
    try:
        return _query(client, metrics=",".join(metrics), **q), metrics
    except HttpError as e:
        if e.resp.status != 400 or metrics == SAFE:
            raise
        rows = _query(client, metrics=",".join(SAFE), **q)
        notes.append("YouTube does not offer every metric for this report, so only views and watch time are shown.")
        return rows, SAFE


def _day(text, name):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ConnectorError(f"{name} must look like 2026-12-01.") from None


def analytics(report="overview", start_date=None, end_date=None, video_id=None, compare_previous=False):
    if report not in REPORTS:
        raise ConnectorError(f"Report must be one of: {', '.join(REPORTS)}")
    end = _day(end_date, "end_date") if end_date else date.today() - timedelta(days=SETTLE_DAYS)
    start = _day(start_date, "start_date") if start_date else end - timedelta(days=27)
    if start > end:
        raise ConnectorError("start_date is after end_date.")
    yt = youtube()
    client = auth.service("youtubeAnalytics")
    dims, metrics, extra = REPORTS[report]
    query = {k: v for k, v in extra.items()}
    if dims:
        query["dimensions"] = dims
    if video_id:
        own_video(yt, video_id)
        query["filters"] = ";".join(filter(None, [query.get("filters"), f"video=={video_id}"]))
    out = {"report": report, "notes": []}

    def run(a, b):
        nonlocal metrics
        rows, metrics = _query_or_safe(client, metrics, out["notes"], **query, startDate=a.isoformat(), endDate=b.isoformat())
        return rows

    rows = run(start, end)
    out["period"] = {"start": start.isoformat(), "end": end.isoformat(), "rows": rows}
    first = start
    if compare_previous:
        length = end - start + timedelta(days=1)
        first = start - length
        previous = run(first, start - timedelta(days=1))
        out["previous"] = {"start": first.isoformat(), "end": (start - timedelta(days=1)).isoformat(), "rows": previous}
    if report == "top_videos":
        every = rows + out.get("previous", {}).get("rows", [])
        ids = list(dict.fromkeys(r["video"] for r in every))
        titles = {v["id"]: v["snippet"]["title"] for v in _videos(yt, ids, "snippet")} if ids else {}
        for r in every:
            r["title"] = titles.get(r["video"], "(deleted or unavailable)")
    if first < VIEW_CHANGE <= end:
        out["notes"].append("YouTube changed view counting on 27 August 2026. Compare engagedViews across that date, not views.")
    if not rows:
        out["notes"].append("YouTube returned no rows. That means no reported data, not zero views.")
    return out


def retention(video_id, start_date=None, end_date=None):
    yt = youtube()
    v = own_video(yt, video_id, "snippet,contentDetails,status")
    start = _day(start_date, "start_date") if start_date else date.fromisoformat(v["snippet"]["publishedAt"][:10])
    end = _day(end_date, "end_date") if end_date else date.today()
    if start > end:
        raise ConnectorError("start_date is after end_date.")
    rows = _query(auth.service("youtubeAnalytics"), dimensions="elapsedVideoTimeRatio",
                  metrics="audienceWatchRatio,relativeRetentionPerformance", filters=f"video=={video_id}",
                  startDate=start.isoformat(), endDate=end.isoformat())
    drops = sorted(({"at": b["elapsedVideoTimeRatio"], "lost": round(a["audienceWatchRatio"] - b["audienceWatchRatio"], 4)}
                    for a, b in zip(rows, rows[1:])), key=lambda d: -d["lost"])[:5]
    return {"title": v["snippet"]["title"], "duration": v["contentDetails"]["duration"], "curve": rows,
            "biggest_drops": [d for d in drops if d["lost"] > 0],
            "notes": ["`at` is the share of the video that has played: 0.25 is a quarter of the way in."] if rows
            else ["YouTube has no retention data for this video yet."]}


# ---------- same-age comparison ----------

PACIFIC = ZoneInfo("America/Los_Angeles")  # Analytics days start and end at midnight Pacific time
FORMATS = {"shorts": "short", "videoondemand": "long", "livestream": "live"}  # YouTube writes these in more than one style
SHORT_MAX_SECONDS = 185  # Shorts run up to 3 minutes; the rest is room for rounding
MAX_UPLOADS, MAX_CHECKED = 500, 60


def _now():
    return datetime.now(PACIFIC)


def _pacific(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(PACIFIC)


def _seconds(duration):
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duration or "")
    return sum(int(n or 0) * unit for n, unit in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def _released(v):
    """When a video went public, in Pacific time, or None. For other videos publishedAt is only the upload time."""
    if v["status"].get("privacyStatus") != "public" or v["snippet"].get("liveBroadcastContent") == "upcoming":
        return None
    return _pacific(v["snippet"]["publishedAt"])


def _window(released, days):
    """The release date and the days after it, as `days` calendar dates."""
    return released.date(), released.date() + timedelta(days=days - 1)


def _format(client, video_id, start, end):
    """What YouTube itself counted the video as, or None when it reports nothing."""
    views = {}
    for row in _query(client, dimensions="day,creatorContentType", metrics="views", filters=f"video=={video_id}",
                      startDate=start.isoformat(), endDate=end.isoformat()):
        kind = FORMATS.get(row["creatorContentType"].replace("_", "").lower())
        if kind:
            views[kind] = views.get(kind, 0) + row["views"]
    return max(views, key=views.get) if views else None


def _uploads(yt):
    """Up to MAX_UPLOADS uploads, and whether there are more."""
    me = yt.channels().list(part="contentDetails", id=auth.channel_id()).execute()["items"][0]
    playlist, ids, token = me["contentDetails"]["relatedPlaylists"]["uploads"], [], None
    while True:
        page = yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token or len(ids) >= MAX_UPLOADS:
            return _videos(yt, list(dict.fromkeys(ids)), "snippet,contentDetails,status"), bool(token)


def compare_same_age(video_id, days=7, limit=10):
    """One video's first days against the same first days of earlier videos in the same format."""
    if not 1 <= days <= 365:
        raise ConnectorError("days must be from 1 to 365.")
    limit = max(1, min(limit, 25))
    yt = youtube()
    v = own_video(yt, video_id, "snippet,contentDetails,status")
    out = {"video_id": video_id, "title": v["snippet"]["title"], "days": days}
    released = _released(v)
    if not released:
        planned = v["status"].get("publishAt")
        if planned:
            when = _pacific(planned)
            ready = _window(when, days)[1] + timedelta(days=SETTLE_DAYS)
            out.update(scheduled_for=planned, comparable_from=ready.isoformat())
        return {**out, "status": "not_released",
                "notes": ["This video is not public yet, so it has no age to compare." if planned
                          else "This video is not public (private, unlisted or upcoming), so it has no release date to compare from."]}
    settled = _now().date() - timedelta(days=SETTLE_DAYS)
    start, end = _window(released, days)
    out["released_at"] = released.isoformat()
    if end > settled:
        complete = max(0, (settled - start).days + 1)
        note = f"Only {complete} of the first {days} days have complete data."
        if complete:
            note += f" Call again with days={complete} to compare that much now."
        return {**out, "status": "too_new", "complete_days": complete,
                "comparable_from": (end + timedelta(days=SETTLE_DAYS)).isoformat(), "notes": [note]}

    client = auth.service("youtubeAnalytics")
    kind = _format(client, video_id, start, end)
    if not kind:
        return {**out, "status": "no_data",
                "notes": ["YouTube reports no data for this video in that time. That is unknown, not zero views."]}
    notes, metrics = [], FULL

    def measure(item, when):
        nonlocal metrics
        a, b = _window(when, days)
        rows, metrics = _query_or_safe(client, metrics, notes, filters=f"video=={item['id']}",
                                       startDate=a.isoformat(), endDate=b.isoformat())
        midnight = datetime.combine(a + timedelta(days=1), time(), PACIFIC)
        return {"video_id": item["id"], "title": item["snippet"]["title"], "released_at": when.isoformat(),
                "start": a.isoformat(), "end": b.isoformat(),
                "hours_on_first_day": round((midnight.timestamp() - when.timestamp()) / 3600, 1), **(rows[0] if rows else {})}

    this = measure(v, released)
    uploads, more = _uploads(yt)
    earlier = sorted(((when, u) for u in uploads if u["id"] != video_id and (when := _released(u)) and when < released),
                     key=lambda pair: pair[0], reverse=True)
    older, no_data, checked = [], [], 0
    for when, u in earlier:
        if len(older) == limit or checked == MAX_CHECKED:
            break
        if kind == "short" and _seconds(u["contentDetails"].get("duration")) > SHORT_MAX_SECONDS:
            continue
        checked += 1
        found = _format(client, u["id"], *_window(when, days))
        if not found:
            no_data.append({"video_id": u["id"], "title": u["snippet"]["title"]})
        elif found == kind:
            older.append(measure(u, when))
    if len(older) < limit and (more or checked == MAX_CHECKED):
        notes.append("Not every older upload was checked, so there may be more to compare with.")
    if no_data:
        notes.append("Videos in no_data were left out: YouTube reports nothing for their first days, which is not zero views.")

    out.update(status="compared" if older else "nothing_to_compare", format=kind, this_video=this, older_videos=older,
               no_data=no_data, notes=notes)
    if not older:
        notes.append(f"No earlier public {kind} video with data was found.")
        return out
    summary = out["summary"] = {}
    for m in metrics:
        past = [o[m] for o in older if o.get(m) is not None]
        if this.get(m) is None or not past:
            continue
        mid = median(past)
        summary[m] = {"this_video": this[m], "older_median": mid, "older_low": min(past), "older_high": max(past),
                      "times_median": round(this[m] / mid, 2) if mid else None,
                      "higher_than": f"{sum(this[m] > p for p in past)} of {len(past)}"}
    if len(older) < 5:
        notes.append(f"This rests on only {len(older)} older video(s), so treat it as an early sign.")
    if min(date.fromisoformat(o["start"]) for o in older) < VIEW_CHANGE <= end:
        notes.append("YouTube changed view counting on 27 August 2026. Compare engagedViews here, not views.")
    notes.append("Day 1 is the release date in Pacific time, so it is shorter for a video released late that day. "
                 "See hours_on_first_day.")
    return out
