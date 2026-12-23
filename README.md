# YouTube Connector

Claude skills and direct YouTube connector for The Giggle Galaxy (@thegalaxyofgiggle).

| Part | Where | Status |
| --- | --- | --- |
| Skill: analyze past views, prepare uploads, make Shorts, upload | `skills/youtube-channel-manager/` | Ready |
| Skill: research video ideas, search demand, competitors and podcast facts | `skills/youtube-research/` | Ready |
| Skill: turn trends into hooks, scripts and original songs | `skills/youtube-story-studio/` | Ready |
| Connector: talks to YouTube's official APIs with your Google sign-in | `connector/` | Built; needs your Google sign-in |
| Dashboard: the channel's numbers on one read-only page | `connector/` (`youtube-connector dashboard`) | Runs with sample data; live data needs your Google sign-in |

Start with [`connector/README.md`](connector/README.md). Until the connector is set up, the skills use vidIQ, the web or YouTube Studio in a browser.

## Use the skills in Claude Code

```bash
mkdir -p ~/.claude/skills
cp -R skills/youtube-channel-manager skills/youtube-research skills/youtube-story-studio ~/.claude/skills/
```

Finished scripts and songs are in [`stories/`](stories/).

## Scripts

```bash
# Check a title, description, tags and chapters against YouTube's limits
python3 skills/youtube-channel-manager/scripts/check_package.py package.json

# Cut a vertical Short (needs ffmpeg)
python3 skills/youtube-channel-manager/scripts/cut_short.py episode.mp4 short.mp4 --start 1:12 --end 1:38
```

## Secrets

Google client secrets and tokens stay on your computer. `.gitignore` blocks the usual file names; do not commit them under other names.
