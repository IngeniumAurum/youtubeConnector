# YouTube connector

An MCP server that runs on your Mac and talks to YouTube's official APIs. No vidIQ, no credits.

## Set up once

### 1. Google Cloud

1. Open https://console.cloud.google.com and create a project, for example "Giggle Galaxy".
2. Under APIs & Services, enable **YouTube Data API v3** and **YouTube Analytics API**.
3. Set up the OAuth consent screen. Choose **External** and add your own Google account as a test user.
4. Create credentials: OAuth client ID, type **Desktop app**. Download the JSON file.

### 2. Install

```bash
git clone https://github.com/IngeniumAurum/youtubeConnector.git
cd youtubeConnector/connector
./install.sh
```

### 3. Sign in

```bash
.venv/bin/youtube-connector login --client-secret ~/Downloads/client_secret_XXXX.json
.venv/bin/youtube-connector check
```

Your browser opens. Pick The Giggle Galaxy and tick every permission. Google may warn that it has not verified the app; it is your own app. The sign-in is refused if you pick another channel.

### 4. Add it to Claude

- **Claude Code**, run in this folder: `claude mcp add --scope user youtube -- "$PWD/.venv/bin/youtube-connector" serve`
- **Claude desktop app**: run `.venv/bin/youtube-connector config`, copy the `youtube` entry into `mcpServers` in `~/Library/Application Support/Claude/claude_desktop_config.json`, then restart the app. Keep any servers already listed there.

Then ask Claude: "Show my YouTube channel".

## Tools

| Tool | Does |
| --- | --- |
| `youtube_channel` | Channel and counts; connection check |
| `youtube_list_videos`, `youtube_video` | Uploads, including private and scheduled ones |
| `youtube_analytics` | Overview, daily, top videos, Shorts against long, traffic, search terms, countries, devices |
| `youtube_retention` | Where viewers leave a video |
| `youtube_compare_same_age` | A new video against earlier ones in the same format, over the same first days after release |
| `youtube_playlists` | Playlists |
| `youtube_search` | Public videos on all of YouTube, with views and channel size, for research |
| `youtube_upload`, `youtube_upload_status`, `youtube_resume_upload`, `youtube_cancel_upload` | Upload or schedule in the background; resume or give up on an interrupted upload |
| `youtube_update_video`, `youtube_set_thumbnail`, `youtube_add_to_playlist` | Change a video, including cancelling its scheduled release |

There is no delete tool.

## Safety

- Each change returns a preview and a code first. The code works only for that exact version. It guards against mistakes, but Claude can read it, so keep your app's permission prompt on for these tools.
- An upload needs explicit privacy, made-for-kids and synthetic-content answers.
- Interrupted uploads resume, and the same file is not sent twice unless you ask for that.
- Secrets are in `~/.config/youtube-connector`, readable only by your user. `logout` deletes the sign-in.

## Good to know

- Claude must stay open during an upload. If it closes, ask it to resume.
- While the Google app is in **Testing**, the sign-in ends after 7 days, so run `login` again. Setting the app to **In production** avoids that; Google may still show the unverified-app warning.
- Default Google limits: 100 uploads a day, 100 searches a day, 10,000 units a day for the rest.
- YouTube's API does not set end screens, cards, a Short's related video or Premieres here. Use Studio.
- Another channel: set `YOUTUBE_CHANNEL_ID`.

## Tests

```bash
.venv/bin/pip install -e ".[dev]" && .venv/bin/pytest
```

The tests use a simulated YouTube and never touch the channel.
