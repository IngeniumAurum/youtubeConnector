# Upload package

Work from the script, the video or Keyur's summary. Do not invent scenes.

## Contents

1. **Titles**: three options, one recommended. Put the main words in the first 60 characters, since long titles are cut off.
2. **Description**: two-line hook with the main search phrase, a short story without the ending, cast, chapters, subscribe line with the channel link, `Created by Keyur Patel`, three hashtags.
3. **Tags**: show, characters, topic, format. Spelling variants are useful; unrelated popular words break YouTube's rules.
4. **Chapters**: for videos over about 3 minutes. First at 0:00, at least three, each 10 seconds or longer. Use times from the real video.
5. **Thumbnail**: two concepts, each with one big expression, one clear action and at most four words. Write each as a Google Flow image prompt. Name the characters to select as references, and do not redescribe their looks, because that makes them drift from the approved design.

## Check it

Save the choice as JSON and run the checker. It counts tags the way YouTube does, including separators and quotes around tags with spaces.

```json
{"title": "...", "description": "...", "tags": ["..."], "duration": "9:05", "privacy": "private", "publish_at": "2027-01-05T18:00:00+05:30", "made_for_kids": true}
```

```bash
python3 scripts/check_package.py package.json
```

Fix every error before showing the package. Tell Keyur about warnings that need his choice.

If keyword or title-score tools are available, treat scores as rough guides, not forecasts.
