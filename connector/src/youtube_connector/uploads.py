"""Uploads run in the background and can resume, so a dropped connection never makes a duplicate."""
import json
import os
import random
import threading
import time
import uuid
from datetime import datetime, timezone

import httplib2
from google.auth.exceptions import GoogleAuthError
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from . import api, auth, rules
from .errors import ConnectorError, describe_http_error

CHUNK = 8 * 1024 * 1024
MAX_FAILURES = 8
RETRY_STATUS = {500, 502, 503, 504}
_threads = {}
_lock = threading.Lock()
_sleep = time.sleep


def _dir():
    path = auth.home() / "uploads"
    path.mkdir(exist_ok=True, mode=0o700)
    return path


def _save(job):
    auth.write_private(_dir() / f"{job['id']}.json", json.dumps(job, ensure_ascii=False, indent=1))


def _running(job):
    if job.get("pid") == os.getpid():
        thread = _threads.get(job["id"])
        return bool(thread and thread.is_alive())
    # Another copy of the connector (say, Claude desktop beside Claude Code) may be sending it.
    try:
        os.kill(job["pid"], 0)
        recent = time.time() - (_dir() / f"{job['id']}.json").stat().st_mtime < 30 * 60
        return recent
    except (OSError, KeyError, TypeError):
        return False


def _load(job_id):
    try:
        name = uuid.UUID(job_id).hex
        job = json.loads((_dir() / f"{name}.json").read_text(encoding="utf-8"))
    except (ValueError, OSError, AttributeError):
        raise ConnectorError("No upload with that job_id.") from None
    if job["state"] == "uploading" and not _running(job):
        # Read again: the thread may have finished between the two checks.
        job = json.loads((_dir() / f"{name}.json").read_text(encoding="utf-8"))
        if job["state"] == "uploading":
            job["state"] = "interrupted"
    return job


def _all():
    return [_load(p.stem) for p in _dir().glob("*.json")]


def _public(job):
    keep = ("id", "state", "percent", "title", "video_id", "error", "warnings", "privacy", "publish_at", "started")
    out = {("job_id" if k == "id" else k): job[k] for k in keep if job.get(k) not in (None, [])}
    if job.get("video_id"):
        out["url"] = f"https://youtu.be/{job['video_id']}"
    out["next"] = {
        "uploading": "Check youtube_upload_status again in about 30 seconds.",
        "interrupted": "Call youtube_resume_upload. Do not start a new upload.",
        "uploaded": "Check youtube_video until processing has succeeded before saying that it is ready.",
        "failed": "Check youtube_list_videos before trying again, in case the video arrived.",
        "cancelled": "Call youtube_upload to send the file again, with a new preview and approval.",
    }[job["state"]]
    if job["state"] == "interrupted" and _too_late(job):
        out["next"] = "The release time is too close or has passed. Call youtube_cancel_upload, then ask the user for a new time."
    return out


def _too_late(job):
    """True when the approved release time can no longer be met by a video that has not arrived yet."""
    if not job.get("publish_at") or job["video_id"]:
        return False
    try:
        rules.release_time(job["publish_at"])
    except ConnectorError:
        return True
    return False


