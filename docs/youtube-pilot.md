# Reel Studio · YouTube pilot and interaction review

Tested on an 18 GB M3 Pro, December 25, 2026. [Open the interview project on this Mac](http://127.0.0.1:4310/projects/1f63f48911e047ebba71becb6227a6bc).

## Fresh download and automatic clipping

In the [Kixy walkthrough](https://www.youtube.com/watch?v=6EJWMnV4b9E&t=18s) a URL leads to a settings dialog and ranked clips. A [second demo](https://www.youtube.com/watch?v=W6y7SNILoWY&t=15s) shows vertical previews and emphasized words. The local entry points now converge on one workflow. Live search and the embedded player use YouTube services. **Get clips** starts the download for an available permitted recording. There is no matching-file picker for YouTube. Saved start and end times from an earlier prototype are kept separately as bookmarks.

The [fresh interview project](http://127.0.0.1:4310/projects/5387371cfc30e18e675cf791499ca1f7) came from the public watch URL using the download worker. The first queue attempt failed with a verification response after 3.43 s. A retry downloaded 1280 × 720 AVC/AAC and prepared playback in 52.70 s. Fresh scene analysis, English transcription, topic ranking and ten previews took another 41.21 s. A separate initial download check used a different audio format and took 45.26 s. The clips use existing input audio.

All ten 360 × 640 previews had audio and matched their intervals within 120 ms. The top result for “writing comics for hire and Batman” opened with work for hire. Several other suggestions needed better boundaries. Local word highlights and two-person speaker switching are estimates. The full-resolution speaker crop was 16.083 s with 16.080 s audio. A blurred full-frame export was 20.988 s with 21.000 s audio. Both were 1080 × 1920 H.264/AAC.

The multilingual ranker uses a local MiniLM embedding of each passage and combines topic similarity with the editorial score. Hindi mode uses quantized Whisper Large v3 Turbo, beam search and audio normalization. A 56 s interview sample improved in script consistency but repeated and misheard words remain. Use the corrected SRT import before publishing. No reference transcript was available for a word error rate.

A separate live browser test imported the [CC0 flower file](https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4) over HTTPS, produced one clip and moved the test project to Trash. Derived assets stay on disk. The Explore click test stubs network and job responses. The live YouTube search and warm pilot use the network. A paid Kixy export was unavailable for identical-input comparison.

PostgreSQL benchmark on a temporary table of 10,000 jobs, 100 measurements per query. The 95th percentile was 0.351 ms for pending jobs, 0.444 ms for queue reads, 0.296 ms for latest event, 0.504 ms for project lookup and 0.313 ms for a rolled-back update. Query plans used indexes. The follow-up pipeline benchmark submitted 12 concurrent requests for one run and created a single job. Three previews from the storytelling pilot took 12.27 s, sampled worker-tree peak was 849 MiB, project API p95 was 8.91 ms, and swap did not grow. A running export cancelled cleanly and resubmitting the successful export returned its existing job.

## Product decisions and sources

- [YouTube videos.list](https://developers.google.com/youtube/v3/docs/videos/list) supplies chart and link details. [search.list](https://developers.google.com/youtube/v3/docs/search/list) supplies relevant search results. Filters operate on the returned page.
- [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies) require prior written approval for API clients downloading audiovisual material. Confirm platform and content permissions before use. No sign-in cookies, private sources, DRM bypass or automatic cloud fallback are supported.
- The [Google key guidance](https://docs.cloud.google.com/docs/authentication/api-keys-best-practices) informed the server-side key restriction and header-based access. The owner-only key file is outside the repository and media tree. Storage is a file, not macOS Keychain. Do not expose the single-user local services to a network. Replacing the key in Settings does not revoke a previous key in Google Cloud.
- [W3C menu behavior](https://www.w3.org/WAI/ARIA/apg/patterns/menu-button/) informed keyboard entry, focus and Escape handling. Project actions use a menu. Choices use labeled listboxes, including within dialogs. Connection errors and failed saves stay next to the action. Long operations have a status message, and upload and queue stages show real progress where available.
- [Premiere shortcuts](https://helpx.adobe.com/premiere/desktop/get-started/keyboard-shortcuts/default-keyboard-shortcuts.html) and [Descript playback](https://help.descript.com/descript-tour/playback-and-navigation) informed source-time transcript navigation, transport and in/out marks. The timeline shows caption intervals. It is not an audio waveform. Use **?** to see shortcuts, **I** and **O** for trim points, **Space** for playback, **←** and **→** for frames, and **⌘Z** for undo. Text fields and menus retain their keyboard behavior.

## Historical warm runs

The source was the existing 595.2 s [Greg Rucka interview](https://youtu.be/1EQ7PzTgEMY), credited in the pilot library to Spencer Fornaciari under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The export is an excerpt, reframed and captioned. Language was English, target length 20 seconds. The recording, picture analysis and Whisper transcript were already local. Each test generated fresh preview files and a new export. Timings include polling and browser overhead. A new recording must also be imported, analyzed and transcribed.

| Check | Result |
| --- | --- |
| Restricted API key | Verified the US chart, a Pakistan search, category filters, an Urdu query, channel search and two pasted URLs. One search took 1.27 s, then under 1 ms from the process cache. |
| Ten ranked clips | 10.77 s on one warm run. All ten previews fully decoded, H.264/AAC 360 × 640, durations 16.08–26.16 s. No pair overlapped by more than 2 s. |
| Download and inspect | 6.61 s on that run. 1080 × 1920 H.264 video, 20.921 s. AAC audio, 20.940 s. The worker also validates stream starts and fully decodes the export. |
| Temporal and PostgreSQL | Twelve concurrent requests with an identical key returned one job. Three warm 30 s target previews took 5.39 s. Worker and children peaked at 233.7 MiB sampled RSS. Projects API p95 was 8.96 ms across 19 calls. No observed swap increase. |
| Recovery | Cancelled a running export, which returned no result. Resubmitting a successful export returned the existing job. A unit test interrupts after preview nine and verifies only the remaining preview is rendered on retry. |
| PostgreSQL | Temporary 10,000-job table, 100 samples per operation. Queue p95 0.577 ms, pending starts 0.344 ms, latest event 0.340 ms, project lookup 0.639 ms, rolled-back update 0.327 ms. Plans used indexes. |

Run `make check` and `make benchmark` from the repository root. With the local pilot fixtures imported, run `backend/.venv/bin/python tests/benchmarks/pipeline.py` and then `cd clients/web && STUDIO_PILOT=1 pnpm test`. The live tests use YouTube quota, write drafts and revisions, and use the licensed pilot's project permissions. They exercise a real Chrome instance, including a 390 × 840 viewport. Use only on the pilot workspace.
