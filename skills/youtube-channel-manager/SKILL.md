---
name: youtube-channel-manager
description: Manage Keyur's YouTube channel, The Giggle Galaxy. Use whenever he wants to upload or schedule a video, write a title, description, tags, chapters or thumbnail prompt, cut Shorts or teasers, or check views, retention and past performance, for any of his shows (Mr. Oops, Giggle Glitch Circuit, Vroom Valley, Bun and Pip, AI vs AI, podcasts, kids songs), even if he only says "upload this" or "how is my video doing".
---

# YouTube Channel Manager

Runs one channel end to end: learn from past views, prepare the upload package, cut Shorts, then upload or schedule. Write titles, descriptions, captions and scripts in English. Times are India time (Asia/Calcutta, +05:30) unless Keyur says otherwise.

- Channel: The Giggle Galaxy, @thegalaxyofgiggle
- Channel ID: `UCTE3-WPqW6aUz8f_8H6UvBw`
- Link: https://www.youtube.com/channel/UCTE3-WPqW6aUz8f_8H6UvBw

## Pick the job

Read only the references a job needs.

| Request | Read |
| --- | --- |
| Views, growth, "why is this video low" | `references/analytics.md` |
| Title, description, tags, chapters, thumbnail | `references/shows.md`, `references/packaging.md` |
| Compare our videos with trending ones, improve keywords or reach of published videos | `references/refresh.md` |
| Shorts, teasers | `references/shows.md`, `references/shorts.md` |
| Upload, schedule, edit a live video | `references/shows.md`, `references/upload.md` |
| Ideas, search demand, competitors, facts for a script | Use the `youtube-research` skill |
| Trending songs, scripts, hooks, song lyrics | Use the `youtube-story-studio` skill |
| "Do everything for this episode" | Package, then Shorts, then Upload |

Ask only for what is missing. If the show is unclear, ask which one.

## Choose the connection

Use the first route that is available and works. Check with one free or read-only call, and confirm that the channel ID matches before going further: a Google account can hold several channels.

1. **YouTube connector** from this repo: tools named `youtube_*`. Direct from YouTube, no credits.
2. **vidIQ connector**: tools named `vidiq_*`. Uploading is free; analytics cost credits. Check the balance first, state the cost, and get a yes at 20 credits or more. When credits run out, stop calling paid tools and move to route 3.
3. **YouTube Studio** in a browser where Keyur is signed in. He signs in himself. Never ask for or type his password.
4. **A Studio export or screenshots** that he shares.

Say which route the numbers came from. Never fill a gap with an estimate that looks like data.

## Rules that protect the channel

- **Show, then publish.** Uploading, scheduling, changing visibility, editing a live video and deleting each need a yes to the exact final version. The first request ("upload this") is not that yes, because he has not seen the final text yet. If anything changes after the yes, ask again.
- **Set privacy explicitly.** YouTube's API makes an upload public when privacy is left out, so an omission publishes the video.
- **Upload once.** Before retrying a failed upload, check whether the video already arrived. Duplicates split views and use up the daily limit.
- **Report the real state.** Say uploaded, scheduled or live only when a status check shows it.
- **Stay honest.** Titles and thumbnails show what is in the video. Do not promise views, subscribers or income.
- **Keep secrets out.** Never print, commit or paste Google client secrets or tokens.

## Finish

Give the result first: the link, the numbers or the package. Then list any manual step left in Studio, and one useful next step.
