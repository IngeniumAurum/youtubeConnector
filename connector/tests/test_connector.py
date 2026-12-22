import asyncio
import json
import os
import stat
import threading
from datetime import date, datetime, timedelta, timezone

import pytest
from mcp import Client

from youtube_connector import api, auth, server, uploads
from youtube_connector.errors import ConnectorError


def settings(path, **over):
    return {"video_path": str(path), "title": "Mr. Oops! 🎂", "description": "Hi", "tags": ["mr oops"], "category_id": "1",
            "privacy": "private", "made_for_kids": True, "contains_synthetic_media": False, **over}


def send(path, **over):
    s = settings(path, **over)
    out = uploads.start(**s, confirm=uploads.start(**s)["confirm"])
    job = out["upload"]["job_id"]
    uploads._threads[job].join(20)
    return uploads.status(job)


def test_preview_changes_nothing(google, episode):
    out = uploads.start(**settings(episode))
    assert out["status"] == "needs_approval" and out["preview"]["privacy"] == "private"
    assert google.writes() == []


def test_changed_text_needs_new_approval(google, episode):
    code = uploads.start(**settings(episode))["confirm"]
    out = uploads.start(**settings(episode, title="Other"), confirm=code)
    assert out["status"] == "needs_approval" and "note" in out and google.writes() == []


def test_upload_sends_whole_file_and_settings(google, episode):
    when = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    out = send(episode, publish_at=when, playlist_id="PL")
    assert out["state"] == "uploaded" and out["video_id"] == "new1"
    assert google.received == episode.read_bytes()
    st = google.meta["status"]
    assert st["selfDeclaredMadeForKids"] is True and st["containsSyntheticMedia"] is False
    assert st["privacyStatus"] == "private" and st["publishAt"].endswith("Z")
    assert any(c[1].endswith("/playlistItems") for c in google.writes())


def test_same_file_is_not_sent_twice(google, episode):
    send(episode)
    assert uploads.start(**settings(episode))["status"] == "already_exists"
    assert google.sessions == 1


def test_interrupted_upload_resumes_in_same_session(google, episode):
    google.drop_after = 512 * 1024
    out = send(episode)
    assert out["state"] == "interrupted"
    assert uploads.start(**settings(episode))["status"] == "already_exists"
    google.drop_after = None
    uploads.resume(out["job_id"])
    uploads._threads[out["job_id"]].join(20)
    assert uploads.status(out["job_id"])["state"] == "uploaded"
    assert google.received == episode.read_bytes() and google.sessions == 1


def test_lost_final_answer_does_not_duplicate(google, episode):
    google.lose_final = True
    out = send(episode)
    assert out["state"] == "uploaded" and google.sessions == 1


def test_restart_shows_interrupted_but_other_live_process_does_not(google, episode):
    out = send(episode)
    f = uploads._dir() / f"{out['job_id']}.json"
    job = json.loads(f.read_text())
    for pid, state in ((os.getpid(), "interrupted"), (os.getppid(), "uploading")):
        uploads._threads.clear()
        f.write_text(json.dumps({**job, "state": "uploading", "pid": pid}))
        assert uploads.status(out["job_id"])["state"] == state


def test_changed_file_cannot_resume(google, episode):
    google.drop_after = 0
    out = send(episode)
    episode.write_bytes(b"other")
    with pytest.raises(ConnectorError, match="moved or changed"):
        uploads.resume(out["job_id"])


def test_thumbnail_problem_is_a_warning(google, episode, tmp_path):
    pic = tmp_path / "t.png"
    pic.write_bytes(b"png")
    google.thumb_status = 403
    out = send(episode, thumbnail_path=str(pic))
    assert out["state"] == "uploaded" and "Thumbnail" in out["warnings"][0]


def test_wrong_channel_is_refused(google, episode):
    google.owner = "UCsomeoneelse"
    with pytest.raises(ConnectorError, match="different channel"):
        uploads.start(**settings(episode))


@pytest.mark.parametrize("over,match", [
    ({"title": "x" * 101}, "100"), ({"title": "<b>"}, "rejects"), ({"privacy": "hidden"}, "Privacy"),
    ({"publish_at": "2020-01-01T00:00:00Z"}, "15 minutes"), ({"publish_at": "2099-01-01T00:00:00"}, "time zone"),
    ({"publish_at": "2099-01-01T00:00:00Z", "privacy": "public"}, "set privacy to private"),
    ({"video_path": "/etc/passwd"}, "must be one of"), ({"tags": ["x" * 99] * 6}, "500")])
