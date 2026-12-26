# Wildlife Shorts

Select the nature channel and social format. Enable motion and karaoke captions. The changes run in the existing Python renderer. No separate app is required.

## Scene fields at the renderer boundary

    {
      "motion_required": true,
      "motion_prompt": "A single grub falls from the meerkat’s forepaws. The meerkat runs out of frame to the right. Hold on the grub on the ground.",
      "caption_lane": "top",
      "wildlife_label": "AI RECONSTRUCTION"
    }

Use one observable action per generation. Vary the framing between the wide setup, tight reaction, handoff and result. Give the sound its own gap in narration. Verify that the sound begins before the reaction. Keep a clear view of the object across cuts.

* Explicit true or false overrides the motion heuristic. Otherwise reveal, climax, payoff, an end frame or common action verbs reserve a clip. Check the estimate before starting. Missing required video or insufficient motion budget stops the job when motion is enabled.
* Optional end_frame_scene is a zero-based integer in the usable scene list. Only use a matching composition with a supported fal model. Verify asset order after filtering. The ending image and direction affect cache identity.
* For reviewed footage, wildlife_window selects source seconds as [start, stop]. Use the selected interval at 1×. Excess time is trimmed. Insufficient footage stops the render, including shots with no explicit window. wildlife_crop is [zoom, horizontal fraction, vertical fraction] within the available crop travel. Use caption_lane top, middle or bottom. These are renderer inputs. The web editor may omit custom fields.
* The file check cannot judge a swallow, an identity change or the authenticity of audio. Watch the full export muted and with sound. Replace temporary effects with verified, licensed calls before presenting them as animal recordings.

Run python -m unittest test_wildlife_short with project dependencies installed. The provider test uses a mock.

## Wild Field Guide • A-only release

This is the nature/social renderer and the nature channel of the existing Python uploader.
The scorecard is an editorial review. It cannot inspect animal behavior by itself.
Never publish from Studio without the same reviewed master, approval and channel checks.

1. Before spending, use a blank record from wildlife_review.template("") or a previous template with approvals cleared. Read recent lessons and identify the prior result to test in previous_lesson. Cite research_url and footage_url. Use one scene per shot, starting at zero seconds. Record narration, observed behavior_note, motion_prompt and concrete state_in and state_out (animal, object, landmark and direction). Match states across adjacent cuts or explicitly label a replay or time_jump. Run `python wildlife_review.py plan review.json` to check the sequence and see motion prompts. Carry these scene fields into the nature storyboard. The CLI checks entries, not the truth of sources.
2. Use motion at normal speed. Cut words or add reviewed footage for any underrun. The renderer keys new nature segments with realtime_version. Legacy unannotated projects can still render drafts.
3. Run `python wildlife_review.py template final.mp4 > fresh.json` and transfer the plan into this fresh record. Verify actual scene starts. Review the exact export independently on a phone, muted, audio only and together. For each category supply integer points and timestamped evidence. Fill both nine-row checks (script and final master, minimum 8 per row). Record reviewer, sound evidence including licenses, critical checks and any blockers. Never assume an owner approval. A human must verify semantic checks. Renders alone never grant a pass.
4. Run `python wildlife_review.py check final.mp4 --review fresh.json`. Maxima are beauty 5, physics 12, behavior 10, continuity 8, environment 5, hook 10, story 10, pacing 10, payoff 8, audio 7, narration 5, editing 5 and science 5. A requires 90, A+ requires 95. Any unverified check or blocker holds the file. No score overrides a blocker. Re-review any changed file.
5. Configure the verified YOUTUBE_CHANNEL_ID_WFG and a separate YOUTUBE_OAUTH_REFRESH_TOKEN_WFG through the existing OAuth flow for nature. The token must resolve to Wild Field Guide. Test with `python scripts/youtube_upload.py --channel nature --short --video final.mp4 --title "Episode title" --review fresh.json --dry-run`. Dry runs perform editorial validation offline. Channel binding is checked at real upload. Keep the normal private review, Studio checks and release authorization. Other channels retain their existing rules.

## Studio feedback

The uploader records timeline, hash, review digest and checkpoints in the existing local upload ledger. Keep the ledger and journal on durable private storage. Archive the signed-off review alongside the MP4. At 24, 48, 72 and 168 hours from actual publication, enter Studio observations in JSON. A hypothetical example follows.

    {"video_id":"example","sha256":"exact master digest","hours":24,
     "cohort":"WFG English 21–25s","source":"Studio, observation date and sample size",
     "views":1000,"stayed_pct":73,"avg_pct":81,"events":[{"second":8.1,"observed":"dip"}],
     "keep":"Visible contact","hypothesis":"Call arrived too late",
     "next_test":"Move the call earlier","metric":"stayed_pct"}

