# Automatic clipping benchmark · 25 December 2026

## What was compared

All local media processing ran on an Apple M3 Pro with 18 GB of memory. No footage was sent to Kixy, a model service or a channel. No publishing took place. No one selected openings, supplied a script, changed a crop, chose a soundtrack, edited captions, kept a preferred clip or discarded a weak export. Reviewers scored the results after the engine made its choices. This is an iterative development set, so the final numbers are descriptive and need confirmation on new recordings.

[Public Short references](shorts.csv) and [format checks](formats.csv) cover 29 unique Shorts. The YouTube Data API returned up to 50 short videos per query ordered by views. We required public visibility, a Shorts tag, 12–60 seconds, at least one million views, public likes and comments, and at least one interaction per hundred views. We excluded the music category and took the top five by (likes + comments) / views with one result per channel per search. One duplicate across searches was removed. The pages returned canonical Shorts links and portrait dimensions for all 29 entries. Categories are search topics, not manually assigned labels. Region is the search setting, not the location of viewers.

| Search topic | Unique entries | Median length | Median views | Median interactions / views |
|---|---:|---:|---:|---:|
| Minecraft gameplay | 5 | 53 s | 20,699,550 | 6.08% |
| Celebrity podcast | 5 | 39 s | 6,222,655 | 4.52% |
| MrBeast challenge | 5 | 49 s | 50,663,658 | 5.00% |
| Hindi podcast (IN) | 5 | 57 s | 28,490,830 | 4.39% |
| Travel vlog | 5 | 58 s | 10,365,676 | 5.65% |
| Business podcast | 4 | 51.5 s | 4,572,931.5 | 5.49% |

