# Reel Studio clipping trials on the M3 Pro

Measured on 25 December 2026 on the local M3 Pro with 18 GB of unified memory. The objective is a higher share of distinct, complete, usable edits in the first three suggestions. Scores are editorial estimates. YouTube Analytics and publication remain deferred.

## How to try it

Open **Create clips → Clip settings → Processing → Studio · in-depth**. Use **Auto-detect** for a mixed library, **Podcast** for interviews or **Gaming** for gameplay. Use **Hindi · Enhanced** with source captions for Devanagari, **Roman Hindi · Hinglish** for Latin letters or English for translation. Names and timing still need review. Keep **Analyze scenes locally** on for visual queries. The selected model is shown next to the switch.

**Get clips** accepts a link, an Explore selection or an upload. Review **Why this moment?**, play the source in context and try another recorded opening. Check a suggested join in **Pacing**. Keep or reject the suggestion. Use **Skip kept moments from this recording** for the next batch. All editing, inference and rendering in this test ran locally. Network access was used for public metadata, eligible media, model installation and Kixy's public demos.

## Five milestones

| Area | Working behavior | Limits |
| --- | --- | --- |
| Editorial judgment | A source-wide map groups cues around questions and pauses. Genre, timing, chapter diversity, semantic similarity, context before and after a passage, and local Qwen3 4B review inform selection. | Chapters use timing and repeated terms. A fluent transcript can still have the wrong name or meaning. |
| Story construction | Studio compares the first three seconds of up to five recorded openings including the original, preserves reaction time and avoids cutting action windows through dialogue. **Join interrupted stories** can reconnect a delayed answer across a quiet gap or skip a complete repeat or subscription request. | Joins preserve order and are reversible. English translation disables joins. General rearrangement across scenes is outside this version. |
| Visual and language analysis | Motion relative to nearby frames, sound, face positions, local scene labels and three adaptive frames per shortlisted scene. Studio uses a local Qwen3-VL 2B model if installed. An Apple Vision text check downranks obvious promotional cards. Original caption text survives Roman Hindi conversion. | Frame sampling misses brief actions. Scene descriptions are estimates and stay out of titles. Energy, motion and reaction timing are proxies for emotion. |
| Production | Automatic close-up over full gameplay or presenter view, corner reaction camera, active-speaker tracking, alternate caption placements, Spotlight and Newsroom styles, pulse animation and optional speech leveling. Invalid cached previews are rebuilt. One failed preview can be skipped and reported while others survive. | A small corner camera or a static poster can fool detection. Check the game edges, text placement and face crops. |
| Local preferences and benchmarking | **Learn from Keep and Reject** reads the latest 250 explicit decisions on other recordings. One vote per recording for a genre and hook contributes at most five points after three distinct recordings. Kept endings can lower the rank of repeated passages. Same-source exclusion checks all kept ranges. | No external analytics. History uses explicit decisions. It does not train on every manual edit. A repeated phrase can mean something new in a different conversation. |

Two independent reviews covered workflow and UI behavior. Fixes included preserving the original text and editor settings, excluding omitted words from review, keeping the rest of a batch when one preview fails, clearing cancelled work, and removing a limit on same-source exclusions. See [the review protocol](editorial-quality.md) for blind human comparison.

## Public selection

Search used India and US regions, Hindi or English relevance, Creative Commons, public embeddable video, view order and the medium duration filter. I chose examples for genre coverage from non-music categories with 600–1,200 seconds, at least 10,000 views and at least 1% public interactions. Interactions are likes plus comments divided by views. Region here means search availability. The counts reflect each entire video globally and say nothing about retention at a particular timestamp.