Run `python wildlife_review.py learn observation.json` once per checkpoint. Omit unavailable numbers. The command joins events to reviewed shots, reports differences from up to ten earlier entries at the same age and cohort, and appends to jobs/yt/wfg_lessons.jsonl. Templates include the last four observations for the next editor. Import in chronological order. The command does not poll YouTube, estimate missing values or claim a cause. Studio-only uploads need a matching nature ledger row with video_id, sha256 and the reviewed timeline before import.

Run `python -m unittest test_wildlife_review` for offline release and learning tests.

## Automatic frame inspection and read-only collection

Run `python wildlife_inspection.py master.mp4`. The same inspection runs in the nature check and upload paths, including dry runs. Every frame is decoded and downsampled. The scanner flags non-1080×1920 output, near-black frames, visual freezes, rapid cuts and sustained low rates of changed frames. It expects a constant frame rate. Times are estimates from frame count and container duration. Low cadence can reflect a stationary subject, while optical interpolation, caption changes or camera movement can conceal retiming. Inspect flagged footage and repair before release. No automatic pass for anatomy, sound, cause and effect or continuity. The editor still owns those checks.

Use the existing nature OAuth setup on a persistent machine with the repository checked out, dependencies installed, and WFG credentials and channel ID configured. The collector requests only YouTube read-only and analytics read-only scopes. Use a private, durable jobs/yt folder. Never commit tokens, upload records or analytics. Run one worker per ledger.

    python wildlife_analytics.py --ledger jobs/yt/upload_ledger.json
    python wildlife_analytics.py --ledger jobs/yt/upload_ledger.json --watch

The first command runs once. The second polls hourly while the process runs. Only nature ledger rows with verified channel_id, video_id, sha256, inspection.duration in seconds and a reviewed timeline are eligible. Older Studio uploads need a verified record before automatic collection. Private, scheduled, foreign and unlisted videos are excluded. A checkpoint becomes due at 24, 48, 72 or 168 hours after publication. Reports cover completed Pacific calendar days through the last midnight before that checkpoint. They are not exact elapsed-hour totals. Missing daily data and empty retention are retried. Each snapshot in wfg_analytics records the date bounds. Once a curve arrives, the checkpoint is closed. Studio changes made later are not silently backfilled.

Comparisons use earlier videos from the same duration band, publication hour and checkpoint. The API path leaves stayed-to-watch unset. Do not infer it from views and engaged views. Small samples and retention changes are review leads only. The template shows recent results, scene-level events and suggested tests. Change one variable and compare equivalent periods. No score or approval is set by audience metrics.

For historical Studio data, save observed seconds and absolute percentages as JSON and run
`python wildlife_analytics.py --studio-sample snapshot.json`. Example format with illustrative data follows.

    {"video_id":"abcdefghijk","duration":23,"window":"Studio lifetime through YYYY-MM-DD","views":500,"stayed_pct":65,"avg_pct":105,"points":[[3,120],[19,98],[21,88]]}

Only the latest such sample per video is retained in wfg_studio_samples. It appears separately in the next template. Use the same --ledger across commands. Test with `python -m unittest discover -s tests -p test_wfg_learning.py`. Tests simulate API responses without network access.

## One-command production

`scripts/produce_fg_short.py <job_dir>` builds a painted, narrated Short from `spec.json` with `scripts/make_native_short.py` and uploads it through the same nature channel and review as every other Wild Field Guide video. It does not drive the action-clip renderer above.

1. Run `python3 scripts/produce_fg_short.py <job_dir>`. It checks the script, builds, levels the sound and checks the metadata, then stops at the wfg-review rule.
2. Run `python3 wildlife_review.py template <job_dir>/short.mp4 > <job_dir>/review.json` and complete it as described under A-only release.
3. Run `python3 scripts/produce_fg_short.py <job_dir> upload --dry-run`, then again without `--dry-run`. With `--at` the dry run asks YouTube for nothing, though the token must be set. Without it, the command reads the channel's schedule to find the next free slot.

`--override` cannot pass the review. The builder keeps the last picture drifting under the end card, because the frame inspection holds any freeze.

Painted pictures drift too slowly for the normal frame scan, which read 4 of 20 test pictures as frozen. The builder therefore writes the seconds that show drifting pictures to `package.json` as `drifting_stills`, and the review template copies them. Inside those seconds the inspection looks at a finer scale, so a slow drift passes and a frozen or stuttering picture is still held. Everything outside them, including every generated clip and every action-clip video, keeps the normal scan. Do not add spans by hand for footage.

The upload, the slot search and the translations all read `YOUTUBE_OAUTH_REFRESH_TOKEN_WFG`, and the upload also needs `YOUTUBE_CHANNEL_ID_WFG`. Earlier local copies used a channel key named `fieldguide`. Move its token to these names in `.env`.

If `~/ai-video-gen-wt/shorts-hook/scripts` holds a builder that differs from this repository's, the build stops before spending. Merge those edits here, or set `FG_SHORT_BUILDER` to the builder to use.

The two flows keep their own numbers. Painted Shorts must run 20 to 45 seconds at -14 LUFS. The nature renderer masters at -16 LUFS, and the review accepts any Short up to 181 seconds.
