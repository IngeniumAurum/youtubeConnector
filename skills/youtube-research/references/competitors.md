# Competitors and breakdowns

## Find the right channels

1. Start with channels Keyur names, then `vidiq_list_competitors` (free).
2. Look at which channels come up in `youtube_search` for the show's topic (free).
3. If more are needed, `vidiq_similar_channels` in niche mode with the show's topic. Our channel mixes several shows, so matching by our channel ID gives a mixed list.
4. Keep three to five: some near our size, whose results we could repeat, and one large one for direction.

Changing the saved competitor list in vidIQ needs a yes to the exact names.

## Compare

For each channel, get recent uploads free with `youtube_search` (`channel_id`, `order` set to `date`, `limit` 25). Without the connector, use `vidiq_channel_videos`; add `popular: true` only if all-time hits matter, since it is a second paid call. Look at:

- upload rhythm, length, and Shorts against long videos
- typical views on recent uploads, ignoring one-off hits
- which videos beat that typical number, and what they share: topic, title shape, thumbnail
- gaps: what viewers want that nobody makes well

## Break down one video

1. What it did: views against that channel's normal views, and its age
2. Title and thumbnail: the promise they make
3. The first 30 seconds, the structure and the ending, from `vidiq_video_transcript` or by watching. Wordless cartoons have no useful transcript, so say that you judged from what you could see.
4. Comments, if open: `vidiq_video_comments`
5. What we could use, and what only works because of their size, fame or budget

"Why it worked" is an interpretation. Say what supports it, and give one other possible reason.

## Report

1. The most useful finding in one or two sentences
2. Table: channel, size, rhythm, typical views, best recent format
3. Three things to try and one to avoid, each tied to a video link