def test_bad_uploads_are_refused(google, episode, over, match):
    with pytest.raises(ConnectorError, match=match):
        uploads.start(**settings(episode, **over))


def test_update_keeps_other_fields(google):
    code = api.update_video("old1", title="New")["confirm"]
    assert google.writes() == []
    api.update_video("old1", title="New", confirm=code)
    method, _, q, body = google.writes()[0]
    sent = json.loads(body)["snippet"]
    assert q["part"] == "snippet" and sent["tags"] == ["a", "b"] and sent["title"] == "New"


def test_update_stale_preview_is_refused(google):
    code = api.update_video("old1", title="New")["confirm"]
    google.videos["old1"]["snippet"]["title"] = "Changed in Studio"
    assert api.update_video("old1", title="New", confirm=code)["status"] == "needs_approval"
    assert google.writes() == []


def test_status_change_asks_about_synthetic_media(google):
    with pytest.raises(ConnectorError, match="contains_synthetic_media"):
        api.update_video("old1", privacy="private")
    assert api.update_video("old1", privacy="private", contains_synthetic_media=False)["preview"]["after"][
        "privacyStatus"] == "private"


def test_other_peoples_videos_are_refused(google):
    google.videos["old1"]["snippet"]["channelId"] = "UCx"
    with pytest.raises(ConnectorError, match="another channel"):
        api.update_video("old1", title="New")


@pytest.mark.parametrize("report", list(api.REPORTS))
def test_reports(google, report):
    out = api.analytics(report, "2026-12-01", "2026-12-10", compare_previous=True)
    assert out["previous"]["start"] == "2026-11-21" and out["previous"]["end"] == "2026-11-30"
    if report == "top_videos":
        assert out["period"]["rows"][0]["title"] == "Old title"


def test_report_falls_back_and_flags_view_change(google):
    google.report_error = True
    out = api.analytics("overview", "2026-08-01", "2026-09-10")
    assert set(out["period"]["rows"][0]) == set(api.SAFE) and len(out["notes"]) == 2


def test_retention_finds_drop(google):
    assert api.retention("old1")["biggest_drops"][0] == {"at": 0.02, "lost": 0.4}


def test_lists(google):
    assert api.list_videos()["videos"][0]["id"] == "old1"
    assert api.playlists()["playlists"][0]["title"] == "Season 1"
    assert api.channel()["title"] == "The Giggle Galaxy"


def test_secrets_are_private(google, tmp_path):
    good = tmp_path / "c.json"
    good.write_text('{"installed": {}}')
    auth.import_secret(good)
    assert stat.S_IMODE(auth.secret_path().stat().st_mode) == 0o600
    good.write_text('{"web": {}}')
    with pytest.raises(ConnectorError, match="Desktop app"):
        auth.import_secret(good)


def test_through_mcp(google, episode):
    async def go():
        async with Client(server.server) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            assert len(tools) == 15 and tools["youtube_compare_same_age"].annotations.read_only_hint and tools["youtube_channel"].annotations.read_only_hint
            need = tools["youtube_upload"].input_schema["required"]
            assert {"privacy", "made_for_kids", "contains_synthetic_media"} <= set(need)
            ok = await c.call_tool("youtube_upload", settings(episode))
            assert "needs_approval" in ok.content[0].text
            bad = await c.call_tool("youtube_video", {"video_id": "nope"})
            assert bad.is_error and "cannot find" in bad.content[0].text
    asyncio.run(go())


def scheduled(google):
    google.add("s1", privacyStatus="private", publishAt="2099-01-05T00:00:00Z")


def test_cancel_schedule_keeps_video_private(google):
    scheduled(google)
    args = {"cancel_schedule": True, "contains_synthetic_media": False}
    out = api.update_video("s1", **args)
    assert out["preview"]["before"]["publishAt"] and out["preview"]["after"]["publishAt"] is None
    assert "goes_public_at" not in out["preview"] and google.writes() == []
    api.update_video("s1", **args, confirm=out["confirm"])
    sent = json.loads(google.writes()[0][3])["status"]
    assert "publishAt" not in sent and sent["privacyStatus"] == "private"


def test_existing_schedule_is_never_hidden(google):
    scheduled(google)
    same = api.update_video("s1", privacy="private")
    assert same["status"] == "no_change" and same["scheduled_for"] and "cancel_schedule" in same["note"]
    assert api.update_video("s1", title="New")["preview"]["goes_public_at"] == "2099-01-05T00:00:00Z"


