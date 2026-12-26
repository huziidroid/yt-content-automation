# Local sound and clipping trials

Tested on an M3 Pro with 18 GB unified memory. Media, transcripts, voice synthesis, inference, rendering and review stayed on the Mac. The comparison used public playback samples. No project was uploaded to another service.

## Try the changes

**Get clips** pairs picture with audio when the source allows it. An advertised audio stream that fails to merge raises an error. An import without a track and an import with a silent track have separate labels. The signal test reads stereo samples until it finds a peak above 0.001. A peak alone cannot tell us whether anyone is talking.

**Restore audio** appears on eligible silent projects with a verified YouTube origin. It creates a separate project and runs the clipping pipeline again. Retrying from the original returns the same copy. The worker checks duration, track offsets, audible samples and four matching frame locations, requiring three matches. Editable credits alone cannot trigger retrieval. An older upload without import provenance may need its authorized original file. Existing edits remain in the original project.

**Edit clip → Sound & voiceover** supports importing a local track, English and Hindi macOS narration, two music sounds, an opening effect, noise reduction, adjustable level, speech ducking and a twelve-second mix preview. The editor warns if narration runs past the retained video. Preview and export use the same audio filters. Speech with its own music is still a single track.

The two music sounds are local arrangements of measures 1–4 of J. S. Bach’s BWV 846 from the [1866 Bach-Gesellschaft edition edited by Franz Kroll](https://imslp.org/wiki/Prelude_and_Fugue_in_C_major,_BWV_846_(Bach,_Johann_Sebastian)). This is one public-domain score. No third-party performance was downloaded. For original music, [ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5) has an Apple Silicon path. This was a feasibility review only. A future trial should time a short instrumental in isolation, measure swap and peak memory on this Mac, then unload the generator before clipping. No music model was installed.

## Measured runs

Five Temporal clip jobs produced three previews each. All 15 decoded without error. Times include queue wait, exclude import and are single runs. The long re-clips reused cached analysis. They are unsuitable for predicting full first-run latency.

| Source | Input | Job | Notes |
| --- | ---: | ---: | --- |
| Fidias challenge | 11m 09s | 73.73 s | Fresh recovered source. Import took another 330.4 s. The three previews measured −19.8 to −19.2 dB mean volume. One apparent English recognition error needs review. |
| Business screen share | 39m 56s | 14.01 s | Cached. Two camera tiles above one complete dashboard with a separate caption band. |
| Hindi interview | 69m 00s | 32.05 s | Cached before the new pause splitter. One of three clips triggered a peak warning. Only the excerpt was rerun with the final splitter. |
| Minecraft | 44m 26s | 18.55 s | Cached analysis, fresh peak checks. Two encounters, then a relatively weak exploration pick. |
| Ashley Graham interview | 46m 32s | 216.54 s | Cached. Waited 208.88 s for another local job, leaving 7.66 s. Two close-up plus wide compositions and one wide fallback. |

One of five initial silent sources had an eligible original. Its three new clips carry sound. Four other recordings credited music and remained picture-only. The gaming demonstration below uses newly added sound.

### Full-resolution validation

The production renderer created local H.264/AAC 1080 × 1920 files. Times include rendering and verification after selecting the draft. FFmpeg decoded every file, including the edit with a cut. Differences are absolute audio and video track lengths. They do not measure lip sync.

| Clip | Length | Render and verify | Track difference | Mean volume |
| --- | ---: | ---: | ---: | ---: |
| Minecraft with narration, bells and opening effect | 15.58 s | 3.64 s | 16.8 ms | −24.8 dB |
| Automatic Hindi interview with speech and soft keys | 29.92 s | 4.63 s | 10.0 ms | −18.2 dB |
| Podcast screen share with speech, ducking and one cut | 29.58 s | 3.15 s | 23.3 ms | −16.3 dB |

A separate reviewed Hindi export took 4.68 s. It uses the new pause splitter, a name glossary and manually checked corrections for several words. Keep it separate from automatic accuracy results.

### Model checks

- On eight identical Minecraft frames, Qwen3-VL 2B 4-bit identified the attackers at 599.5 s and 2654.5 s. SmolVLM 500M missed the latter and called crafting hostile. Qwen mislabeled the red flowers as a menu. Both models made errors. The new scoring removed the flowers from the top three. It compares a three-frame description with the peak subject, discounts dark shots and marks uncertain results for review.
- A controlled 23.77-second, 69-word Hindi and Hinglish test used six synthetic Lekha utterances. Whisper large-v3 Turbo made nine word edits in 6.59 s. Qwen3-ASR made three in 4.25 s. Qwen with the supplied glossary and spelling cleanup made zero in 4.33 s. The cleanup was tuned with these prompts. This is a regression fixture, with no independent estimate of natural speech accuracy.
- On the natural Hindi interview the default recognizer misheard a name and a phrase about a death. A glossary helped with the name. Comparing 12, 16 and 28 second windows showed different substitutions. Splitting at sustained pauses placed the cue after a pause at 381.33 s instead of 378.36 s. Nearby speech still had errors. The new model cache key keeps old timings separate. No full-length cold timing is available for this change.

### Comparison with public clips

We compared opening samples from three public [Kixy clips](https://kixy.ai/tools/kick-clip-maker) at 0.35, 2.5 and 4.5 seconds with the rendered outputs. Kixy gives reactions more screen space and puts high contrast words close to the subject. The Hindi close-ups come closest to that treatment. The local screen share keeps the chart complete but its small text still needs a phone check.

The public YouTube comparison used five creator-labeled AI examples, including [Minecraft](https://www.youtube.com/watch?v=74YJekhNqxI), a [gameplay intro](https://www.youtube.com/watch?v=C5ottWqY_Ac), a [dog podcast](https://www.youtube.com/watch?v=6zHrP09__Sk), a [two-person interview](https://www.youtube.com/watch?v=erdlNQHO3Ew) and [street interviews](https://www.youtube.com/watch?v=cN4nJPD5qWo). We sampled frames at roughly 0.4, 2.5 and 4.5 seconds, with later checks where available. The AI game reveal was easier to read early. The revised local clip shows the encounter in a single portrait crop. Some generated podcast examples kept small speakers in landscape bands. Our two-guest layout makes speakers larger. The small gameplay HUD and tiny dashboard labels remain weaknesses.

These were different recordings, with no paired Kixy export, blind preference study or retention data. The comparisons address composition and opening clarity only.

## Checks and reproduction

Two independent reviews covered source provenance, resource bounds, background operations, recovery eligibility, editor behavior and visible results. Follow-up changes included bounded audio work, stable timeline updates, export blocking during track creation, a duration warning and revised screen-share and gaming layouts. The browser test delays narration while editing a headline, then checks that the edit is preserved and the voice reaches the export dialog.

The PostgreSQL benchmark used rollback-only tables with 10,000 jobs, 10,000 drafts and 250 projects. Queue, project and pending query p95 times were 0.702, 0.446 and 0.300 ms respectively. Local preferences took 1.009 ms at p95. These timings cover the queries in the benchmark, excluding HTTP and inference.

Run from the repository root with the local services and models installed.

```sh
STUDIO_TEST_POSTGRES=1 make check
make benchmark
cd backend
PYTHONPATH=. .venv/bin/python ../tests/benchmarks/hindi_speech.py
PYTHONPATH=. .venv/bin/python ../tests/benchmarks/game_frames.py "$GAME_FILE" 599 755 2654 2053 911 1548 2212 2228
PYTHONPATH=. .venv/bin/python ../tests/benchmarks/clip_batch.py --decode "$CLIP_JOB"
cd ../clients/web
STUDIO_SOUND_PROJECT="$SILENT_PROJECT" pnpm test --grep 'Preview a public|Quick settings|Studio options'
```

Use the Minecraft trial file for the listed timestamps, a local clip job ID for the decode check and a silent project with at least one draft for the browser test.
