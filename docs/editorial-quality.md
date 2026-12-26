# Editorial quality and comparison plan

The goal is to find more complete, distinct, publishable stories in the first three suggestions, with less time spent fixing each one. [Kixy's published Shorts flow](https://kixy.ai/tools/youtube-shorts-clipper) describes link or upload, automatic hooks and payoffs, vertical framing and captions. That is the public workflow baseline. We have no paired Kixy exports or channel retention measurements yet.

## Changes available now

1. **Find the end of the thought.** Check for a reply after the last question. Give short complete answers credit. Penalize cuts that stop on questions. Visual-only candidates get more credit when motion lasts across samples and there is time to see what happens around the peak.
2. **Compare the suggestions as a set.** Filter overlapping cuts and repeated phrases. When multilingual embeddings are available, a strong near-match can suppress a repeated speech passage. Weaker matches lower priority so a different story can surface early. Visible labels stay out of speech comparisons. The local text editor reviews the shortlist when enabled. Review opens in editorial order for new batches and falls back to score for older batches.
3. **Review the decision.** Open **Why this moment?** for the opening, turn, ending and visual evidence. Choose **Try another opening** to change the in-point to another recorded sentence in the first eight seconds. Studio can search up to 18 seconds into a longer clip. See the [measured trials](clipping-milestones.md). The picker preserves the ending and allows Undo. Suggestions skip immediate replies, obvious dependent starts and choices that would leave less than eight seconds. No new dialogue is written. Source-language suggestions can appear alongside translated captions.
4. **Check the framing.** Follow the speaker uses local Light-ASD when available and falls back to mouth motion and speech energy. It can miss reactions, interruptions and people talking over each other. A wide or stacked composition is the fallback when evidence is weak. A switch count does not establish accuracy.

## Measured on the M3 Pro

| Check | Observation |
| --- | --- |
| Live YouTube link to 595.19 s interview | The browser requested 20 s clips. Download and local generation took 78.47 s for ten previews. The recording had been processed before, so cached analysis may have been available. All were within bounds and no pair overlapped by more than two seconds. |
| Review of that batch | The model classified five as standalone and flagged five for context. Nine used estimated speaker framing. Three additional openings were available. These are model judgments, pending independent human ratings. |
| Downloaded portrait edit | 1080 × 1920 H.264, 22.055 s video, 22.040 s AAC audio. Export took 7.94 s. Stream duration agreement is a technical check. Inspect lip sync separately. |
| Cached 595.19 s interview, 314 cues | Before and after, first local editorial ranking took 9.91 and 9.68 s. Repeat ranking took 1.87 and 1.82 s. Peak process memory was 1,856 and 1,603 MiB. One comparison per version. No statistically established speedup. Five alternative starts in this topic-guided run mapped to transcript cues. |
| Concurrent submission | Twelve identical submissions created one Temporal job. Three previews from the cached source took 7.21 s. API p95 was 8.42 ms over 26 samples. A cancelled export returned no result. A second export completed an eight-second portrait edit in 3.07 s. |
| PostgreSQL | The rollback-only benchmark measured p95 for pending jobs at 0.34 ms, the queue at 0.46 ms, a project at 0.33 ms and feedback at 0.92 ms. No schema changes. |
| Live Twitch, Kick, Dailymotion | A finished recording per platform, 60.05, 44.72 and 68.36 s respectively. Each produced a locally decoded 10 s vertical clip with audio on two runs. The second run took 33.26, 30.82 and 33.29 s including transfer. The first Kick attempt before the fix failed because its stream omitted height. The selector now accepts an unspecified HLS height and prefers combined audio and video over silent fallback. |
| Limits | Adapter tests exercised short public recordings and visual ranking. They did not measure transcript accuracy, all VOD formats, long recordings or live broadcasts. Some older links were unavailable. |

## Run a fair comparison

Use the same recordings and comparable target lengths, languages and framing. Include English and Hindi or Hinglish interviews, interruptions, repeated footage and visual demonstrations. Preselect sources before seeing either output. Record failures and short batches separately. Keep all source files and exports outside the repository.

For each recording, place the first three unedited results in `INPUT/<recording>/studio/` and `INPUT/<recording>/kixy/`, named `1.mp4`, `2.mp4` and `3.mp4`. Run from the repository root.

```sh
python3 tests/benchmarks/compare.py prepare INPUT OUTPUT
python3 tests/benchmarks/compare.py score OUTPUT
```

Between commands, have an independent reviewer use only the `OUTPUT/review` directory. The script shuffles batches and keeps each batch in rank order. Visible watermarks or styles may reveal the provider. Mark each check in `ratings.csv` as 0 or 1. A passing clip has a clear first three seconds, resolves the idea, preserves meaning and names in captions, frames the right speaker or action, and adds a distinct story within its batch. Time any edits in whole seconds. Count a missing moment or a clip requiring a different excerpt as a failure. Record disqualifications in reviewer notes. The tool rejects missing, duplicated and incomplete ratings.

Compare the percentage passing all checks and the median editing time. Require more passing top-three clips without a regression in edit time, caption accuracy or framing before preferring an engine. Retest across independent recordings and reviewers. The scoring tool has been exercised with synthetic data only.

## Next comparison

See the [local model rollout and test results](studio-quality.md) for scene descriptions, audiovisual speaker detection, opening recommendations, Hindi transcription, motion captions and owner analytics. Compare model-assisted runs with the same inputs and settings. Record missed and false speaker changes per minute, meaning and name errors, and the fraction of recommendations reviewers keep. Reserve retention comparisons for linked, authorized uploads.
