# Studio controls and editorial quality

Aim for three distinct clips that a creator can publish with minimal correction. Use [Kixy's public workflow](https://kixy.ai/tools/youtube-shorts-clipper) for the link, upload, automatic cuts, framing and caption baseline. Use the [paired review protocol](editorial-quality.md) to compare quality when matching exports become available.

See the [five-milestone trial](clipping-milestones.md) for the current Studio preset, gameplay layouts, local model comparison and rerun instructions.

## Interface decisions

- **Create clips and Projects.** Lead with the source. Keep duration, count and aspect ratio visible. Put secondary options in Clip settings and keep both views in sync. Keep destructive actions separate from navigation.
- **Explore and Saved.** Keep search and filters with their results. Preview and Get clips use the selected source. Menus and dialogs return focus to the control that opened them.
- **Review and Editor.** The suggestions come first. Expand the original and settings together or open the explanation for one clip. The [shadcn accordion](https://ui.shadcn.com/docs/components/radix/accordion) follows the [WAI keyboard pattern](https://www.w3.org/WAI/ARIA/apg/patterns/accordion/). Enter and Space operate the focused heading. The player, timeline and canvas remain specialized controls.
- **Templates, Queue, Models and Settings.** Show the style before making it the default, distinguish loading from empty results, and explain failures near the action. Use [shadcn fields](https://ui.shadcn.com/docs/components/radix/field) and [actionable error messages](https://design-system.service.gov.uk/components/error-message/). Offer retry when repeating the action can help.

## Engine plan and delivered behavior

Changes apply to new runs. Use `make models` to install local weights on a new Apple Silicon machine. No model request needs a remote footage upload.

| Priority | Delivered | What to check next |
| --- | --- | --- |
| P0 · Story selection | Rank complete replies and turns, suppress overlapping or similar passages and show a reason for each pick. Keep the ending when trying another recorded opening. | Blind review the first three cuts per source. Count incomplete or repeated stories as failures. |
| P0 · Visual context | Studio prefers Qwen3-VL 2B when installed with `make studio-vision`. Otherwise **Analyze scenes locally** runs [SmolVLM 500M](https://huggingface.co/mlx-community/SmolVLM-500M-Instruct-4bit) with [MLX VLM](https://github.com/Blaizzy/mlx-vlm). It describes three frames around each shortlisted peak and caches the result. This slower step is opt-in. | Check the description against the frames. Sparse sampling can miss brief actions and infer an incorrect scene. Compare visual queries with the switch on and off. |
| P0 · Hindi and Hinglish | **Hindi · Enhanced** uses [Qwen3 ASR](https://huggingface.co/Qwen/Qwen3-ASR-1.7B), longer context up to 28 seconds, pause-aware boundaries and spelling hints. Use heard=preferred for explicit corrections. Caption language is separate. | Use corrected transcripts for a blinded [evaluation of recognition errors in Indic languages](https://arxiv.org/abs/2203.16601). Count names, meaning changes and missed English phrases separately. |
| P0 · Active speaker | **Follow the speaker** on eligible vertical interviews combines synchronized audio and face crops with [Light-ASD](https://github.com/Junhua-Liao/Light-ASD). Installation checks the local ONNX conversion against the upstream network. Mouth motion and wider layouts remain fallbacks. | Label speaker changes, interruptions and offscreen speech. Measure missed changes, wrong crops and unnecessary switches per minute. |
| P1 · Opening comparison | Compare the first three seconds of the original and up to two eligible alternatives using speech, motion and context. Review shows the recommendation. The creator controls the trim. | Track whether reviewers prefer the recommendation. The rule does not predict retention or run an audience experiment. |
| P1 · Motion captions | Templates previews six styles, including single-word Spotlight and three-word Newsroom. Editor and export support emphasis, pop, pulse and reveal. | Follow [W3C caption guidance](https://www.w3.org/WAI/media/av/captions/). Check timing, meaning, contrast and placement on faces and mixed-script text. Word timing can be estimated. |
| P1 · Published outcomes | Read-only YouTube channel connection, verified video links, daily refresh and limited adjustments for future opening categories. | Verify against a consenting channel's reports. Watch for differences in topic, length and audience before attributing a change to the opening. |

## Connect a channel

1. Enable YouTube Data API v3 and YouTube Analytics API in Google Cloud. Download a [Desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app) JSON file. The public search key cannot read owner analytics.
2. In **Settings → YouTube Analytics**, select that file, connect and approve read-only access. The refresh credential stays in macOS Keychain.
3. Link a published video to its draft only when it uses the same opening. The app checks channel ownership. There is no automatic upload in this flow.
4. The [Analytics report](https://developers.google.com/youtube/analytics/reference/reports/query) supplies views and [average percentage viewed](https://developers.google.com/youtube/analytics/metrics#averageViewPercentage) for the previous 28 days. Refresh runs while the API is running. This measures whole-video viewing, without a second-by-second drop-off curve.
5. Ignore public counters, deleted projects, the current recording, samples under 100 views and readings older than 48 hours. Cap percentage viewed at 100 for ranking. Average repeats by recording. Require at least three distinct recordings on each side and limit the adjustment to four points in either direction. Disconnect clears local links and metrics.

## Verification on the M3 Pro

These are single-machine observations. Model setup time is excluded.

| Check | Result |
| --- | --- |
| Cached 595.19 s interview, Temporal worker, scene analysis and speaker detection enabled | Three portrait suggestions and previews in 63.11 s. Light-ASD ran on all three. One clip changed speakers. No labeled accuracy measurement. |
| Two uncached scene descriptions including startup | 23.78 s, 1,292 MiB peak process memory. |
| Portrait export from the second suggestion | 19.96 s, 1080 × 1920, AAC audio, 5.41 s to completion. FFmpeg decoded the full file without error. |
| 56.02 s Hindi and English sample, fresh ASR | 31 cues in 16.57 s. Some phrases improved, including फोन आया. Another phrase became less accurate. No corpus-wide accuracy claim. |
| Rollback-only PostgreSQL benchmark, 10,000 drafts | p95 in ms for feedback 0.759, linked uploads 0.773, project 0.419, queue 0.398 and write 0.351. Local query timings exclude Google network calls. |
| Browser and database | Checked ten pages and the expanded settings panel at 1380 and 390 px. Tested authorization and refresh behavior with simulated YouTube responses and a real isolated PostgreSQL test. Live owner analytics remain unverified. |