@pytest.mark.parametrize("over", [{"privacy": "public"}, {"publish_at": "2099-01-01T00:00:00Z"}])
def test_cancel_schedule_refuses_contradictions(google, over):
    scheduled(google)
    with pytest.raises(ConnectorError, match="cancel_schedule"):
        api.update_video("s1", cancel_schedule=True, contains_synthetic_media=False, **over)


def test_private_files_survive_simultaneous_writes(google):
    path, errors = auth.token_path(), []

    def write(n):
        try:
            for _ in range(100):
                auth.write_private(path, str(n) * 300)
        except Exception as e:
            errors.append(e)
    threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == [] and len(set(path.read_text())) == 1 and len(path.read_text()) == 300
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and list(path.parent.glob("*.tmp")) == []
    assert list(path.parent.glob(".*.tmp")) == []


def late_upload(google, episode):
    """An interrupted upload whose release time has passed."""
    google.drop_after = 512 * 1024
    out = send(episode, publish_at=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat())
    google.drop_after = None
    f = uploads._dir() / f"{out['job_id']}.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "publish_at": "2020-01-01T00:00:00Z"}))
    return out["job_id"]


def test_late_upload_can_be_cancelled_and_sent_again(google, episode):
    job = late_upload(google, episode)
    with pytest.raises(ConnectorError, match="youtube_cancel_upload"):
        uploads.resume(job)
    assert "youtube_cancel_upload" in uploads.start(**settings(episode))["upload"]["next"]
    assert uploads.cancel(job)["status"] == "cancelled"
    assert uploads.resume(job)["status"] == "not_resumed"
    google.received = b""
    assert send(episode)["state"] == "uploaded" and google.sessions == 2


def test_cancel_notices_a_video_that_arrived(google, episode):
    job = late_upload(google, episode)
    google.received = episode.read_bytes()
    out = uploads.cancel(job)
    assert out["status"] == "not_cancelled" and out["upload"]["video_id"] == "new1"
    assert uploads.start(**settings(episode))["status"] == "already_exists"
    assert uploads.resume(job)["status"] == "resumed"
    uploads._threads[job].join(20)
    assert uploads.status(job)["state"] == "uploaded" and google.sessions == 1


def test_cancel_stops_when_youtube_cannot_answer(google, episode, monkeypatch):
    job = late_upload(google, episode)
    monkeypatch.setattr(google, "chunk", lambda body, headers: google.ok({}, 503))
    with pytest.raises(ConnectorError, match="Nothing was cancelled"):
        uploads.cancel(job)
    assert uploads.status(job)["state"] == "interrupted"


def test_finished_upload_cannot_be_cancelled(google, episode):
    assert uploads.cancel(send(episode)["job_id"])["status"] == "not_cancelled"


def test_search_shows_channel_size_in_result_order(google):
    google.add("pub1")
    google.videos["pub1"]["snippet"].update(channelId="UCx", channelTitle="Other")
    google.found = ["pub1", "gone", "old1"]
    out = api.search("cake", order="viewCount", published_after="2026-12-01", region="IN", limit=99)["videos"]
    assert [v["id"] for v in out] == ["pub1", "old1"]
    assert out[0]["channel_subscribers"] == "500" and out[0]["channel"] == "Other"
    assert not out[0]["is_ours"] and out[1]["is_ours"]
    q = next(c[2] for c in google.calls if c[1].endswith("/search"))
    assert q["publishedAfter"] == "2026-12-01T00:00:00Z" and q["maxResults"] == "50" and q["type"] == "video"
    assert google.writes() == []


def test_search_a_channel_without_query(google):
    assert api.search(channel_id="UCx")["notes"] == ["No videos matched."]
    q = next(c[2] for c in google.calls if c[1].endswith("/search"))
    assert q["channelId"] == "UCx" and "q" not in q


@pytest.mark.parametrize("args,match", [({"query": " "}, "Give a query"),
                                        ({"query": "a", "published_after": "last week"}, "2026-12-01")])
def test_bad_searches_use_no_quota(google, args, match):
    with pytest.raises(ConnectorError, match=match):
        api.search(**args)
    assert google.calls == []


def test_format_is_read_in_either_spelling(monkeypatch):
    for code, kind in (("videoOnDemand", "long"), ("VIDEO_ON_DEMAND", "long"), ("shorts", "short"), ("liveStream", "live")):
        monkeypatch.setattr(api, "_query", lambda *a, code=code, **k: [{"creatorContentType": code, "views": 3}])
        assert api._format(None, "v", date(2026, 1, 1), date(2026, 1, 2)) == kind
