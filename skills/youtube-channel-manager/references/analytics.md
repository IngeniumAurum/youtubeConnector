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

- YouTube connector: `youtube_analytics` with `compare_previous`, `youtube_retention` for one video, `youtube_list_videos` for the uploads. It cannot compare videos at the same age directly, so use the `daily` report with `video_id`.
- vidIQ: `vidiq_youtube_channel_audit` for a check-up, `vidiq_channel_analytics` for one question, `vidiq_video_performance` for a new upload.
- YouTube changed view counting on 27 August 2026, and `views` rose from then on. Compare `engagedViews` across that date.
- Compare Shorts with Shorts and long videos with long videos. Their view counts mean different things.

## Read small numbers carefully

The channel is small. A few views can move a percentage a lot, so give raw counts beside percentages, and call something an early sign when it rests on a handful of videos. Missing data is unknown, not zero. Separate what the numbers show from why you think it happened.

## Report

1. The answer in one or two sentences, with period and data source
2. Table: video, format, views, average percentage viewed, subscribers gained
3. What worked and what did not, each tied to a number
4. Three actions for the next upload
