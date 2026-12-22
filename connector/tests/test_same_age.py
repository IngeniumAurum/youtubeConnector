from datetime import datetime

import pytest

from youtube_connector import api
from youtube_connector.errors import ConnectorError


@pytest.fixture
def shelf(google, monkeypatch):
    """Today is 22 December 2026. `new` came out on 10 December."""
    monkeypatch.setattr(api, "_now", lambda: datetime(2026, 12, 22, 12, tzinfo=api.PACIFIC))
    google.videos.clear()
    google.release("new", "2026-12-10T18:00:00Z", 30)
    google.release("long1", "2026-11-20T18:00:00Z", 10)
    google.release("long2", "2026-11-10T18:00:00Z", 20)
    google.release("long3", "2026-11-01T18:00:00Z", 40)
    google.release("short1", "2026-11-25T18:00:00Z", 900, "SHORTS", "PT40S")
    google.release("short2", "2026-11-15T18:00:00Z", 700, "SHORTS", "PT2M")
    return google


def ids(out):
    return [o["video_id"] for o in out["older_videos"]]


def test_compares_the_same_first_days(shelf):
    out = api.compare_same_age("new")
    assert out["status"] == "compared" and out["format"] == "long"
    assert (out["this_video"]["start"], out["this_video"]["end"]) == ("2026-12-10", "2026-12-16")
    assert ids(out) == ["long1", "long2", "long3"]
    # 7 days each, although the older videos kept collecting views for 30
    assert out["summary"]["views"] == {"this_video": 210, "older_median": 140, "older_low": 70, "older_high": 280,
                                       "times_median": 1.5, "higher_than": "2 of 3"}
    assert any("only 3 older" in n for n in out["notes"])
    assert not shelf.writes()


def test_shorts_only_meet_shorts(shelf):
    shelf.release("new", "2026-12-10T18:00:00Z", 800, "SHORTS", "PT30S")
    out = api.compare_same_age("new")
    assert out["format"] == "short" and ids(out) == ["short1", "short2"]


def test_short_clip_that_is_not_a_short_counts_as_long(shelf):
    shelf.release("clip", "2026-11-28T18:00:00Z", 5, "VIDEO_ON_DEMAND", "PT50S")
    assert ids(api.compare_same_age("new"))[0] == "clip"


def test_limit_takes_the_newest_earlier_videos(shelf):
    shelf.release("later", "2026-12-12T18:00:00Z", 50)
    assert ids(api.compare_same_age("new", limit=2)) == ["long1", "long2"]


def test_scheduled_video_waits_for_its_release(shelf):
    # publishedAt of an unreleased video is its upload time, which must not count as age
    shelf.release("soon", "2026-11-05T18:00:00Z", 0, privacyStatus="private", publishAt="2026-12-25T02:00:00Z")
    out = api.compare_same_age("soon")
    assert out["status"] == "not_released" and out["scheduled_for"] == "2026-12-25T02:00:00Z"
    # 24 December in Pacific time, 7 days to the 30th, and 3 more for the data to settle
    assert out["comparable_from"] == "2027-01-02"
    assert "soon" not in ids(api.compare_same_age("new"))


def test_private_video_without_schedule(shelf):
    shelf.release("hidden", "2026-11-05T18:00:00Z", 3, privacyStatus="unlisted")
    out = api.compare_same_age("hidden")
    assert out["status"] == "not_released" and "comparable_from" not in out
    assert "hidden" not in ids(api.compare_same_age("new"))


def test_too_new_offers_the_days_it_has(shelf):
    shelf.release("fresh", "2026-12-15T18:00:00Z", 30)
    out = api.compare_same_age("fresh")
    assert out["status"] == "too_new" and out["complete_days"] == 5 and out["comparable_from"] == "2026-12-24"
    assert "summary" not in out
    assert api.compare_same_age("fresh", days=5)["summary"]["views"]["this_video"] == 150
    shelf.release("today", "2026-12-22T18:00:00Z", 30)
    out = api.compare_same_age("today")
    assert out["complete_days"] == 0 and "Call again" not in out["notes"][0]


def test_first_day_of_complete_data_is_enough(shelf):
    shelf.release("edge", "2026-12-13T18:00:00Z", 30)  # day 7 is the 19th, exactly three days ago
    assert api.compare_same_age("edge")["status"] == "compared"


def test_release_date_is_pacific(shelf):
    shelf.release("new", "2026-12-10T05:00:00Z", 30)  # 9 pm on the 9th in California
    this = api.compare_same_age("new")["this_video"]
    assert this["start"] == "2026-12-09" and this["hours_on_first_day"] == 3.0


def test_missing_data_is_not_zero(shelf):
    shelf.release("quiet", "2026-11-28T18:00:00Z", 0)
    out = api.compare_same_age("new")
    assert [n["video_id"] for n in out["no_data"]] == ["quiet"] and out["summary"]["views"]["older_low"] == 70
    assert api.compare_same_age("quiet")["status"] == "no_data"


def test_nothing_older(shelf):
    out = api.compare_same_age("long3")
    assert out["status"] == "nothing_to_compare" and "summary" not in out


def test_flags_the_view_change(shelf):
    assert not any("27 August" in n for n in api.compare_same_age("new")["notes"])
    shelf.release("summer", "2026-07-01T18:00:00Z", 10)
    assert any("engagedViews" in n for n in api.compare_same_age("new")["notes"])


def test_falls_back_to_safe_metrics(shelf):
    shelf.report_error = True
    out = api.compare_same_age("new")
    assert set(out["summary"]) == set(api.SAFE)
    assert sum("every metric" in n for n in out["notes"]) == 1


def test_bad_requests(shelf):
    with pytest.raises(ConnectorError, match="1 to 365"):
        api.compare_same_age("new", days=0)
    shelf.videos["long1"]["snippet"]["channelId"] = "UCother"
    with pytest.raises(ConnectorError, match="another channel"):
        api.compare_same_age("long1")
