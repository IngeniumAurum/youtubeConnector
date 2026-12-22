# YouTube Connector

Claude skill and (next) a direct YouTube connector for The Giggle Galaxy (@thegalaxyofgiggle).

| Part | Where | Status |
| --- | --- | --- |
| Skill: analyze past views, prepare uploads, make Shorts, upload | `skills/youtube-channel-manager/` | Ready |
| Connector: talks to YouTube's official APIs with your Google sign-in | `docs/connector-plan.md` | Planned |

Until the connector exists, the skill uses vidIQ or YouTube Studio in a browser.

## Use the skill in Claude Code

```bash
mkdir -p ~/.claude/skills
cp -R skills/youtube-channel-manager ~/.claude/skills/
```

## Scripts

```bash
# Check a title, description, tags and chapters against YouTube's limits
python3 skills/youtube-channel-manager/scripts/check_package.py package.json

# Cut a vertical Short (needs ffmpeg)
python3 skills/youtube-channel-manager/scripts/cut_short.py episode.mp4 short.mp4 --start 1:12 --end 1:38
```

## Secrets

Google client secrets and tokens stay on your computer. `.gitignore` blocks the usual file names; do not commit them under other names.