| Source | Length | Views | Likes | Comments | Interactions | Input |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [BOSS TALK 101 with Boosie](https://www.youtube.com/watch?v=0AY4GMDVm6g) | 12m 31s | 82,293 | 1,200 | 337 | 1.87% | Link with speech |
| [Kapoor family conversation](https://www.youtube.com/watch?v=CTDqkOPZkmY) | 10m 20s | 2,052,091 | 61,147 | 3,341 | 3.14% | Link with Hindi speech |
| [Fidias on winning a Lamborghini from MrBeast](https://www.youtube.com/watch?v=W2afl71B7t8) | 11m 10s | 5,505,100 | 139,232 | 2,277 | 2.57% | Picture only |
| [Muselk playing Fortnite](https://www.youtube.com/watch?v=GcJ_z_6BK2U) | 19m 35s | 3,271,874 | 63,995 | 4,691 | 2.10% | Picture only |

The two picture-only trials used the local media adapter followed by the upload path. They measure visual selection without dialogue. The separate [MrBeast Gaming recording](https://www.youtube.com/watch?v=LSKR1NUtAM4) was already in the local library. Its 0.88% public rate fell below the new sample cutoff. It tests the reaction layout with speech. Hermitcraft, Greg Rucka and a short Hindi sample were also already local. Keep projects for personal review and verify permissions and attribution before any publication.

## Kixy public comparison

I checked [Kixy Shorts Clipper](https://kixy.ai/tools/youtube-shorts-clipper), [its gaming workflow](https://kixy.ai/tools/kick-clip-maker) and [clipping app](https://kixy.ai/tools/clipping-app). I played the three five-second public examples and sampled them at 0.35, 2.5 and 4.5 seconds. Each player reported 270 × 481 pixels. The two-person reaction, food demonstration and single presenter all used prominent yellow uppercase word captions in the lower part of the frame.

Reel Studio's Spotlight previews showed a similar high-contrast word treatment on English footage. The Hindi preview followed a speaker change. The gaming preview kept both hosts in a reaction panel. Side-by-side review exposed a weak use of portrait space with blurred gameplay, so Studio now shows the action above the full game. A false visual description also led to separating suggested observations from titles.

These checks compare the public workflow, composition and caption treatment. The teasers cannot establish selection precision, completed stories, full-resolution detail, export speed or audience response on the same material. No footage went to Kixy. A claim of superiority needs paired outputs and blinded judgments.

## Performance and reliability

The first processing pass includes queue time. Media transfer is separate. Both interview links ran through Get clips. The local downloads took 492 and 722 seconds respectively, including waiting. The two direct picture transfers took 321 and 928 seconds, competing for bandwidth. First passes used different presets from the reruns. Cached analysis, model caches, concurrent work and options all affect elapsed time. These are observed examples rather than a controlled speedup.

| Recording | Media seconds | First clip job | Studio rerun with existing signal data | Latest previews |
| --- | ---: | ---: | ---: | ---: |
| Boosie | 750.46 | 233.40 s | 16.22 s | 3 |
| Kapoor family | 619.88 | 118.21 s | 23.93 s | 3 |
| Fidias challenge | 669.47 | 37.85 s | 15.62 s | 3 |
| Fortnite | 1,174.41 | 86.35 s | 19.90 s | 3 |
| MrBeast Gaming | 899.72 | 88.09 s | 45.74 s | 3 |
| Hermitcraft | 1,495.17 | 101.94 s | 15.83 s | 3 |
| Greg Rucka interview | 595.19 | 232.52 s | 32.93 s | 3 |
| Hindi excerpt | 56.02 | 22.71 s | 4.29 s | 1 |

The Studio reruns requested up to three 30-second vertical clips, Spotlight, pulse animation and word highlights where speech was available. They enabled local editorial review and speech leveling for dialogue. Scene descriptions were enabled on the picture-only reruns and the final MrBeast Gaming trial. An earlier MrBeast rerun without scene descriptions took 15.52 seconds. Enabling Qwen3-VL kept the first two selections and changed the third. MrBeast Gaming and Hermitcraft initially ran with transcription off. The two shorter interview fixtures are archived for reference.

- **File checks.** The batch benchmark fully decoded all 22 previews. It checked SHA-256 uniqueness within each batch, source boundaries, duration after cuts, audio presence and a maximum overlap of two seconds. Zero skipped previews. These checks cannot establish whether two moments tell the same story. The third MrBeast suggestion removed one occurrence of a repeated line from 706.5 to 707.5 seconds. It rendered 29.28 seconds from a 30.28-second range. A deliberate repetition can convey urgency, so the cut can be restored in Pacing. A separate FFmpeg test removed a two-second aside from 15 seconds, checked the resulting 13-second media, and verified the subtitle shift and audio duration.
- **Workflow and database.** The new partial index brought the local decision query from 2.472 ms p95 to 0.884–1.085 ms across two runs. The latest same-source check took 0.420 ms p95 and the queue query 0.561 ms p95. The benchmark uses rollback tables, 250 projects and 10,000 drafts. The plan chose a backward index scan for reviewed drafts. Temporal stage timings come from real event timestamps. Across eight final jobs, the first event arrived after a median 0.747 seconds and a maximum 1.218 seconds. A job can still wait for the heavy worker between stages.
- **Decoder.** Two runs per path on each 90-second 1080p H.264 sample produced identical 320 × 180 frame samples at 1 fps. Software took 5.08–5.31 s on MrBeast, 2.03–2.08 s on Boosie and 2.92–3.06 s on Kapoor. VideoToolbox took 15.93–18.45 s, 6.50–6.89 s and 6.86–6.94 s respectively. Kept software for this sampling path.
- **Hindi.** The same 56.02 seconds took Whisper Large v3 Turbo Q5 5.32 s and 882 MiB peak process RSS. Qwen3-ASR 1.7B 4-bit took 10.03 s and 1,748 MiB. Qwen recovered more of the opening phrase and mixed-language dialogue in this spot check. It also got names wrong. More subtitle cues do not establish lower error rates. Hindi remains selectable, with a glossary, review and SRT import. Word times for this model are estimates.
- **Local scene models.** With an empty storyboard cache, three moments per source and the same nine sampled frames, SmolVLM 500M took 13.04 s on the challenge and 13.26 s on Fortnite. Qwen3-VL 2B 4-bit took 7.96 s and 5.61 s. Peak process RSS reached 1,378 and 2,205 MiB respectively. One run per model and source, including load and seeking, before adding the text check. Qwen recognized construction and movement through the snowy arches. It still combined different people and inferred details outside the frame. Both missed a promotional card at 437 seconds. Local OCR read the card and the revised selection replaced the window beginning at 433 seconds.
- **Text review.** On the 595-second interview with existing frames and transcript, the ranking-only benchmark took 1.91 s without the local text editor, 10.76 s with the editor and 2.11 s on a cached repeat. The first three suggestions had no unanswered openings by the automated check. Human judgment is still required.

## Verification

91 backend and architecture tests passed with the PostgreSQL tests enabled. The browser suite passed 13 tests, including the cancelled generation, edited settings, English output, project trash and restore, source selection, alternate openings, revision export and mobile controls. Two separate network pilot cases were excluded from that run. The four new recordings were tested separately as described above. Generated API types, lint checks and the production frontend build passed.

## Repeat the checks

Install the normal local models with `make models` and optional Studio scene weights with `make studio-vision`. The verified 2B bundle occupies about 1.7 GiB. Set `JOB_ID` to the identifier of a finished local clip job. Each scene benchmark uses a temporary, empty cache. The YouTube script makes a public metadata request and never downloads media. An optional new search consumes additional API quota.

```sh
make types
STUDIO_TEST_POSTGRES=1 make check
make benchmark
cd backend
export PYTHONPATH=.
.venv/bin/python ../tests/benchmarks/youtube_candidates.py
.venv/bin/python ../tests/benchmarks/clip_batch.py --decode "$JOB_ID"
.venv/bin/python ../tests/benchmarks/editorial.py "$JOB_ID"
.venv/bin/python ../tests/benchmarks/storyboards.py "$JOB_ID" smol
.venv/bin/python ../tests/benchmarks/storyboards.py "$JOB_ID" qwen
```