def start(video_path, title, description, tags, category_id, privacy, made_for_kids, contains_synthetic_media,
          publish_at=None, thumbnail_path=None, playlist_id=None, notify_subscribers=True, allow_duplicate=False,
          confirm=None):
    rules.require(rules.text_problems(title, description, tags))
    if privacy not in rules.PRIVACY:
        raise ConnectorError("Privacy must be public, unlisted or private.")
    path, mime = rules.media_file(video_path, rules.VIDEO_TYPES)
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids,
              "containsSyntheticMedia": contains_synthetic_media}
    if publish_at:
        if privacy != "private":
            raise ConnectorError("To schedule a video, set privacy to private and give publish_at.")
        status["publishAt"] = rules.release_time(publish_at)
    thumb = rules.media_file(thumbnail_path, rules.IMAGE_TYPES, 2_000_000)[0] if thumbnail_path else None
    yt = api.youtube()
    playlist = None
    if playlist_id:
        found = yt.playlists().list(part="snippet", id=playlist_id).execute().get("items", [])
        if not found or found[0]["snippet"]["channelId"] != auth.channel_id():
            raise ConnectorError("That playlist is not on this channel.")
        playlist = found[0]["snippet"]["title"]
    body = {"snippet": {"title": title, "description": description, "tags": tags, "categoryId": category_id,
                        "defaultLanguage": "en"}, "status": status}
    file_id = rules.fingerprint(path)
    payload = [body, file_id, rules.fingerprint(thumb) if thumb else None, playlist_id, notify_subscribers, allow_duplicate]
    preview = {"file": str(path), "size_mb": round(file_id[1] / 1e6, 1), "title": title, "description": description,
               "tags": tags, "category_id": category_id, "privacy": privacy, "publish_at": publish_at,
               "made_for_kids": made_for_kids, "contains_synthetic_media": contains_synthetic_media,
               "thumbnail": str(thumb) if thumb else None, "playlist": playlist, "notify_subscribers": notify_subscribers}
    held = rules.gate("upload", payload, preview, confirm)
    with _lock:
        if not allow_duplicate:
            for old in _all():
                if old["file"] == file_id and old["state"] not in ("failed", "cancelled"):
                    return {"status": "already_exists", "upload": _public(old),
                            "note": "This file was already sent. Set allow_duplicate only if the user wants a second copy."}
        if held:
            return held
        job = {"id": uuid.uuid4().hex, "state": "uploading", "percent": 0, "title": title, "file": file_id, "mime": mime,
               "body": body, "notify": notify_subscribers, "thumbnail": str(thumb) if thumb else None,
               "playlist_id": playlist_id, "privacy": privacy, "publish_at": status.get("publishAt"),
               "session": None, "video_id": None, "error": None, "warnings": [],
               "started": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        _launch(job)
    return {"status": "started", "upload": _public(job)}


def resume(job_id):
    with _lock:
        job = _load(job_id)
        if job["state"] != "interrupted":
            return {"status": "not_resumed", "upload": _public(job)}
        path = job["file"][0]
        try:
            same = rules.fingerprint(path) == job["file"]
        except OSError:
            same = False
        if not same:
            raise ConnectorError("The video file was moved or changed, so this upload cannot continue.")
        if _too_late(job):
            raise ConnectorError("The release time is less than 15 minutes away or has passed. Call youtube_cancel_upload, "
                                 "then upload again with a new time from the user.")
        api.youtube()
        job.update(state="uploading", error=None)
        _launch(job)
    return {"status": "resumed", "upload": _public(job)}


def cancel(job_id):
    with _lock:
        job = _load(job_id)
        if job["state"] != "interrupted":
            return {"status": "not_cancelled", "upload": _public(job)}
        yt = api.youtube()
        if job["session"] and not job["video_id"]:
            job["video_id"] = _arrived(yt, job)
        if job["video_id"]:
            job["percent"] = 100
            _save(job)
            return {"status": "not_cancelled", "upload": _public(job),
                    "note": "The video already reached YouTube. Resume to finish the thumbnail and playlist. Use "
                            "youtube_update_video to change its schedule."}
        job.update(state="cancelled", error=None)
        _save(job)
    return {"status": "cancelled", "upload": _public(job)}


def _arrived(yt, job):
    """Ask the upload session whether YouTube has the whole file. Returns the video id, or None if it does not."""
    resp, content = yt._http.request(job["session"], method="PUT", headers={
        "Content-Range": f"bytes */{job['file'][1]}", "content-length": "0"})
    if resp.status in (200, 201):
        return json.loads(content)["id"]
    if resp.status in (308, 404, 410):  # unfinished, or the session has expired
        return None
    raise ConnectorError(f"YouTube could not say whether the video arrived (error {resp.status}). Nothing was cancelled. "
                         "Try again later.")


def status(job_id=None):
    if job_id:
        return _public(_load(job_id))
    jobs = sorted(_all(), key=lambda j: j["started"], reverse=True)[:10]
    return {"uploads": [_public(j) for j in jobs]}


def _launch(job):
    job["pid"] = os.getpid()
    _save(job)
    thread = threading.Thread(target=_run, args=(job,), daemon=True)
    _threads[job["id"]] = thread
    thread.start()


def _run(job):
    try:
        yt = auth.service("youtube")
        if not job["video_id"]:
            _send(yt, job)
        _extras(yt, job)
        job["state"] = "uploaded"
    except HttpError as e:
        gone = job["session"] and e.resp.status in (404, 410)
        job["state"] = "failed" if gone or e.resp.status not in RETRY_STATUS | {401, 403, 429} else "interrupted"
        job["error"] = "The upload session has expired." if gone else describe_http_error(e)
    except (OSError, httplib2.HttpLib2Error, GoogleAuthError):
        job["state"], job["error"] = "interrupted", "The connection to YouTube was lost."
    except ConnectorError as e:
        job["state"], job["error"] = "interrupted", str(e)
    except Exception as e:  # keep the reason in the job, since nothing else sees a thread's crash
        job["state"], job["error"] = "interrupted", f"Unexpected problem: {type(e).__name__}"
    _save(job)


def _send(yt, job):
    media = MediaFileUpload(job["file"][0], mimetype=job["mime"], chunksize=CHUNK, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=job["body"], media_body=media, notifySubscribers=job["notify"])
    if job["session"]:
        # Ask YouTube how much it already has, then carry on from there.
        request.resumable_uri = job["session"]
        request._in_error_state = True
    failures, response = 0, None
    while response is None:
        try:
            progress, response = request.next_chunk()
            failures = 0
        except (HttpError, OSError, httplib2.HttpLib2Error) as e:
            if isinstance(e, HttpError) and e.resp.status not in RETRY_STATUS:
                raise
            failures += 1
            if failures > MAX_FAILURES:
                raise
            request._in_error_state = request.resumable_uri is not None
            _sleep(min(2 ** failures, 60) * (0.5 + random.random() / 2))
            continue
        finally:
            if request.resumable_uri and request.resumable_uri != job["session"]:
                job["session"] = request.resumable_uri
                _save(job)
        if progress:
            job["percent"] = int(progress.progress() * 100)
            _save(job)
    job["video_id"], job["percent"] = response["id"], 100
    _save(job)


def _extras(yt, job):
    """The video is already on YouTube here, so a problem is a warning, not a failed upload."""
    steps = []
    if job["thumbnail"]:
        def thumbnail():
            path, mime = rules.media_file(job["thumbnail"], rules.IMAGE_TYPES, 2_000_000)
            yt.thumbnails().set(videoId=job["video_id"], media_body=MediaFileUpload(str(path), mimetype=mime)).execute()
        steps.append(("Thumbnail", "thumbnail", thumbnail))
    if job["playlist_id"]:
        steps.append(("Playlist", "playlist_id", lambda: yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": job["playlist_id"],
            "resourceId": {"kind": "youtube#video", "videoId": job["video_id"]}}}).execute()))
    for label, key, act in steps:
        try:
            act()
        except HttpError as e:
            job["warnings"].append(f"{label} not set: {describe_http_error(e)}")
        except (OSError, httplib2.HttpLib2Error, GoogleAuthError, ConnectorError):
            job["warnings"].append(f"{label} not set: the file or the connection was not available.")
        job[key] = None
        _save(job)
