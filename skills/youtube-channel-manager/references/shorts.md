# Shorts and teasers

1. Pick moments that work without the episode: a surprise, a fall, a reveal, a strong claim. Give start and end times.
2. Length: 15 to 40 seconds for a Short, 1 to 2 minutes for a podcast teaser.
3. For each: the hook in the first 2 seconds (start on the action, never on a logo or greeting; `youtube-story-studio` has the hook score), on-screen captions, title, short description, ending. Stop before the payoff so there is a reason to watch the episode.
4. Cut it:

```bash
python3 scripts/cut_short.py episode.mp4 short.mp4 --start 1:12 --end 1:38
# add --fit blur (default, keeps the whole frame) or --fit crop (fills the screen, centre only)
# add --subs captions.srt to burn in captions; caption times count from the start of the Short
```

5. Use `crop` only when the action stays in the centre. Look at a few frames from the result before delivering it.
6. Podcast teasers get subtitles and the end credit `Created by Keyur Patel`.
7. The related-video link to the full episode is set in YouTube Studio. List it as a manual step.

YouTube decides what counts as a Short from shape and length. Do not promise the placement.
