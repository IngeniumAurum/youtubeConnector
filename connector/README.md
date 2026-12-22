# YouTube connector

An MCP server that runs on your Mac and talks to YouTube's official APIs. No vidIQ, no credits.

## Set up once

### 1. Google Cloud

1. Open https://console.cloud.google.com and create a project, for example "Giggle Galaxy".
2. Under APIs & Services, enable **YouTube Data API v3** and **YouTube Analytics API**.
3. Set up the OAuth consent screen. Choose **External** and add your own Google account as a test user.
4. Create credentials: OAuth client ID, type **Desktop app**. Download the JSON file.

### 2. Install

You need Python 3.11 or newer.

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

## Dashboard

```bash
.venv/bin/youtube-connector dashboard
```

Your browser opens a read-only page: channel totals, scheduled releases, views in the last 24 and 48 hours, daily trends, top videos, retention, Shorts against long videos, traffic sources, search terms, countries, devices and every upload.

![The dashboard with sample data](../docs/dashboard.png)

- It starts with **sample data**, marked in a yellow bar. All of it is invented.
- For the real channel, sign in (step 3), then choose **Live** on the page, or start it with `dashboard --live`. If the sign-in is missing or has expired, the page says so. It never fills the gap with sample numbers.
- It only reads. It has no upload or edit function, and it answers only to this computer.
- **Last 24 and 48 hours**: YouTube's API has no hourly figures, so the dashboard notes each video's public view total once an hour and subtracts. It can do that only while it is running and signed in, so leave it open; the first full figures come after 24 and 48 hours. The notes stay in the private folder.
- The other periods end on the last day that YouTube has finished counting, usually 3 days ago.
- Each live load or hourly note uses a few of the 10,000 daily units.
- Installed before the dashboard existed? Run `git pull`, then `./install.sh` again.
- Press Control-C in Terminal to stop it. If the port is taken, add `--port 8770`.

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
