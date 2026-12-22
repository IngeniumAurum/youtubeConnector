"""Errors that are safe and useful to show in a chat."""
import json
import shlex
import sys
from pathlib import Path


class ConnectorError(Exception):
    """A problem with a plain-language message."""


COMMAND = shlex.quote(str(Path(sys.executable).parent / "youtube-connector"))
LOGIN_HINT = f"In Terminal on this computer, run: {COMMAND} login"

REASONS = {
    "quotaExceeded": "Today's YouTube API quota is used up. It resets at midnight Pacific time.",
    "uploadLimitExceeded": "YouTube's upload limit for this channel is reached. Try again in 24 hours.",
    "accessNotConfigured": "Turn on YouTube Data API v3 and YouTube Analytics API in the Google Cloud project.",
    "youtubeSignupRequired": "This Google account has no YouTube channel. Sign in with the right one.",
    "videoNotFound": "YouTube cannot find that video on this account.",
    "insufficientPermissions": "The saved sign-in lacks a permission. " + LOGIN_HINT,
    "forbidden": "YouTube refused this. Custom thumbnails, for example, need a phone-verified channel.",
}


def describe_http_error(error):
    status = getattr(error.resp, "status", "?")
    reason = message = ""
    try:
        body = json.loads(error.content)["error"]
        message = body.get("message", "")
        reason = (body.get("errors") or [{}])[0].get("reason", "")
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    if reason in REASONS:
        return f"{REASONS[reason]} (YouTube: {reason})"
    if str(status) == "401":
        return "The sign-in is no longer valid. " + LOGIN_HINT
    return f"YouTube error {status}: {message or reason or 'no details given'}"
