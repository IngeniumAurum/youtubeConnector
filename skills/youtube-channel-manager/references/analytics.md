# Past views and performance

Default: last 28 complete days against the 28 before. Recent days can be incomplete, so end the period about 3 days ago.

## What to pull

| Question | Data |
| --- | --- |
| What works | Top and bottom videos: views, engaged views, average percentage viewed, subscribers gained |
| Shorts or long videos | Split by content type |
| How people find us | Traffic sources, then search terms |
| Where viewers are | Countries |
| Where they leave | Retention curve for one video |
| Growing or not | Views and subscribers by day |
| Is the new upload fine | Its views against earlier videos at the same age |

- YouTube connector: `youtube_analytics` with `compare_previous`, `youtube_retention` for one video, `youtube_list_videos` for the uploads, `youtube_compare_same_age` for a new upload.
- vidIQ: `vidiq_youtube_channel_audit` for a check-up, `vidiq_channel_analytics` for one question, `vidiq_video_performance` for a new upload.
- YouTube changed view counting on 27 August 2026, and `views` rose from then on. Compare `engagedViews` across that date.
- Compare Shorts with Shorts and long videos with long videos. Their view counts mean different things.

## Compare a new upload at the same age

`youtube_compare_same_age` takes a `video_id` and compares its first 7 days (`days`) with the first 7 days of up to 10 earlier public videos (`limit`). It keeps Shorts, long videos and live streams apart, using YouTube's own label.

- `compared`: `summary` gives this video, the older median, low and high, and how many older videos it beat.
- `too_new`: the newest 3 days are often incomplete. Say when it can be compared (`comparable_from`), or call again with `days` set to `complete_days`.
- `not_released`: scheduled, private or unlisted. A scheduled video's age starts at its release, not its upload.
- `no_data` or `nothing_to_compare`: say so. Do not guess.
- Day 1 is the release date in Pacific time, so a late release has a shorter first day. Check `hours_on_first_day` before calling a small gap real, above all with a low `days`.

If the tool is missing, the installed connector is older: update it, or use the `daily` report with `video_id` for each video.

## Read small numbers carefully

The channel is small. A few views can move a percentage a lot, so give raw counts beside percentages, and call something an early sign when it rests on a handful of videos. Missing data is unknown, not zero. Separate what the numbers show from why you think it happened.

## Report

1. The answer in one or two sentences, with period and data source
2. Table: video, format, views, average percentage viewed, subscribers gained
3. What worked and what did not, each tied to a number
4. Three actions for the next upload
