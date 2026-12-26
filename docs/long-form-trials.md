# Long-form clipping on Apple M3 Pro

Reel Studio, 25 December 2026. All inference, source analysis, editing and rendering ran on the local Mac with 18 GB of unified memory. Only public search, eligible downloads and viewing Kixy's public examples needed the network. No footage went to a model provider or to Kixy. YouTube Analytics remains deferred.

## What to try

Choose **Create clips → Clip settings → Processing → Studio · in-depth**. For a comparable batch choose 9:16, three clips, about 30 seconds, Spotlight and Pulse. Enable visual analysis, speaker detection, editorial review and **Join interrupted stories** where available. Use source captions for Hindi. Check the suggested opening, review warnings and inspect any join in Pacing. The editor's **Slow zoom in** switch is available with Fill and crop.

## Five longer sources

Four sources came from public US or India YouTube searches filtered to Creative Commons, embeddable non-music results ordered by views. The selection used 30–90 minutes, at least 10,000 views and at least 1% likes plus comments divided by views. These are whole-video counts observed during selection. They do not measure an individual highlight's performance. I also reused the existing English podcast for speech and small guest panels.

| Source | Duration | Views and interaction rate | Input | Repeat time for three previews |
| --- | ---: | ---: | --- | ---: |
| [Tanner Fox, behind the scenes at MrBeast's competition](https://www.youtube.com/watch?v=NRC8yV0dSig) | 30:23 | 420,859 · 2.84% | Picture | 6.21 s |
| Build a 1-Person Business with AI Agents | 39:56 | Local recording | English speech | 15.11 s |
| [Minecraft horror challenge](https://www.youtube.com/watch?v=buBXpicE-gM) | 44:26 | 1,272,317 · 2.55% | Picture | 5.59 s |
| [Ashley Graham and Kim Kardashian West](https://www.youtube.com/watch?v=264aaUUvB9U) | 46:32 | 3,686,664 · 1.48% | Picture | 7.84 s |
| [Akshay Kumar interviewing Narendra Modi](https://www.youtube.com/watch?v=zKO0-J7bDcQ) | 69:00 | 75,924,052 · 1.95% | Hindi speech | 13.19 s |

Total source duration was 3h 50m 16s. The new downloads were low-resolution benchmark inputs. Picture-only trials measure visual selection and composition. Only the six speech clips exercise audio and captions. No source was published.

## Findings across the six milestones

1. **Editorial judgment.** Studio now considers a specific challenge and subsequent outcome, late unanswered questions, interruptions, promotional material and the timing of reactions. Local text review compares shortlisted excerpts in context. The celebrity interview moved from a promotional montage at 0:06 to a conversation at 23:42. The outdoor challenge moved from a transition and car dashboard to paintball at 24:08. Two Minecraft picks now show encounters. The third mistook a flash of red flowers for potential action. The scene model also missed a visible enemy. Treat scene estimates as hints.
2. **Multi-part stories.** Up to three chronological cuts can bridge explicit intermissions with a return, repeated lines, asides and quiet pauses. The automated fixture checks a setup, interruption, resumed answer and final payoff. The real English batch contains one story cut. This does not establish reliable reconstruction of loosely related scenes minutes apart.
3. **Camera and edits.** Stable close-ups can get a gentle zoom. When two guests are stacked in a narrow column beside slides, the upper panel magnifies the guests and the lower one keeps the whole scene. The engine avoids horizontal speaker switching for those layouts. The latest five runs did not exercise a confirmed Light-ASD switch or an automatic zoom. A moving crowd still warrants manual framing review.
4. **Captions.** Studio refines source-word starts around 10 ms energy samples and interpolates missing timings over voiced intervals. Spotlight defaults are larger for Devanagari. All 6,252 English and 10,576 Hindi tokens had ordered in-range starts. This measures coverage. No hand-labelled word-error or timing benchmark was available. The Hindi transcript still contained malformed words and passages that need correction. English translation and Roman Hindi need separate evaluation.
5. **Finished-video review.** All 15 final previews, 449.38 seconds in total, fully decoded with expected duration and track presence. No identical files or pairs sharing more than two seconds of source time appeared within a final batch. Those checks cannot rule out semantic duplication. The reviewer sampled 360 frames, checked audio where present, and flagged one Hindi ending and a second Hindi clip with frequent audio peaks. The local vision model returned OK on every final clip, including weak selections. Human review remains important. Widening and fallback to a reserve clip were tested with injected failures. Neither repair was needed in these 15 previews.
6. **Performance.** The table records one final repeat per source, measured from clip job creation to completion with analysis, speech and applicable model caches available. Median 7.84 s. The guest-column shortcut reduced the warm English job from 22.96 to 15.11 seconds. The initial Hindi pass took 562.04 s including 506.70 s for transcription. Other first passes mixed cache states and engine versions. None of these figures include acquisition or final full-resolution export.

## Comparison and review

I inspected [Kixy's Shorts examples](https://kixy.ai/tools/youtube-shorts-clipper) and [gaming examples](https://kixy.ai/tools/kick-clip-maker). The three public gaming players were 270 × 481. Samples at 0.35, 2.5 and 4.5 seconds showed large subjects, reaction cuts and prominent yellow word captions. The strongest local close-ups give subjects similar prominence. Local wide shots sometimes shrink speakers into a narrow band. The independent visual reviewer preferred the new conversation and outdoor selections, and found the Hindi captions small. The last pass enlarged captions and adjusted the guest and challenge layouts.

These public teasers support a style and feature comparison. They cannot establish which engine selects better stories from identical sources, renders faster, or achieves better retention. The [blind review protocol](editorial-quality.md) describes the paired test. No pass rate for publication, speaker accuracy or story completeness is inferred from the automatic checks.

## Repeatable measurements

From the backend folder run `PYTHONPATH=. .venv/bin/python ../tests/benchmarks/clip_batch.py --decode JOB_ID ...` on completed local jobs. Run `PYTHONPATH=. .venv/bin/python ../tests/benchmarks/long_form.py JOB_ID ...` against each checkout with identical stored frames and transcripts. This second test isolates the shortlist, with model inference disabled. The median of three timed passes after warm-up rose from 49.5 to 98.3 ms for English and 72.6 to 158.0 ms for Hindi. Picture-only results stayed between 6.5 and 12.4 ms. Added narrative checks cost CPU time. Model inference and video processing still dominate.

Run `STUDIO_TEST_POSTGRES=1 make check` and `make benchmark` at the repository root. Two local query-plan runs gave p95 ranges of 0.42–0.58 ms for the queue, 0.31–0.44 ms for project loading and 0.67–1.98 ms for local preferences. The Temporal measurements use real job events. The independent workflow and interface reviews covered retry reuse, removed footage, long pauses, camera fallbacks, preset restoration, editor parity and review warnings.
