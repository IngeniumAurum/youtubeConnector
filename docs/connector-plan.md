# YouTube connector plan

A small MCP server that runs on Keyur's Mac and calls Google's official APIs, so Claude can read and upload without vidIQ. Not built yet.

## Tools

| Tool | API | Changes the channel |
| --- | --- | --- |
| `youtube_channel` | Data: channels.list | No |
| `youtube_list_videos` | Data: playlistItems.list, videos.list | No |
| `youtube_analytics` | Analytics: reports.query | No |
| `youtube_retention` | Analytics: reports.query for one video | No |
| `youtube_video_status` | Data: videos.list | No |
| `youtube_upload` | Data: videos.insert, resumable | Yes |
| `youtube_update_video` | Data: videos.update | Yes |
| `youtube_set_thumbnail` | Data: thumbnails.set | Yes |
| `youtube_add_to_playlist` | Data: playlistItems.insert | Yes |

No delete tool in the first version.

## Rules in the code

- `youtube_upload` refuses to run without explicit privacy and made-for-kids values. The API publishes when privacy is missing.
- `youtube_update_video` reads the video first and merges, since an update replaces whole parts.
- Every tool checks that the signed-in channel is `UCTE3-WPqW6aUz8f_8H6UvBw`.
- An interrupted upload resumes; it does not start a second copy.

## Google setup (Keyur, once)

1. Create a Google Cloud project.
2. Enable YouTube Data API v3 and YouTube Analytics API.
3. Set up the OAuth consent screen, type External, and add himself as a test user.
4. Create an OAuth client of type Desktop app and download the JSON. Keep it on the Mac, outside this repo.
5. Sign in once in the browser when the connector first runs.

Scopes: `youtube.upload`, `youtube.force-ssl`, `yt-analytics.readonly`.

## Limits checked in December 2026

- Default quota: 100 uploads a day, 100 searches a day, and 10,000 units a day for everything else.
- Since 2 November 2026, uploads from unverified projects are no longer locked to private, so no audit is needed for this use.
- While the consent screen is in Testing, sign-in expires every 7 days. Publishing the app avoids that weekly expiry, though Google shows an unverified-app warning at sign-in.

Sources:
- https://developers.google.com/youtube/v3/revision_history
- https://developers.google.com/youtube/data/guides/quota_and_compliance_audits
- https://developers.google.com/youtube/v3/docs/videos
- https://support.google.com/cloud/answer/15549945
