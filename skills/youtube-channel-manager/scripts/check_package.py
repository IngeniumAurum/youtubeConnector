#!/usr/bin/env python3
"""Check a YouTube upload package (JSON) against YouTube's limits.

Usage: check_package.py package.json
Exit code: 0 = no errors, 1 = errors, 2 = file cannot be read.
"""
import json
import re
import sys
from datetime import datetime, timezone

STAMP = re.compile(r"^\s*((?:\d{1,2}:)?\d{1,2}:\d{2})\b", re.M)

ISO = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


def seconds(text):
    """Read 9:05 or 1:02:03, or YouTube's own form, such as PT9M5S."""
    iso = ISO.fullmatch(str(text))
    if iso and any(iso.groups()):
        d, h, m, s = (int(g or 0) for g in iso.groups())
        return ((d * 24 + h) * 60 + m) * 60 + s
    total = 0
    for part in str(text).split(":"):
        total = total * 60 + int(part)
    return total


def tag_length(tags):
    """YouTube counts one separator between tags, and quotes around tags with spaces."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(len(tags) - 1, 0)


def check(p, now=None):
    now = now or datetime.now(timezone.utc)
    err, warn = [], []
    title = (p.get("title") or "").strip()
    desc = p.get("description") or ""
    tags = p.get("tags") or []

    if not title:
        err.append("Title is missing.")
    if len(title) > 100:
        err.append(f"Title is {len(title)} characters; the limit is 100.")
    elif len(title) > 60:
        warn.append(f"Title is {len(title)} characters; the end may be cut off on phones.")
    if len(desc) > 5000:
        err.append(f"Description is {len(desc)} characters; the limit is 5000.")
    for name, text in (("Title", title), ("Description", desc)):
        if "<" in text or ">" in text:
            err.append(f"{name} contains < or >, which YouTube rejects.")

    n = tag_length(tags)
    if n > 500:
        err.append(f"Tags count as {n} characters; the limit is 500.")
    low = [t.strip().lower() for t in tags]
    if len(set(low)) != len(low):
        warn.append("Some tags are repeated.")
    if any(len(t) > 100 or len(t) < 2 for t in low):
        warn.append("Tags of 1 character or over 100 are dropped by YouTube.")

    stamps = [seconds(s) for s in STAMP.findall(desc)]
    if stamps:
        if stamps[0] != 0:
            err.append("The first chapter must be at 0:00.")
        if len(stamps) < 3:
            err.append("Chapters need at least three timestamps.")
        gaps = [b - a for a, b in zip(stamps, stamps[1:])]
        if any(g <= 0 for g in gaps):
            err.append("Chapter times are not in order.")
        elif any(g < 10 for g in gaps):
            err.append("A chapter is shorter than 10 seconds.")
        if p.get("duration"):
            try:
                left = seconds(p["duration"]) - stamps[-1]
            except ValueError:
                left = None
                err.append("Duration must look like 9:05 or PT9M5S.")
            if left is None:
                pass
            elif left <= 0:
                err.append("The last chapter starts after the video ends.")
            elif left < 10:
                err.append("The last chapter is shorter than 10 seconds.")

    privacy = p.get("privacy")
    if privacy not in ("public", "unlisted", "private"):
        err.append("Privacy must be public, unlisted or private. Left out, the API publishes the video.")
    if p.get("publish_at"):
        if privacy != "private":
            err.append("A scheduled video must have privacy set to private.")
        try:
            when = datetime.fromisoformat(p["publish_at"].replace("Z", "+00:00"))
            if when.tzinfo is None:
                err.append("Release time needs a time zone, such as +05:30.")
            elif when <= now:
                err.append("Release time is in the past; the video would go public at once.")
        except ValueError:
            err.append("Release time is not a valid date, such as 2027-01-05T18:00:00+05:30.")
    if not isinstance(p.get("made_for_kids"), bool):
        err.append("Made for kids must be true or false. Ask Keyur.")
    return err, warn


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            package = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"Cannot read package: {e}")
        return 2
    err, warn = check(package)
    for e in err:
        print("ERROR  ", e)
    for w in warn:
        print("WARNING", w)
    print("Not ready." if err else "Ready.")
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())