The cohort median was 49 seconds, 17,901,487 views and 5.434% interactions per view. Only the duration and aspect ratio were used as format targets. This selection intentionally favors outliers. The [YouTube view definition](https://support.google.com/youtube/thread/333869549?hl=en&msgid=334928170) includes starts and replays. These numbers cannot measure reach, retention, or likely performance for an unpublished clip.

## Reference and scoring limits

[Kixy’s Shorts tool](https://kixy.ai/tools/youtube-shorts-clipper) describes automatic clipping. The [public demos](https://kixy.ai/) available for comparison were three gaming openings, one podcast and three car challenges. All seven lasted five seconds. No matched-source Kixy exports or evidence of their editing history was available. Treat them as examples of presentation only. A separate Kixy benchmark for Hindi, business or travel was unavailable.

The visual test sampled 0.35, 1.5 and 2.9 seconds with no sound. A clear subject requires an identifiable focal point without distracting duplication or a crop that cuts it off. An understandable premise requires visible action, a meaningful reaction or a readable setup. Only the first three samples count. A reviewer can miss a spoken setup or captions between frames. This test cannot establish full story quality or watch time.

## Replay

From the backend folder with installed models, a configured YouTube Data API key for metadata only, and local authorized source jobs, run the following commands. Use the same input order on both arms.

```sh
export PYTHONPATH=. HF_HUB_OFFLINE=1
.venv/bin/python ../tests/benchmarks/public_shorts.py > /tmp/shorts.csv
.venv/bin/python ../tests/benchmarks/verify_shorts.py < /tmp/shorts.csv > /tmp/formats.csv
.venv/bin/python ../tests/benchmarks/automatic.py JOB_ID_1 JOB_ID_2
.venv/bin/python ../tests/benchmarks/opening_frames.py "OUTPUT_DIRECTORY" /tmp/openings
```

The harness refuses corrected subtitles, custom vocabulary and translated transcripts. It reuses only frame analysis and machine speech from completed jobs. It ignores ratings, prior clips, saved revisions and manual feedback. Use `--transcribe` to rerun the transcription stage with normal cache behavior. The original recordings and generated previews were cleared as requested. The retained snapshots record abbreviated content hashes, timings, settings and measurements without media. A new run needs source files and new job IDs. Live search results can change.

## Results

Two independent AI reviewers assessed 32 shuffled contact sheets. Both used the same three timestamps. No arm labels appeared on the sheets, though video content could be recognizable. One reviewer had seen the references and earlier versions. No clips were edited or dropped after review. [Individual decisions](review.csv) use zero-based source and output indexes in the result snapshots. Each pair of numbers below reports how many passed both criteria for reviewer A and reviewer B, followed by the number evaluated.

| Genre | Baseline A / B of n | Studio A / B of n | Kixy A / B of n |
|---|---:|---:|---:|
| Gaming | 0 / 0 of 3 | 2 / 2 of 3 | 3 / 2 of 3 |
| Podcast | 0 / 0 of 2 | 1 / 1 of 2 | 0 / 1 of 1 |
| Challenge | 0 / 1 of 2 | 1 / 1 of 2 | 2 / 2 of 3 |
| Hindi interview | 0 / 0 of 2 | 0 / 0 of 2 | unavailable |
| Travel | 0 / 0 of 1 | 0 / 0 of 2 | unavailable |
| Business | 0 / 0 of 2 | 1 / 1 of 2 | unavailable |
| Three shared genres | 0 / 1 of 7 | 4 / 4 of 7 | 5 / 5 of 7 |

Across all genres both reviewers judged 11 of 13 Studio clips clearly framed and 6 of 13 understandable, with 5 of 13 passing both. In the shared genres each reviewer passed 5 Kixy examples, with agreement on 4. The samples have different source material and genre weights. The differences do not establish a statistically reliable winner.

The pipeline now discounts contextless replies and menus, protects complete speech when evaluating action windows, and shortens the lead-in for confirmed gameplay events. Wide tracked crops reduce duplicated views. Studio story mode can use a short verbatim sentence for the opening, subject to confidence and cut boundaries. This is still vulnerable to ASR errors. One headline covered a speaker in the slides layout. After scoring, automatic headlines were disabled for split layouts and covered by a regression test. That fix has not been tested on another real render since cleanup. The recorded score includes the failure.

### Performance and coverage

The source order was silent Minecraft, narrated Minecraft, an English comics podcast, a car challenge, a Hindi interview, an Urdu travel vlog and a business discussion with screen sharing. All runs used the same automatic preset and requested up to two clips per recording. The primary comparison reused the original machine transcripts across versions, including their errors. No manually polished export entered the test. The measurements cover rendered 360 × 640 previews generated by the normal Studio selection and review code. They exclude acquisition, initial frame extraction, speech recognition, queue time and 1080p export.

| Automatic run | Outputs / requested | Automatic checks passed | Opening quotes | Selection and rendering |
|---|---:|---:|---:|---:|
| [Baseline](baseline.json) | 12 / 14 | 10 | 0 | 225.41 s |
| [Revised selection](selection.json) | 12 / 14 | 11 | 1 | 182.24 s |
| [Opening trial](opening.json) | 12 / 14 | 11 | 7 | 133.86 s |
| [Final scored run](release.json) | 13 / 14 | 11 | 5 | 139.07 s |

Later runs benefited from cached model results, and some other local tests ran concurrently. Timings are observations, not a controlled speedup. The final process peak RSS was 4.34 GiB, excluding subprocesses and other system memory. All 13 final previews decoded in full using FFmpeg with error checking. Twelve had audible streams with mean volume from −20.7 to −18.6 dB and word captions. One source had no sound. The engine selected one event there and left the other slot empty. No within-source pair overlapped by more than two seconds. Eleven of 13 fell inside the reference duration range. Median duration was 47.92 s versus 49 s for public Shorts.

[Database plans and workflow history](performance.json) include a separate rollback benchmark with 10,000 draft rows. Queue read p95 was 0.821 ms, pending lookup 0.803 ms and update 0.584 ms. Across 157 previously completed clipping workflows the median initial wait was 0.588 s and elapsed time 13.44 s. Historical jobs used varied settings and durations. They are excluded from the quality comparison.

### Speech validation

Six existing human reference excerpts were used to measure transcription only. Recognition with Qwen3-ASR and pause segmentation made 10/89 and 30/104 word errors on the two sets. Adding 200 ms of quiet context to both ends of each utterance before decoding reduced the counts to 9/89 and 26/104. Timing still uses the original waveform. A second run through the updated implementation reproduced 35/193 (18.1%, previously 20.7%). The samples come from one interview and do not validate broad Hinglish accuracy. The primary clip runs used cached speech and cannot establish the effect of this change on full-length Hindi clips.

The travel recording previously switched scripts. A [separate automatic transcription run](urdu-first.json) used the installed Whisper Turbo model with a stable Urdu language setting selected from audio. Transcription took 75.7 s on 873.85 s of material. Both previews initially had ending warnings. Recognizing common Urdu sentence-final verbs yielded [two previews](urdu-release.json) of 49.38 s and 39 s without those warnings using cached transcription. This is a boundary check. No Urdu word-error reference was available. Neither additional render replaced a scored clip.

### Permissions and cleanup

Downloaded recordings keep their provenance when attached from the local library. Video permission and permission to reuse original audio are checked on linked exports, including batches, retries and worker execution. Muting the source removes the original audio stream from that mix. These are user declarations. They do not verify copyright ownership or clear rights to separately added tracks. [YouTube’s copyright guidance](https://support.google.com/youtube/answer/2797449) explains why credit, editing and short use do not guarantee protection.

The reset removed 91 projects including Trash, 26 assets, 564 drafts, 66 revisions, 271 jobs, 18 project source links including 12 saved links, their histories and local video files. Application settings, model files and the separate sound library were preserved. Projects created after reset are outside that cleanup.
