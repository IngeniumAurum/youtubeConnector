# Compare our videos with trending ones and update them

Goal: find published videos whose title, tags, description or thumbnail hold them back, and propose changes. Nothing changes without Keyur's yes.

## Choose what to fix

Check up to five videos at a time. Start with those where better packaging can help: people who click stay, but few click or find it. If viewers leave early, new keywords will not fix it; use `youtube-story-studio` for the hook.

## Compare

1. **Ours:** current title, tags, description, category, views, impressions and click rate if available. Use `youtube_video`, or `vidiq_get_videos_by_ids` (one call for up to 50 videos).
2. **Trending:** three to five videos per show, same format, language and audience, from the last 90 days, mostly from channels near our size. `youtube_search` (free) or `vidiq_outliers` (5 credits).
3. **Keywords:** list the words in their titles, tags and first description lines. Count how many different channels use each. One channel repeating a word is not a pattern.
4. **Demand:** check only the best two or three phrases with `vidiq_keyword_research`.

Without the connector or credits, compare titles from web search and say that views and tags are missing. Do not scrape YouTube pages.

## Decide

Recommend a change only when all are true:

- the phrase describes what is really in the video
- at least three comparable videos from different channels use it, or search data supports it
- our title or first two description lines lack it

Leave alone a video that is doing better than our normal, one that is less than 7 days old, or one with too few impressions to judge. Never copy a whole title, and never use another show's or creator's name as a keyword.

Title and thumbnail matter most. YouTube says tags play a small role, mainly for words that are often misspelled, so do not promise reach from tags.

## Ask

One table per video: field, now, proposed, evidence. Then ask for a yes to those exact changes. Apply them by the "edit a live video" steps in `upload.md`.

Change the title or the thumbnail, not both at once, so the result can be read. Record the date and old values in the reply, compare the 7 days before with the 7 days after, and offer to restore the old text if it did worse.
