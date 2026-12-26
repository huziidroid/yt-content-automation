# Automatic post benchmark

## Scope

All generation ran on the 18 GB M3 Pro with installed MLX weights, existing automatic transcripts and scene observations. No manual copy, frame choices, title selection, reference captions or creator examples entered the measured runs. No footage was sent to another service. Timings exclude the initial download, cut selection, speech and vision passes. They include loading the writer, ranking, rendering the selected thumbnail and resizing the poster.

The 24 inputs include all 13 accepted automatic cuts from 30:15 and 10:28 podcast and interview recordings, four complete local pilot clips (a demonstration, Hindi interview, sport and comedy) and seven three-frame proxies made from the public Kixy samples in [review.csv](review.csv). Each proxy combines frames sampled at 0.35, 1.5 and 2.9 seconds without sound. It tests visual copy and layout, with no source title input. It cannot establish full-story understanding, quality of spoken captions or performance on viewers.

[Kixy’s public clipper](https://kixy.ai/tools/youtube-shorts-clipper) and [public examples](https://kixy.ai/) provide a reference for presentation. Standalone Kixy export metadata and cover files for these inputs were unavailable. No direct title or platform copy win can be assigned.

## Observations

The timed run took 135.17 seconds with empty post caches, a median of 5.39 seconds per input and a maximum of 13.93 seconds. Peak reported process RSS was 1.78 GiB, excluding separate FFmpeg processes and any additional Metal allocations. Replays reuse valid receipts. A flagged summary deliberately runs again.

Independent reviewers checked whether visible subjects and claims were supported by the three sampled frames, and whether a readable cover conveyed a concrete situation beyond labeling a person or a setting. Both the public opening frames and local covers showed identifiable subjects on seven of seven. Five local posters conveyed a specific premise at phone size, up from three on the earlier pass. None of the seven Kixy frames at 0.35 seconds met that standalone text criterion. A video opening serves a different purpose from a poster. Two local posters remained descriptive, and some action text was small.

The first review supported six of seven titles and five of seven caption sets. A repeat caught a vehicle being called a boat. A later run inferred speech and eye contact in silent scenes. After revising the visual prompt and checks, reviewers supported seven of seven top titles and 21 of 21 caption fields. Agreement with visible frames does not measure appeal. These are development examples used for iteration, not a blind held-out test. Some sparse scenes produce identical copy across platforms. The news and Hindi examples still show transcription artifacts and awkward grammar. Review names and claims before sharing.

## Replay

From the repository root, obtain only the public reference frames using the optional first command. Subsequent steps run locally. Supply a new directory under Reel Studio's analysis folder, a completed unedited clip job ID and the local path for the optional pilot files. Omit the pilot flag to use just the seven samples. Additional job flags include entire runs.

```sh
(cd clients/web && node ../../tests/benchmarks/public-post-frames.cjs "$HOME/Movies/Reel Studio/analysis/public-frames")
cd backend
export PYTHONPATH=.
root="$HOME/Movies/Reel Studio/analysis"
.venv/bin/python ../tests/benchmarks/post_fixtures.py "$root/public-frames" --pilots "$PILOT_DIRECTORY"
.venv/bin/python ../tests/benchmarks/posts.py "$root/new-trial" --job "$CLIP_JOB_ID" --fixtures "$root/post-trial/trials.json"
.venv/bin/python ../tests/benchmarks/post_report.py "$root/new-trial"
```

The report references local JPEGs. Keep results and recordings on this Mac. The project card test also verified a save, changed aspect ratio, new 360 by 360 playback, reload and reopening the saved canvas. An isolated PostgreSQL test completes two edits out of order, checks a mixed edited and untouched bulk export, and verifies earlier history. One existing 55.64-second saved preview was rebuilt in 4.73 seconds including queue time. On the small local settings table the profile list and key lookup took 0.032 ms and 0.015 ms in PostgreSQL. These are local observations, not capacity estimates.

