# First local build · Kixy comparison and verification

For the latest tests see [clipping engine verification](clipping-engine.md#verification-on-apple-m3-pro-with-18-gb). The earlier builds below provide historical baselines.

Kixy is the comparison baseline. The recordings from earlier experiments are test inputs. No paid Kixy run, matching Kixy exports, external inference or publication was used. We can compare visible capabilities and identify editing problems. A side-by-side judgment on equivalent footage, relative turnaround and audience performance remains open.

See the [follow-up pilot](youtube-pilot.md) for the new ten-clip run, connection and UX checks. The smaller runs below are historical baselines.

## Generation settings, repeated sources and YouTube tracking

On the M3 Pro, one 1,275.52 s comedy upload contained the same roughly 55.45 s sequence throughout. The new cold picture and audio analysis took 10.56 s. A separate warm Temporal run generated two distinct English-captioned previews in 4.11 s from the original audio. The new browser regression uses a temporary project attached to the cached source. It cancels a run, changes settings, resubmits, leaves and returns, reloads, verifies English cues and source duration, checks the statistics panel, mobile layout and absence of the old Tracking tab, then moves the temporary project to Trash. Use `STUDIO_LOOP_PROJECT` with the local repeating interview fixture to opt in.

The first browser run without the named interview pilots available failed on a missing fixture. The targeted regression and six related browser checks passed on the current local library. All 60 backend and architecture checks passed with PostgreSQL. On the local project, 100 warm reads after five warmups measured 2.00 ms p95 for submitted settings and 1.45 ms p95 for one tracked source with its first observation. Plans used the recent jobs index and the history primary key. Hourly retention and batching are covered by simulated time and mocked counters. Public YouTube counts were also retrieved live. No channel analytics or upload access was requested.

## Video-only and regional discovery checks

The requested 180.85-second YouTube pilot returned a standalone H.264 1920 × 1080 picture stream. The first import took 88.1 seconds including preparation. Five 30-second previews took 25.2 seconds. The browser rerun from the same link reused the cached original and analysis, generated five previews in 16.0 seconds and retained the full picture in all five. FFprobe counted exactly one video stream and no audio streams in the source and each preview. FFmpeg decoded each to the end. This was a personal-review test with no publishing or rights changes.

The isolated suite passed 46 checks. Tests include combined-stream and unknown-codec rejection, restricted direct links, retries, regional ranking and deduplication. Use `STUDIO_SILENT_PROJECT` with an existing silent YouTube project ID for the browser rerun. The two visual workflow browser tests passed. The 10,000-job PostgreSQL benchmark returned p95 between 0.305 and 0.448 ms for the five existing operations.

Live regional queries returned 50 unique results for Pakistan, 57 for India and 47 for the US. Their 10-minute minimum filters retained 12, 21 and 21 entries respectively. Results change with the regional charts. The [YouTube videos API](https://developers.google.com/youtube/v3/docs/videos/list) supplies regional chart membership. A total view count is not a local audience metric.

## Enhanced local pipeline · M3 Pro, 18 GB

The native worker uses FFmpeg, MLX, Temporal and PostgreSQL. All model weights are local and pinned. The full suite passed 35 Python and architecture tests including isolated PostgreSQL tests, plus nine browser tests with the pilot flag. The web build reports an initial JavaScript chunk of 524 kB before gzip. No user footage left this machine for inference. See [model integrations and limitations](phase-5.md).

| Check | Measured outcome |
| --- | --- |
| Local comparison of 314 cues, 595.19 seconds of interview footage | With cached source analysis, fast selection took 1.80 s. The first editorial run took 7.92 s including selection. Repeating the same input took 1.87 s. Process peak resident memory reached 3,051 MiB. This excludes other processes and is not a measurement of all GPU memory. |
| Browser flow on the same interview, cached original, picture signals and transcript | YouTube link to ten 20-second target previews with speaker tracking, animated words and editorial review in 28.46 s. Edited download verified in 7.23 s. Tests reused existing footage. Network import latency is excluded. |
| Speaker + wide shot, targeted review, same source and cached ranking | Ten suggestions in 19.72 s. Two full HD portrait exports from kept previews were ready at 5.7 s and 11.6 s. The 22.04 s and 23.00 s MP4s passed a full decode, audio sync, dimensions and duration checks. Repeating the batch request returned the same jobs. |
| Conversation framing | In a 21-second excerpt at 407.28 s, four earlier switches fell to one with lip landmarks and speech gating. The single streaming decode and analysis took about 1.0 s. This estimates a speaker in a stable two-person shot. Off-camera speech and crosstalk need review. |
| 56.02 s Hindi-English pilot | Three proposed moments. Against an approximate 180-word listening reference for the first 55 seconds, normalized edit counts were 115 for the earlier setup, 68 for Whisper Turbo split at pauses and 35 for Qwen3 ASR with 16-second windows. The reference normalizes common Hindi/English spellings and digits. One sample informed tuning, so this is not a held-out accuracy estimate. Names, short interjections and English phrases remain error-prone. Timing for Qwen speech uses estimated boundaries. |
| Synthetic PostgreSQL workload | 10,000 jobs, five warm-ups, 100 timed calls per query. p95 in ms was 0.335 pending, 0.429 queue, 0.306 latest change, 1.072 project and 0.258 update. All used indexes. |
| Temporal recovery and API load | Twelve submissions of the same request on a warm 595.24-second storytelling pilot created one job. Three previews took 8.02 s, API p95 was 10.82 ms, peak worker tree 849 MiB. Cancellation took 2.22 s and left no output. Verified eight-second export took 3.13 s. |
| Approval safety | Isolated tests covered competing approvals, worker loss, concurrent preflight success and failure, account changes, invoice corrections and duplicate submission. Live paid operations are unverified. |

Reproduce with `STUDIO_TEST_POSTGRES=1 make check`, `make benchmark` and `STUDIO_PILOT=1 pnpm test` in the web workspace for the browser tests. For a local job, run `PYTHONPATH=. .venv/bin/python ../tests/benchmarks/editorial.py CLIP_JOB_ID` from backend. Previously reviewed shortlists reuse cached decisions.

The local model can omit candidates or prefer a question over its answer. The automatic score combines local editorial feedback, topic matching, speech boundaries and picture signals. Unrated or context-dependent picks remain visible for inspection. Verify the opening and closing words before publishing. The fallback keeps both speakers when no confident switch is possible. The batch action renders the suggestions as previewed, independently of manually saved edits.

For the two example excerpts, source credit goes to [Spencer Fornaciari](https://youtu.be/1EQ7PzTgEMY) under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The excerpts were trimmed, reframed and captioned.

## Public product comparison at the first release

| Area | Kixy evidence | Reel Studio on this Mac |
| --- | --- | --- |
| Import | [Clipper](https://kixy.ai/tools/youtube-shorts-clipper) offers links from YouTube, Twitch and Kick, plus uploads. | Local files, permitted public YouTube recordings and direct HTTPS video downloads tested. Other platform adapters need individual verification. Twitch and Kick ingestion are absent. |
| Discovery | [Explore](https://kixy.ai/explore) shows topics, views, recency and an hourly update indicator. | Live Internet Archive search and a popular collection ordered by downloads, clearly labeled. YouTube charts and search verified with a restricted API key. Creator bookmarks, source reuse and attribution are local. No views-per-hour estimates. |
| Moment selection | Kixy [describes](https://kixy.ai/compare/kixy-vs-everygen) around ten ranked suggestions for long sources. | Up to ten non-overlapping or minimally overlapping suggestions, reasons, timestamps, keep and reject controls. Rules consider speech breaks, questions, endings, duration, sound, faces and motion. Scores are heuristic and can reward off-topic conversation. |
| Vertical framing | Public [podcast and interview examples](https://kixy.ai/tools/youtube-shorts-clipper) show prominent subjects. | Face positions sampled once a second. Crop follows sustained movement on single subjects. A wide 9:16 interview with a stable pair can stack two crops of one camera. Demonstrations retain wide framing. Optional speaker switching estimates mouth movement without identifying the person. |
| Captions and editor | Public examples show emphatic word-level highlighting. Kixy describes caption styling, trimming, layouts and a headline tool. | Timed phrases with editable text, in/out times, color, size and position. Optional burned captions, SRT sidecar or clean picture. Import corrections, save revisions and presets. Word highlighting supported. No headline layer. |
| Costs and privacy | The [Kixy clipper](https://kixy.ai/tools/youtube-shorts-clipper) lists 20 credits per 30 minutes of input. | Local disk, electricity and processing time. No per-clip provider charge. Link retrieval, discovery, model setup and explicitly approved external operations use the network. |

**Assessment.** Useful for human-reviewed local clips. Kixy demonstrates a broader set of sources and caption styles. The local workflow has working durable processing and editable file outputs. The public samples alone cannot establish which system picks better moments.

## Results on the M3 Pro with 18 GB unified memory

The first set ran with Whisper Base before moving to quantized Whisper Small via whisper.cpp and Metal. These are observed single runs. Import includes local probe, thumbnail and playback preparation after the upload. Clipping includes task dispatch, analysis and encoded previews. File transfer, model downloads, manual review and publication are excluded.

| Input | Source length | Import | First successful clip run | Drafts |
| --- | ---: | ---: | ---: | ---: |
| Konya race | 27.0 s | 3.43 s | 4.29 s | 1 |
| Remo D’Souza interview excerpt | 56.0 s | 3.78 s | 24.38 s | 2 |
| Greg Rucka podcast | 595.2 s | 33.36 s | 26.23 s | 3 |
| Spinning chair | 459.8 s | 22.49 s | 13.00 s | 3 |

The first race attempt failed because the installed OpenCV version had removed the older classifier. YuNet replaced it. A retry produced a wide preview. The short Hindi excerpt cannot test long-form selection. Both tested Whisper sizes made substantial errors on that audio, including incorrect script and repeated text. Very low-confidence transcripts are suppressed for new draft selection. Import a corrected source-timed SRT for review. Detect automatically may still return Urdu script on Hindi speech. English word choices also need proofreading.

The final podcast ranking surfaced the speaker's point about an audience collectively knowing more than the writer. An earlier run scored a digression about a backpack highly. The demonstration had a suggestion around 48 seconds with the explanation and physical action visible. The race kept both lanes in frame. The full pilot set is too small to claim popularity or a fixed time saving.

### Performance and resilience

- In the final cached podcast run, twelve concurrent submissions with the same key returned one job. Three preview files were ready in **5.20 s**. During this run the projects API's p95 was 9.44 ms over 18 samples. Peak sampled worker and child RSS totaled 231.6 MiB.
- A fresh Whisper Small pass on the science recording with cached visual analysis took **12.00 s** including previews. Peak summed process RSS was 609.6 MiB and the projects API's p95 was 7.56 ms over 42 requests. System swap usage did not increase during either measured run. These are sampled process figures. They exclude Docker, browsers and unreported accelerator allocations.
- Killed the worker after the first two-minute podcast transcript segment. The second attempt reused that checkpoint. Workflow history recorded transcription starting at 1.46 s and resuming at 30.01 s. Three previews completed at 56.00 s including the outage.
- Cancelled an active encode. Its result remained empty and no partial MP4 remained in its job directory. Retrying a completed export request returned the original job ID.
- Exported an eight-second, 1080 × 1920 H.264/AAC clip with burned captions in **3.18 s** including validation. The separate 4:5 browser test returned a 1080 × 1350 MP4 and SRT. Inspected a decoded frame, checked stream lengths and fully decoded the completed files.
- Matched eight-second trim, encoder only. Software x264 took 1.284 s and produced 2.80 MB. Hardware VideoToolbox took 1.443 s and produced 7.08 MB. Different rate controls mean this is a speed and size check only. Keep x264 as default.
- Restored all three PostgreSQL dumps into a disposable network-isolated container. Verified 12 application tables including Alembic metadata, 39 Temporal tables and 3 visibility tables. This did not exercise a complete system recovery with media.

### PostgreSQL

Measured via SQLAlchemy and Psycopg using a temporary indexed copy of the jobs schema with 10,000 rows, 12 pending, five warmups and 100 measured calls per query. Numbers include local SQL round trips. The write is inside a rolled-back transaction and excludes durable commit latency.

| Operation | Median | p95 |
| --- | ---: | ---: |
| Find pending starts | 0.295 ms | 0.329 ms |
| Latest 100 job summaries | 0.376 ms | 0.607 ms |
| Latest progress update | 0.274 ms | 0.324 ms |
| Jobs for a project | 0.287 ms | 0.316 ms |
| Progress row update | 0.266 ms | 0.334 ms |

Query plans used indexes. The independent reviews led to conflict-safe job creation, stable input references, indexed queue queries, fewer idle writes, debounced autosave, bounded transcript work, stricter media validation and removal of inherited location tags.

## Reproduce

Run `make check`, `make benchmark` and `bash tests/benchmarks/restore.sh`. With the studio running and the four licensed pilot recordings available, `backend/.venv/bin/python tests/benchmarks/pilots.py SOURCE_DIRECTORY` expects the original filenames and their matching .url credit files. It creates missing projects. Then run `backend/.venv/bin/python tests/benchmarks/pipeline.py` and `cd clients/web && pnpm test`. These tests write pilot drafts and exports. Run `cd backend && PYTHONPATH=. .venv/bin/python ../tests/benchmarks/encoder.py RECORDING` to compare encoders.

The browser export test blocks browser access outside loopback. Backend services ran on the local machine. A full host network outage test, volume and model storage exhaustion, and a complete media-and-database disaster recovery rehearsal remain open. One Starlette test-client deprecation warning is visible on the installed version.
