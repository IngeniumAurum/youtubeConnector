"""Reading and editing the channel."""
from datetime import date, timedelta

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


def _query(client, **q):
    result = client.reports().query(ids=f"channel=={auth.channel_id()}", **q).execute()
    names = [h["name"] for h in result.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in result.get("rows") or []]


def _day(text, name):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ConnectorError(f"{name} must look like 2026-12-01.") from None


def analytics(report="overview", start_date=None, end_date=None, video_id=None, compare_previous=False):
    if report not in REPORTS:
        raise ConnectorError(f"Report must be one of: {', '.join(REPORTS)}")
    # The newest days are often incomplete, so stop three days back by default.
    end = _day(end_date, "end_date") if end_date else date.today() - timedelta(days=3)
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
        args = {**query, "startDate": a.isoformat(), "endDate": b.isoformat()}
        try:
            return _query(client, metrics=",".join(metrics), **args)
        except HttpError as e:
            if e.resp.status != 400 or metrics == SAFE:
                raise
            rows = _query(client, metrics=",".join(SAFE), **args)
            out["notes"].append("YouTube does not offer every metric for this report, so only views and watch time are shown.")
            metrics = SAFE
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
