# Local clipping engine

## Product target and plan

Start with [Kixy’s public Shorts workflow](https://kixy.ai/tools/youtube-shorts-clipper). A single link or upload should produce a short list of independently watchable excerpts. Keep the source intact, make the editorial choices inspectable and let the editor undo cuts before exporting. Kixy’s public examples establish a workflow reference. A valid quality comparison still requires exports from both products on the same recordings.

The implementation order was selection first, finishing controls second, then source support and audience feedback. All processing uses the existing local Temporal workflow and PostgreSQL. The optional cloud providers play no role in this path.

## Clip titles, captions and thumbnails

The preview activity builds the post after the final cut passes inspection. It reads words on the retained timeline, including the ending, even if burned-in captions are off. With visual analysis enabled, a clip with fewer than eight words also gets a three-frame description at 15%, 50% and 85% of the retained timeline. The description is an estimate. Check names, claims and predictions before sharing. Missing models, rejected copy and Fast mode can produce source excerpts or a plain still. A post describes the automatic draft and stays separate from timed subtitles and later manual revisions.

The grid uses a 360-pixel-wide poster. The full JPEG is 1080 pixels wide, uses the same layout as the preview and excludes the added subtitle layer. A local receipt lets a retry reuse successful posts when the preview, text, edit and writer inputs still match.

The Post tab shows ranked title options. The leading title drives the cover. Choosing another title for copying does not change the saved clip. The YouTube caption summarizes the edit, Reels uses a narrative and TikTok favors a short hook. If a platform rewrite fails the checks, Reels pairs the title with the summary and TikTok uses a supported headline. Distinct strings do not necessarily mean three original rewrites. Scores help order alternatives and do not predict views.

Teach a creator voice in Clip details → Post. The profile stores features and digests from up to twenty different examples. It captures length, question preference, direct address, emphasis, line breaks and template choice. Select it in Clip settings to apply it to future runs. The worker snapshots the profile at ranking so preview retries use the same style. Removing a voice leaves prior jobs intact. See [the local benchmark](automatic/posts.md).

## Confirming and saving clips

Get clips opens a local settings dialog before submitting any URL, selected file or Explore result. New requests default to Balanced, automatic content and language, 60 seconds, up to three clips, vertical format, automatic framing and animated Classic subtitles in the original language. Explicit app preferences and existing project settings take precedence. Known video-only inputs disable speech options.

Saving an edit linked to a draft records an immutable revision and queues a Temporal preview job inside the same PostgreSQL transaction. The editor and kept exports use the saved revision immediately. A successful render publishes a new preview and cover only if the job is still current. Retry a failed preview from the queue. Original media, generated preview artifacts and earlier revisions remain available. A manual edit updates playback and framing. Generated social copy still describes the automatic selection and should be checked after a substantial trim.

## Selection

| Priority | Research | Design decision |
|---|---|---|
| P0 · Story | [QVHighlights](https://arxiv.org/abs/2107.09609) separates finding relevant moments from judging salience. | Generate windows from speech breaks. Prefer finished answers, penalize references that need a missing setup, and retain a turn when it fits the target duration. The optional Qwen editor compares the candidate to the preceding and following cues. It can rank source excerpts only. |
| P0 · Visuals | [Opus ClipAnything](https://www.opus.pro/clipanything) describes multimodal search. [Apple Vision](https://developer.apple.com/documentation/Vision/VNClassifyImageRequest) supplies native image labels. | Sample frames locally, include scene changes and score movement, subject changes, faces and sound level. Combine observed subjects and speech in multilingual search. For a silent recording search for visible things such as a boat or a crowd. Labels can be wrong, especially on stylized footage. This is sampled image classification, with no action-recognition model. |
| P0 · Opening | [YouTube retention](https://support.google.com/youtube/answer/9314415?hl=en) distinguishes early audience loss from later peaks. | Compare the first three seconds of each candidate using measured word starts or a timing estimate. Prefer a concrete detail or question backed by a resolution. Keep chronology. Open **Why this moment?** to check the opening, turn and ending, then use **Watch peak activity** to inspect the source. A peak reflects motion, cuts or sound energy. |
| P0 · Hindi and Hinglish | [Code-switched normalization](https://aclanthology.org/2021.calcs-1.15/) and [Qwen3 ASR](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) motivate separating recognition and normalization. | Apply punctuation, conservative spelling and spacing rules and optional exact phrase corrections after recognition. In **Hindi · Enhanced**, enter a comma-separated name list or use heard=preferred, for example रीया=Riya. Plain names inform recognition. Corrections alone reuse the raw cache. Original wording is accessible in the draft editor. If the word count changes, discard stale word timing. A corrected SRT takes precedence. |

## Editing and sources

| Priority | Research | Design decision |
|---|---|---|
| P1 · Speaker | [TalkNet](https://arxiv.org/abs/2107.06592) uses evidence over time for active-speaker detection. | The local estimator compares lip motion in stable seats against speech energy at eight frames per second. It handles two to four visible faces. Two agreeing observations are required and cuts are at least 1.5 seconds apart. When evidence is weak, review a wider or stacked shot. This does not identify people or separate overlapping voices. |
| P1 · Captions | [Premiere caption styles](https://helpx.adobe.com/premiere/desktop/add-text-images/insert-captions/create-styles-for-captions.html) allow repeated styling across clips. | Choose Classic, Impact, Editorial or Boxed in clip settings or the editor. Adjust position, size, color and word animation, then save a template. SRT carries timing and text. Burn styles into the MP4 for consistent playback. Font availability can vary. |
| P1 · Pacing | [Descript filler controls](https://help.descript.com/script-editing/filler-words) and [Premiere pause detection](https://helpx.adobe.com/uk/premiere/desktop/edit-projects/edit-video-using-text-based-editing/detect-and-delete-pauses-in-transcripts.html) allow review before committing timing changes. | **Trim long pauses and isolated fillers** is opt-in. Detect low energy for at least 840 ms, preserve 160 ms either side, and recognize only isolated filler cues. Keep mixed phrases and cap removal at 16 cuts and 25% of the original duration. **Pacing** restores individual skips or all skips. Timelines use source timestamps, exports subtract skips and SRT times follow the shortened output. |
| P1 · Sources | [Twitch recordings](https://dev.twitch.tv/docs/api/videos/), [Kick extractor](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/kick.py) and [Kixy’s Kick workflow](https://kixy.ai/tools/kick-clip-maker) distinguish finished recordings and clips. | Paste a public Twitch recording or clip, Kick recording or clip, or Dailymotion video. Reuse the local download job. Reject channels, live streams, restricted media and incomplete segmented captures. Only import authorized material. Host availability, region, authentication and format limitations still apply. |
| P2 · YouTube tracking | [YouTube public statistics](https://developers.google.com/youtube/v3/docs/videos) and [authorized Analytics reports](https://developers.google.com/youtube/analytics/reference/reports/query) serve different purposes. | The project source panel shows public views, likes, comments and their timestamps. Explore offers YouTube and Internet Archive. No manual audience form is needed. |

## Project settings and translation

The latest submitted clip job or pending import owns the settings. Reloading a project retrieves the actual parameters without shipping private job fields or the corrected subtitle body. Cancelled jobs retain their settings for the next run. A generation picker separates completed batches, preserving earlier edits. The project summary shows the latest request even while the last completed set remains visible.

Spoken language controls recognition. Caption language independently chooses source text or local Whisper translation to English. For Hindi or Hinglish, use enhanced Hindi recognition for selection and translate the audio for the caption track. The editor, preview and export use the translated cues. Translation timing is at phrase level, with word animation estimated inside each phrase. Review names and idioms. Uploaded SRT files supply the wording directly.

For repeated uploads the signal pass compares picture samples and the audio envelope across the recording. High confidence repetitions constrain recognition and ranking to one cycle. Partial replays, time-stretched repeats and montages can still require editorial review. The full source remains available for manual trims.

## Limits on learning and resource use

The local API checks for due sources every minute and requests public counters once an hour in batches of up to 50 video IDs. Manual refresh is rate-limited and scoped to the source on project pages. Keep one record per UTC hour for up to seven days. When offline, the next launch resumes the schedule without inventing missing observations. Missing metrics stay blank. Raw source totals are separate from draft rankings. The existing retention scoring code has no public-counter input. Future publication automation should map each uploaded video ID to a draft and use channel-authorized analytics for that specific upload.

Visual analysis is cached by source digest. Vision sampling is every three seconds or more sparsely for long recordings, with extra samples for major changes. Semantic ranking embeds a maximum of 480 candidates. Topic overlap gets priority before that limit. Deeper review sees only a shortlist and adjacent context. Language cues and media are processed on the Mac. Pacing runs on selected excerpts only.

## Verification on Apple M3 Pro with 18 GB

These are local observations, not predictions for other sources.

| Check | Observed result |
|---|---|
| 595.19 s English interview | One full Temporal run with cached source signals and speech, a topic prompt, local editorial review, speaker tracking, boxed word captions and optional pacing generated 10 previews in 28.35 s. The editor flagged several lower-ranked items for context review. On a separate replay of the ten intervals the final tracker proposed three speaker changes. No ground-truth speaker labels were available. |
| 56.02 s Hindi interview | A manual 180-word reference and a normalized comparison on one cached decode yielded 37 raw word errors, 32 after automatic cleanup and 24 with four reference-derived corrections. These are approximate counts on one example. Spelling variants and equivalent English transcriptions were normalized. The final number includes human guidance. |
| 180.85 s silent YouTube video | A separate picture-only import previously produced five silent previews. Reprocessing that cached original with the new engine produced three 20 s previews with video only. Searching for toy figurine and people selected different top intervals at 30 s and 144 s. No audio was retrieved. |
| Local workflow | 12 simultaneous identical submissions produced one job. Three warm podcast previews took 6.40 s with a sampled peak of 841 MiB across the worker process tree. The projects API p95 was 8.27 ms over 23 samples. A cancellation completed in 1.87 s. An 8 s, 1080 × 1920 H.264/AAC export completed in 8.42 s, including validation. |
| PostgreSQL | With 10,000 temporary drafts, 625 measured rows and 250 projects, the partial index was scanned backward with a memoized project lookup. Across 100 measured reads after five warmups, feedback median was 0.569 ms and p95 was 0.661 ms. Pending-job lookup p95 was 0.328 ms. The benchmark rolls back its temporary data. |
| Editing | Generated local test footage verified that two skips remove one second of a three-second range. Decoding, audio/video duration, ASS and phrase rendering and the retimed SRT were checked. The speech pilots contained few isolated fillers, so pacing still needs review on conversational material. |
| Coverage | Automated tests exercise recording links, format selection and incomplete segment safeguards using fixtures. Live short-form imports and verified local renders passed on Twitch, Kick and Dailymotion. See [editorial checks](editorial-quality.md) for measurements and limits. The audience adjustment has synthetic coverage only. There are no measured retention gains or same-source Kixy exports. |

Reproduce the unit, integration and benchmark checks with `STUDIO_TEST_POSTGRES=1 make check` and `make benchmark`. The browser suite needs the named local pilots in [release checks](release-checks.md). Run `tests/benchmarks/editorial.py` from the backend with a completed clip job ID to compare scoring paths on cached media. Keep raw transcripts, personal footage and benchmark logs out of source control.
