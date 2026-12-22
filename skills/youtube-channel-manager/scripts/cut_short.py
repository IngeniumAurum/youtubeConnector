#!/usr/bin/env python3
"""Cut a vertical 1080x1920 Short from a video with ffmpeg.

Usage: cut_short.py in.mp4 out.mp4 --start 1:12 --end 1:38 [--fit blur|crop] [--subs captions.srt]
Caption times count from the start of the Short.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile


def seconds(text):
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def main():
    a = argparse.ArgumentParser()
    a.add_argument("source")
    a.add_argument("output")
    a.add_argument("--start", required=True)
    a.add_argument("--end", required=True)
    a.add_argument("--fit", choices=["blur", "crop"], default="blur")
    a.add_argument("--subs")
    o = a.parse_args()
    start, end = seconds(o.start), seconds(o.end)
    if end <= start:
        sys.exit("End must be after start.")
    if end - start > 180:
        sys.exit("Shorts can be at most 3 minutes.")
    for path in filter(None, (o.source, o.subs)):
        if not os.path.isfile(path):
            sys.exit(f"File not found: {path}")
    if os.path.realpath(o.source) == os.path.realpath(o.output):
        sys.exit("Output must be a different file from the source.")

    cover = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
    if o.fit == "crop":
        graph = f"[0:v]{cover}"
    else:
        graph = (
            "[0:v]split[a][b];"
            "[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
            "gblur=sigma=8,scale=1080:1920[bg];"
            "[b]scale=1080:1920:force_original_aspect_ratio=decrease[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    with tempfile.TemporaryDirectory() as tmp:
        if o.subs:
            # a fixed name avoids escaping problems in ffmpeg's filter syntax
            shutil.copy(o.subs, os.path.join(tmp, "subs.srt"))
            graph += (
                ",subtitles=subs.srt:force_style="
                "'FontSize=14,Bold=1,Outline=2,Alignment=2,MarginV=60'"
            )
        graph += ",setsar=1,format=yuv420p[v]"
        cmd = [
            "ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(end - start),
            "-i", os.path.abspath(o.source), "-filter_complex", graph,
            "-map", "[v]", "-map", "0:a:0?", "-c:v", "libx264", "-crf", "19",
            "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", os.path.abspath(o.output),
        ]
        try:
            code = subprocess.run(cmd, cwd=tmp).returncode
        except FileNotFoundError:
            sys.exit("ffmpeg is not installed.")
    if code:
        sys.exit("ffmpeg could not make the Short.")
    print(f"Made {o.output} ({end - start:.1f} s, 1080x1920)")


if __name__ == "__main__":
    main()
