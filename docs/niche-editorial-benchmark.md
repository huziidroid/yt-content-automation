# Gaming and Technology editorial benchmark

26 December 2026 · Local Studio mode · Apple M3 Pro, 18 GiB

## What changed

| Priority | Capability | How it works |
| --- | --- | --- |
| P0 | Niche selection | Combine the project's frozen brief and content type. Gaming favors pressure, a move and its outcome. Technology favors the problem, demonstration and consequence. |
| P0 | Story checks | Score opening context and ending separately. Penalize sign-offs, ads, repetitions and unresolved calls. Carry a supported challenge rule into the opening. |
| P0 | Independent model review | Qwen3 4B writes copy. Qwen3-VL 2B checks rendered preview evidence separately. Inconclusive results and suspect claims need review. |
| P0 | Speech verification | Compare local Whisper Small and large-v3 Turbo for eligible English recordings. Detect loops, check numbers, reconcile recurring terms, and repair a dropped sentence end only with matching context across a decoder reset. Keep manual subtitles intact. |
| P0 | Ranking | Rescore after context and visual review. Preserve editorial order for the shortlist. Penalize overclaiming in generated copy. |
| P1 | Gameplay | Show a larger view alongside the complete game interface. Keep short challenge labels in the caption band. |
| P1 | Technology | Keep the full screen alongside the enlarged detail in eligible portrait demos. Respect explicit framing choices. |
| P1 | Subtitles | Group words using available time, move captions off key content and flag fast passages. |
| P1 | Publishing | Require review of flagged drafts before scheduling. Recheck the final export for unexpected silence or excessive new fast captions before external upload. |

## Protocol

Reuse the original local recordings with their YouTube Creative Commons attribution. Both previous and current batches use Studio quality, a 60-second target, up to three clips, vertical 9:16, automatic framing and animated Classic subtitles. Gaming uses the Gaming content setting. Technology uses automatic content detection. Each has its own brief. No manual cuts, copy changes, subtitle corrections or picking the best three from a larger batch. No external model calls or live posts.

- [BellaFox Gaming](https://www.youtube.com/watch?v=_I6PC3moHQw) · 849.03 seconds · 1080p60
- [Eric Murphy](https://www.youtube.com/watch?v=ZQX4FLrm9ac) · 600.92 seconds · 1080p24

Two independent AI reviewers saw nine randomly labeled opening strips per niche in opposite orders before receiving longer story samples. Each strip contained muted frames at 0.35, 1.5 and 2.9 seconds. They scored subject visibility, a specific premise or event, and visible, legible subtitles clear of key action. A missing subtitle scores zero. They then assessed the new stories using eight frames per clip and transcript excerpts. This cannot measure audio quality or continuity throughout playback.

Reference set from [Kixy's public demos](https://kixy.ai/)

- Gaming [1](https://kixy.ai/wizard-ideas/gaming-2.mp4), [2](https://kixy.ai/wizard-ideas/gaming-1.mp4), [3](https://kixy.ai/wizard-ideas/gaming-3.mp4)
- Talking heads [1](https://kixy.ai/wizard-ideas/podcast-1.mp4), [2](https://kixy.ai/wizard-ideas/captions-1.mp4), [3](https://kixy.ai/wizard-ideas/podcast-2.mp4)

The Kixy references are five-second samples from different footage. Its Gaming examples lack subtitles in these frames. Talking heads are a weak proxy for product demonstrations. These sources were used during development. Repeat on unseen recordings before generalizing. This comparison cannot establish audience retention or superiority over Kixy on matched inputs.

## Results

Votes out of six per cell, three samples and two reviewers. Each comparison uses the same reviewers for all three sources within a niche.

| Niche | Source | Subject visible | Clear premise | Legible subtitles |
| --- | --- | ---: | ---: | ---: |
| Gaming | Previous | 6 | 3 | 6 |
| Gaming | Studio | 6 | 6 | 6 |
| Gaming | Kixy | 4 | 4 | 0 |
| Technology | Previous | 4 | 2 | 4 |
| Technology | Studio | 6 | 4 | 6 |
| Technology | Kixy talking heads | 6 | 2 | 4 |

An earlier Technology iteration scored 1/6 on premise against 5/6 for previous clips with the first pair of reviewers. The opening often finished a sentence too late and one title centered on an accessory mentioned only at the end. Studio now pairs a recurring product with a supported feature or comparison. A fresh pair rescored all nine Technology openings. The difference in baseline votes between panels shows why individual votes should be treated cautiously.

Both Gaming reviewers preferred the second story, with the rising tally and vehicle attack. Studio selected the immediate rescue first. G3 has a disputed health callout and ends before the sniper encounter resolves. Studio flagged both. The split layout can repeat imagery, and source overlays may contain contact details.

Both Technology reviewers preferred the first story with its fan-community punchline. T2 answers the Linux question early and drifts into collecting. T3 opens with an awkward café reference and a dark transition. The transcript says 2007 around 12 seconds. [Lenovo announced completion of the acquisition on May 1, 2005](https://news.lenovo.com/pressroom/press-releases/lenovo-completes-acquisition-ibms-personal-computing-division/). Correct or remove this claim before use. Local visual review did not catch it. The model checks for consistency with the supplied evidence and can miss factual errors or raise false alarms.

## Local performance and verification

| Niche | New draft batch | Export all three | Fast passages before → after | Max audio/video track duration difference |
| --- | ---: | ---: | ---: | ---: |
| Gaming | 29.7 s | 53.4 s | 9 → 6 | 13.33 ms |
| Technology | 51.4 s | 22.8 s | 25 → 14 | 33.33 ms |

Elapsed job times from PostgreSQL with a local Temporal worker. One final run per input with cached originals, signals, speech and eligible model results, new projects, renders and exports. Excludes download and post-export benchmark file checks. Development tools ran concurrently. A separate first Turbo transcription pass alone took about 47.5 s and 30.0 s respectively. No cold-start speedup is inferred. Qwen3-ASR was used as an additional local spot check only. Two model failures observed in testing were repeated speech loops and a missing word at a 120-second decoder boundary. Tests cover fallback, matching context, partial words and duplicated boundary words.

Fast passage counts use at least three words and over 4.5 words/s. Cuts and durations differ. These are raw counts, not normalized rates. A 60-second target allows a longer complete sentence. Track duration differences do not establish lip sync.

PostgreSQL used the jobs_owner_recent index for the recent jobs query. After two warmups and 30 samples per niche, Gaming (13 rows) measured 0.116 ms median and 0.212 ms p95. Technology (15 rows) measured 0.088 ms median and 0.214 ms p95. These are development data sizes. No schema change was needed for the editorial work.

- Regenerated API types. 185 tests passed with PostgreSQL, Temporal and Instagram loopback enabled. Lint, format, type and production build checks passed.
- Ran scheduling and offline-account browser tests in each niche with simulated destinations. Opened all six live previews and editors. No external account writes. No analytics.
- Exported all automatic drafts for local inspection under the stored attribution, then restored personal review, unset audio clearance and restored draft review. No published or scheduled jobs. Earlier experimental projects were archived and original projects preserved.
- Six 1080 × 1920 exports with audible AAC passed checksum, full decode and browser playback. Verified the two local reports at 390 and 1280 pixels. CSV files include source times, opening votes and checksums.
- Both project boundaries, six revisions, job lists and 24 media requests were checked from the other niche. No cross-niche reads succeeded in these tests.
- Independent engineering review covered workflow concurrency, resource use, speech repairs, user approval and fallback behavior. Separate reviewers assessed output. Recheck with unseen footage before using the results to inform automated publishing.
