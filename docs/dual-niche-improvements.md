# Gaming and Technology release check

27 December 2026, Apple M3 Pro, 18 GB. This is a local engineering and editorial benchmark. Neither channel has eligible Studio publishing history in this installation. The real-media results measure the editor without personalization. The separate controlled trials measure whether personalization can change choices. Neither measures retention lift.

## Deferred gaps

All four items are on hold. Use the [automatic drafts](#every-final-automatic-draft) and [independent assessment](#independent-assessment) as the baseline when work resumes.

- [ ] **Gaming composition.** Embedded alerts, sponsor banners and busy game interfaces compete with the action. Only 3 of 12 reviewer votes rated the layout clean. Recheck framing and caption placement at phone size.
- [ ] **Story continuity and payoff.** F2 mixes separate events, G3 leaves the outcome unclear and S3 ends without a verdict. Retest whether each clip presents one complete story.
- [ ] **Review notices.** Seven of 12 drafts needed review (F2, F3, S1, S2, S3, T1 and T2). Investigate the underlying copy, factual and caption issues before changing warning thresholds.
- [ ] **Live analytics impact.** Neither niche had qualifying published history at the benchmark. Confirm [provider permissions](local-feedback.md#platform-scope), including YouTube derived-use approval, before using live reports for ranking. Once enough posts qualify, compare retention with and without watch feedback separately for each niche and account.

## How a new clip is chosen

1. More than one candidate length can compete for each scene. Reward concrete events and answers, penalize alerts, unresolved warnings and repetitive sound cues, and remove overlapping source intervals before presenting clips.
2. Respect creator rules and explicit prompt searches. Apply Keep and Reject preferences, then use the strongest consistent watch pattern for the selected audience. It can reverse the review model or move multiple choices. The two models use the same account, niche and reset period. [Selection rules and provider limits](local-feedback.md) describe the evidence and quality thresholds.
3. Use a single view for the main action unless there is a distinct reaction camera. Place animated captions farther down in vertical clips to clear the game interface. For technology, use short subject labels drawn from retained speech.
4. Check claims against the retained passage and inspect dates against nearby frames. A conflicting date produces a warning. The system never replaces the spoken date with an OCR guess. Review the generated cover together with the opening and ending. Quoted claims still depend on the transcription and on the speaker.
5. Prefer relevant frames near a named component, score or play. Sample before delayed damage callouts and penalize motionless screens. Ground the title, social caption and cover text in the same event. Keep uncertain posts in review.

## Controlled ranking benchmark

[Watch feedback rehearsal](../tests/benchmarks/local_feedback.py) used two eight-line scripts, each shuffled 40 ways under two opposite simulated audiences. Each scenario had 12 disposable reports. Run order alternated between ordinary and audience-aware ranking using the same cached signals. There were 120 output slots per row. The original episode, not a shuffled trial, is the independent unit. These are behavioral tests on two scripts.

| Niche and simulated preference | Set or order changed | Three-clip set changed | Matching openings before → after | Warm report lookup p95 | Ranking p50 before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gaming, question | 21/40 | 17/40 | 79 → 96 | 11.40 ms | 1.76 → 1.81 ms |
| Gaming, direct | 40/40 | 20/40 | 41 → 61 | 12.87 ms | 1.68 → 1.74 ms |
| Technology, question | 0/40 | 0/40 | 120 → 120 | 11.74 ms | 1.32 → 1.41 ms |
| Technology, direct | 17/40 | 17/40 | 0 → 17 | 6.03 ms | 1.32 → 1.33 ms |

The earlier version made zero Technology changes even when all evidence favored direct openings. The general editor assigns a large bonus for questions. A fixed nine-point correction now offsets some of that preference when history favors direct openings. The same script exposed the bias and measured the correction. An independent, larger holdout is still necessary. The worker conflict test also verifies that watch data can override a trained review preference, while a higher manual rule remains protected.

The 120-second 720p30 test pattern took 1.72 s for uncached signal extraction. The eight 1080 × 1920 renders of 11.35–12.60 s took 2.15–4.31 s each including validation. All correctly reported the silent synthetic audio. The ranking timings exclude transcription, embeddings, vision and rendering. OpenCV reported a backend target warning and completed. Other local processing was running.

[Review model rehearsal](../tests/benchmarks/niche_ranker.py) used 200 synthetic sources per niche. Warm retrieval and fit p50/p95 were 33.54/40.00 ms in Gaming and 30.12/38.49 ms in Technology. In 100 permutations per niche, 28 Gaming and 17 Technology choices moved closer to the simulated preference. None moved farther away. Review preferences are trained locally. The separate watch rule is fitted in memory. Platform reports never enter the creator model’s labels.

### PostgreSQL and queue

The Gaming review query took 17.42 ms in EXPLAIN ANALYZE using draft, editorial history, job and project indexes. The 12-receipt feedback query used publication_history and observation_recent and ran in 0.49 ms. The queue rehearsal created 7,500 jobs per niche, 100 projects each and ten active jobs each. After five warmups, 50 active-job lookups per niche used jobs_active. Median/p95 were 0.43/0.76 ms and 0.38/0.47 ms. These are indexed lookups, excluding Temporal dispatch and processing delays. The synthetic database and credentials were separated from live projects.

## Real footage

Reused the [four original public YouTube sources, settings and comparison samples](gaming-technology-workflow-benchmark.md#inputs-and-protocol). The earlier report records public view counts and the previous ten drafts. No fresh downloads or uploads. All jobs used Studio processing, automatic framing, up to three 60-second vertical drafts per source, source-language animated captions, and the selected niche’s saved settings. Original media and analysis caches were warm. One heavy processing slot was shared. Both live audiences had zero eligible paired review recordings and zero linked Studio posts.

During development I repeated whole-source jobs after code changes. No clip, title, thumbnail, transcript, rank, decision or in/out point was manually edited for scoring. All drafts from the last job for every source count. Repeated runs of the same source varied. The four inputs informed the improvements, so this is a regression benchmark. An older Surface download failure from the original import remains in history. One preview attempt encountered an import error during a live code change. Temporal retried it successfully.

| Source | Input | Job elapsed including contention | Drafts |
| --- | ---: | ---: | ---: |
| F · shroud Fortnite | 609.13 s at 1080p60 | 204.7 s | 3 |
| G · BellaFox challenge | 849.03 s at 1080p60 | 203.3 s | 3 |
| T · ThinkPad history | 600.92 s at 1080p24 | 247.3 s | 3 |
| S · Surface Laptop | 646.73 s at 1080p24 | 95.9 s | 3 |

An earlier complete four-source replay took 288.8 seconds with warm caches. After visual and story corrections, I ran additional passes. The final Surface job ran separately after a black ending was detected. The other jobs shared the queue. The times in the table include queue contention and overlap with other test jobs, so adding them does not measure throughput. All 12 final previews had unique hashes, no same-source interval overlaps and no skipped renders. Every preview decoded fully at 360 × 640 with AAC. Total duration was 479.79 s. The largest absolute audio/video track length difference was 41.0 ms. Track lengths do not establish lip sync.

### Every final automatic draft

Fast counts subtitle passages over the reading-speed threshold. Review includes both post notices and check warnings. 7 of 12 need review. All 12 remain undecided.

| ID | Automatic title | Source seconds | Duration | Fast | Review |
| --- | --- | ---: | ---: | ---: | --- |
| F1 | Did Fortnite players really have no mats in the fight? | 325.6–349.2 | 23.6 | 2 | No |
| F2 | Shotgun hits for 20 | 395.8–453.8 | 58.0 | 0 | Yes |
| F3 | Why am I going up? | 261.1–270.8 | 9.8 | 0 | Yes |
| G1 | Four Left · $5-per-kill Challenge | 684.3–705.6 | 21.3 | 0 | No |
| G2 | 25 Eliminations · $5-per-kill Challenge | 631.2–680.0 | 48.8 | 2 | No |
| G3 | “Your vehicle is smoking!” · $5-per-kill Challenge | 376.8–436.8 | 60.0 | 3 | No |
| S1 | How smooth was the DLSS test? | 540.7–577.6 | 36.9 | 1 | Yes |
| S2 | How readable is the display in sunlight? | 227.4–258.2 | 30.7 | 2 | Yes |
| S3 | How easy is it to set up AI agents? | 595.4–635.0 | 39.6 | 3 | Yes |
| T1 | Which computer parts could be replaced? | 273.1–327.0 | 53.9 | 9 | Yes |
| T2 | Why are laptops becoming harder to repair? | 211.9–272.9 | 61.0 | 2 | Yes |
| T3 | Soldered RAM, no easy swaps | 504.1–540.4 | 36.3 | 3 | No |

## Independent assessment

Two independent AI reviewers per group viewed unlabeled opening strips in opposite orders within each group. All 12 local drafts and all six [Kixy public examples](gaming-technology-workflow-benchmark.md#what-a-kixy-comparison-measures) used the same times (0.35, 1.5, 2.9 s) at 270 × 480. Each score counts yes votes. The Kixy presenter set is only a visual reference for Technology. Kixy's five-second samples use different recordings. The reviewers could recognize house styles. These votes cannot establish a retention win or relative performance on identical source material.

| Opening | Subject visible | Clear premise on mute | Subtitles clear of action | Clean composition |
| --- | ---: | ---: | ---: | ---: |
| Studio Gaming | 12/12 | 12/12 | 12/12 | 3/12 |
| Kixy Gaming | 6/6 | 2/6 | 0/6 | 5/6 |
| Studio Technology | 12/12 | 6/12 | 12/12 | 8/12 |
| Kixy presenter proxy | 6/6 | 0/6 | 4/6 | 6/6 |

The [previous review](gaming-technology-workflow-benchmark.md) gave zero clean-layout votes in both niches. The repeated panel is gone. Embedded alerts, sponsor banners and small text still hurt legibility. A zero for subtitles means none were legible and unobstructed at those sampled times. It says nothing about a platform’s subtitle features.

After recording the opening scores, both reviewers separately evaluated eight chronological frames per local draft, the intersecting transcript cues, title, social caption and thumbnail. They did not listen to the full soundtrack. Boundary cues can include a neighboring phrase. No Kixy story, copy or cover score is inferred from an opening.

| Local drafts | Resolved story | Accurate, specific title and caption | Clear, relevant cover |
| --- | ---: | ---: | ---: |
| Gaming, previous | 4/8 | 5/8 | 5/8 |
| Gaming, final | 8/12 | 11/12 | 8/12 |
| Technology, previous | 12/12 | 6/12 | 6/12 |
| Technology, final | 10/12 | 11/12 | 10/12 |

The scores below show yes votes out of two, in story, copy, cover order. The previous benchmark used different reviewers and four Gaming clips. The phone composition vote improved in both groups while Technology story resolution stayed below the original baseline. The updated Technology set recovered from 7/12 story votes during testing.

| Clip | Story | Copy | Cover |
| --- | ---: | ---: | ---: |
| F1 | 2 | 1 | 0 |
| F2 | 0 | 2 | 0 |
| F3 | 2 | 2 | 2 |
| G1 | 2 | 2 | 2 |
| G2 | 2 | 2 | 2 |
| G3 | 0 | 2 | 2 |
| S1 | 2 | 2 | 2 |
| S2 | 2 | 2 | 2 |
| S3 | 0 | 2 | 2 |
| T1 | 2 | 1 | 0 |
| T2 | 2 | 2 | 2 |
| T3 | 2 | 2 | 2 |

### What the reviewers found

Both Gaming reviewers preferred F3, where an unexpected ascent leads to a snag and a landing. G1 shows the warning, shot and four-to-three countdown. G2 verifies the 25-elimination milestone, although the count rises later. F2 still mixes a hit, a vehicle detour and a different damage call. Its new thumbnail is from the encounter instead of the loading screen, but it remains cluttered. G3 resolves the original transcript cutoff yet the outcome is still ambiguous. F1 generalizes one player’s shortage of building materials.

In Technology, reviewers liked the sunlight test and the repairability explanation. Both considered the text on the CPU and RAM thumbnail too small. The final Technology pass followed a regression to seven of twelve resolved-story votes. The editor now recognizes a verdict before a new test. An additional review found an 11.64 s black tail in the Surface source with continuing audio and an overlong final subtitle. Studio now caps eligible picture time before a sustained trailing blackout. The affected source was automatically regenerated and reassessed. The two reviewers had seen the earlier cut.

## Verification and limits

- Independent engineering reviews covered review history and legacy account settings, retries and revocation, repeated links, query scope, frame selection, caption positioning, contradictory copy and performance. A stale comparison cannot commit after the grant or scope changes. Disabling a creator rule affects future rankings. It does not rewrite a previously ranked shortlist.
- The controlled two-niche test trained opposing review models. Reversing every synthetic day-three report in one niche changed that niche’s selection. The other retained identical model weights and top choice. Separate cases reuse database connections concurrently, compare accounts within one niche and cover wrong-owner reads, resets, removals, disabled learning and conflicting account pins.
- Local publishing rehearsal used a synthetic six-second pattern. Each platform produced one local receipt with simulated network responses. No provider upload, new post, real feedback signal or change to a connected account was made.
- Ran type generation, backend and architecture tests with PostgreSQL, Temporal and Instagram loopback, formatting, lint, production build and 15 selected isolated browser cases. The app stayed local on the Mac. [Browser setup](analytics-release.md) and [feedback rules](local-feedback.md) describe the test environment and eligibility.
- The user running Studio can access local files. Workspace isolation covers the tested application and database paths. It does not protect against someone with full local disk or administrator access. No production retention or engagement claim is supported.

Both reviewers still marked S3 incomplete. Its copy accurately describes the setup in the middle, yet its opening continues a previous discussion and the reviewer reserves judgment. The latest full decode found no sustained black ending. Three dark intervals in T1 and T2 triggered the pixel threshold. Checking frames showed a large word, a side view of a laptop, and the Windows logo on a dark background.

### Final pass

- 301 backend and architecture tests passed. All 15 selected browser cases passed. Type generation, format, lint, production build and diff checks passed.
- Chrome played each of the 12 latest drafts, opened its Post tab, verified nonempty text, a 1080-pixel-wide thumbnail and no horizontal panel overflow at 390 pixels, then opened the editor. Zero uncaught page errors. The other niche could not open any of the four projects.
- Against the live local API with six concurrent readers, all 368 authorized media range reads succeeded. All 368 wrong-niche and 736 missing or conflicting media requests were denied. Eight wrong-niche project or transcript reads and eight missing or conflicting project requests were denied. All 27 job history checks returned no foreign events. The test included earlier project runs. No publication jobs were created.
- YouTube reports are connected for Gaming. Derived ranking is disabled pending verified permission. Instagram reports are connected for Technology. The installation has no qualifying live reports in either audience. The platform adapters were tested using simulated measurements in a disposable database. Production engagement improvement remains unmeasured.
