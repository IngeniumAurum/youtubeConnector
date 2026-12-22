# Upload, schedule, edit

## 1. Collect

- Video file and thumbnail. YouTube's thumbnail limit is 2 MB, JPEG or PNG.
- The package from `packaging.md`, checked with `scripts/check_package.py`.
- Keyur's choices. Ask only for missing ones:
  - public, unlisted, private, or a release date and time
  - made for kids or not (`shows.md`)
  - whether it shows realistic altered or synthetic content. Cartoons are usually not realistic, but the answer is his.
- Category: 1 Film & Animation for cartoons, 10 Music for songs, 28 Science & Technology for AI and podcasts.

## 2. Approve

Show file name, title, full description, tags, thumbnail, category, audience, synthetic-content answer, visibility, and release time in India time. Then ask: "Upload this to The Giggle Galaxy?"

## 3. Send

**YouTube connector.** All settings go in one upload. The file must be on the computer that runs the connector.
1. `youtube_upload` returns a preview and a `confirm` code, and sends nothing. Use this preview for step 2.
2. After the yes, call it again with the same values and the code. If it returns a new preview, something changed: show it again. The code is not the approval; his yes is.
3. Follow `youtube_upload_status`. If it says interrupted, use `youtube_resume_upload`, never a second upload. If the release time has passed, use `youtube_cancel_upload`, get a new time from him, and upload again with a new preview.
4. Schedule with privacy `private` plus `publish_at` including +05:30.
5. When it says uploaded, check `youtube_video` until processing succeeds.

**vidIQ.**
1. `vidiq_social_account_list` (YOUTUBE): the channel must show `canPublish: true`.
2. `vidiq_video_upload` for a public link, or `vidiq_file_upload` for his file picker. Thumbnail: `vidiq_upload_image`.
3. `vidiq_social_post_draft_create`, show it, get the yes, then `vidiq_social_post_publish` with the approved `revision`.
4. It has no audience setting. Upload as private or scheduled, set the audience in Studio, and only then let it go public.

**Studio in a browser.** Fill in the form, and stop for the yes before the final button.

## 4. Confirm

Check status until processing succeeds or fails. Report the link, visibility and release time. After a dropped connection, look for the video on the channel before sending it again.

## 5. Finish in Studio

List only what applies: related video for Shorts, end screen, cards, Premiere, extra audio languages, and playlist if the route could not set it.

## Edit a live video

Read the current values, show old and new side by side, and get a yes. With the connector, `youtube_update_video` returns that comparison and a `confirm` code first. Updates replace whole fields: a new tag list removes the old tags, so send the full list. To stop a scheduled release and keep the video private, use `cancel_schedule`; setting privacy to `private` alone does not stop it.
