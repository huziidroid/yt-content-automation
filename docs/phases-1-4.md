# Local video studio · Phases 1–4

**Status** — Original delivery plan. A local development build is running. See [measured results and open issues](release-checks.md), [Temporal and PostgreSQL](decisions/0001-temporal-and-postgresql.md) and the [Phase 5 plan](phase-5.md).

## Release goal

Turn an existing recording into a short that someone can understand without watching the original. The user picks the source, judges the suggested moments and approves the export. The first release ends with a file on the Mac.

| Starting point | Journey |
| --- | --- |
| I have footage | **Clip → Import → Find moments → Review → Edit → Export** |
| I need ideas | **Explore → Get clips → Review** |
| I already know the moment | **My Projects → Open source → Mark in and out → Edit → Export** |
| I left a job running | **Queue → Open project → Review results or fix a failed step** |

All decoding, analysis, transcription, ranking, previews and rendering run on the M3 Pro. After models are installed, local import through export must work with networking disabled. Fresh Explore results use an online metadata service. The studio never sends local media for inference in these phases. It has no dependency on a Kixy subscription or account.

## Interface

Use a persistent left sidebar, a project switcher and a compact queue indicator. Make **Clip** the home screen. Put **Explore**, **My Projects**, **Saved** and **Queue** close by, with **Models** and **Settings** below. Open Review and Editor inside a project. Reveal features as they become usable.

| Screen | Main interaction |
| --- | --- |
| Clip | Drop a file or select one. Add link entry with Explore. Choose content type, language, target length and layout. Show recent projects and one fresh discovery pick when available. |
| Review | Play a draft, see why it was chosen, read the source time range and watch the surrounding context. Compare, keep, reject, adjust or mark your own range. |
| Explore and Saved | Browse cards, filter by topic or creator, inspect the source, save it and see whether it has already been used. |
| Editor | Transcript on the left, accurate preview in the center, crop, caption and sound controls on the right, synchronized timeline below. |
| Queue and Models | Show waiting, active, completed, cancelled and failed work. Explain the next action for missing models, offline services or low disk space. |

Use near-black `#08090D`, graphite `#131620`, violet `#8B5CF6` for selected controls and cyan `#22D3EE` for active processing. Keep glows outside the picture. Give status a text label, provide visible keyboard focus and support reduced motion. Include empty, loading, offline, error and recovery states in the first UI pass.

## Monorepo and runtime

Follow AgentSpaces' module boundaries. Build one Python application with two native macOS processes and a local browser UI. Keep existing experiments in place. The tree below is the proposed application layout.

```text
yt-content-automation/
├── AGENTS.md · Makefile
├── backend/
│   ├── pyproject.toml · uv.lock
│   ├── app/
│   │   ├── entrypoints/{api,worker}/main.py
│   │   ├── core/                         # config, database, logging, Temporal client
│   │   ├── shared/{schemas,models}/      # shared primitives only
│   │   └── modules/
│   │       ├── projects/  assets/  media/  jobs/  runtime/  settings/
│   │       ├── transcription/  analysis/  clipping/  captions/  reframing/
│   │       ├── explore/
│   │       └── editor/  templates/  rendering/
│   ├── migrations/
│   └── tests/
├── clients/web/
│   ├── apps/studio/src/app/{app-shell,config,routes}/
│   └── packages/{components,ui,core,api,types,utils}/
├── infra/{postgres,temporal}/
├── tests/{architecture,contracts,fixtures,e2e,benchmarks}/
└── docs/{architecture,decisions,engineering,product}/
```

**Backend.** Use Python 3.12, uv, FastAPI, Pydantic, SQLAlchemy, Psycopg and Alembic. A module owns its tables, migrations, services, routes and tests. Other modules call its public interface. Add workflow and activity files only where needed.

```text
modules/clipping/
├── api/v1/{router.py,endpoints/}
├── schemas/       models/       repositories/
├── services/      public.py
└── workflows.py   activities.py
```

**Web.** Use pnpm, Nx, React, TypeScript and Vite. React Router owns navigation. Feature views in `components` combine reusable controls from `ui` with hooks from `core`. TanStack Query manages server state, Zustand manages transient editing state, and `api` handles HTTP with OpenAPI types. Use styled-components, Lucide and Motion. Check package and module boundaries in CI.

**Processing.** The API accepts commands at `/api/v1`. Save job intent and a pending workflow start in one PostgreSQL transaction. A dispatcher delivers the start to Temporal with a stable job ID. The worker executes activities and records validated results. The UI receives progress through server-sent events and reloads a snapshot after reconnecting.

| Owner | Durable data |
| --- | --- |
| PostgreSQL · `studio` | Projects, source permissions and attribution, asset fingerprints, analysis records, candidates, job status, saved items, revisions and export manifests |
| PostgreSQL · `temporal` and `temporal_visibility` | Temporal history, execution and search, managed with Temporal's schema tools and separate credentials |
| Local media directory outside the repository | Originals, proxies, model weights, analysis artifacts, previews, scratch files and exports. Workflow history carries IDs and references. |

Bind services to loopback. Keep the API and worker native for Apple hardware access. Start with one PostgreSQL instance and self-hosted Temporal. Use a single shared slot for heavy inference and rendering across queues on the 18 GB machine. Allow light work and UI requests to continue. Measure idle and peak memory, swap, disk and API latency before increasing concurrency.

## Phase 1 · Studio Foundation

**Milestone** — Import one interview, see progress, play the source, restart the app and reopen the project with its thumbnail and job history intact.

| Work package | Deliverable |
| --- | --- |
| WP-001 · Workspace | Set up the monorepo, dependency locks, local setup and start commands, formatting, linting, tests and dependency checks. Keep media, credentials and local runtime data out of source control. |
| WP-002 · API and data | Add migrations, service health, project CRUD, asset and job identities, input validation, structured errors, request IDs and the typed API contract. |
| WP-003 · Web shell | Build the six client packages, navigation, design tokens, accessible controls, player frame and reusable status components. |
| WP-004 · Workspace screens | Create, rename, reopen and archive projects. Configure storage, model location and export defaults. Show queue state and local service health. |
| WP-005 · Media | Stream imports to managed storage, fingerprint sources, detect duplicates, record rights and attribution, probe streams with ffprobe, create thumbnails and conditional playback proxies. Preserve original timestamps and map proxy time back to source time. |
| WP-006 · Reliable processing | Implement the dispatcher, Temporal workflows, progress events, retries, cancellation, artifact validation, interrupted job recovery and backup/restore procedure. Wire the first import to this path. |
| WP-007 · Local runtime | Register installed model versions, languages, disk and memory requirements. Add preflight checks, explicit model setup, resource limits, cache cleanup and native FFmpeg capability checks. |

Build WP-005 and WP-006 together. Start with a real import that runs through Temporal. Defer additional screens until that path works.

**Recovery rules.** Use deterministic workflows and perform I/O in activities. Retry transient failures with bounded backoff. Report missing files, models and storage problems with a remedy. Heartbeat long tasks and checkpoint completed segments. Reuse verified results on retry. Restart an interrupted single encode from its beginning. Stop child processes on cancellation and block late writes from a cancelled attempt. Jobs wait while the Mac is off.

**Pass when** an offline Temporal server can recover a queued import exactly once at the product level, repeated requests produce one visible result, and a killed worker reuses verified segments. Test cancellation, corrupt media, disk exhaustion, backup restore and UI reconnection. Repeat recovery tests with actual transcription in Phase 2 and final rendering in Phase 4.

## Phase 2 · Clipping Engine

**Milestone** — Give the studio an untrimmed recording and get up to three distinct, playable suggestions. Each has source timestamps, a short editorial reason and a way to inspect the original context.

1. **WP-008 · Analyze.** Extract a time-aligned audio track for analysis. Benchmark a local Whisper model on Apple silicon for English and Hindi, including code-switching. Capture word times, pauses and confidence where available. Detect scene changes, motion, faces and audio peaks. Cache analysis by source fingerprint, model version and settings so changes to crop or caption style are cheap. Validate Urdu and Punjabi separately before advertising support.
2. **WP-009 · Select.** Build candidate windows around a complete thought or action. Expand boundaries to include the setup, reaction and payoff. Score hook, context, payoff, pacing, audibility and visual clarity. Penalize cut-off words, ambiguous openings and near-duplicates. Start with transparent rules and compare a small local language model on the same recordings. Keep the simpler method if it wins on quality and review time.
3. **WP-010 · Preview and review.** Generate low-resolution previews from a shared edit description. Start with a 9:16 canvas, track the active subject and offer fit or 4:5 when the crop loses context. Preserve original audio. Offer optional synchronized subtitles. Show a reason for each suggestion, flag uncertainty and record keep, rejection and adjustment decisions. Allow fewer results and a manual selection path when confidence is low.

**Build order within the engine.** Start with interviews and podcasts. Add comedy by preserving the setup and reaction. For demonstrations, align the explanation with visible action. For sports, use motion and scene cues to retain the decisive event even without speech. A high source view count never substitutes for a coherent cut.

**Pass when** a reviewer can find a self-contained draft for each interview pilot, verify the meaning against the source and correct boundaries. Separately test the demonstration and race for framing. Flag an unsafe crop and offer a usable wide view. Ensure that changing a layout reuses existing analysis and that silent or weak footage does not force three drafts.

## Phase 3 · Explore

**Milestone** — Discover a popular video, save it, return to it and start a clipping project from approved footage without losing the original link, creator or attribution.

**WP-011 · Discovery and handoff**

1. Start with [YouTube popular charts](https://developers.google.com/youtube/v3/docs/videos/list), search, pasted YouTube links and saved creators. Add region, topic, duration, recency and language controls where supported. Provide a trusted-creators-only filter to reduce irrelevant matches.
2. Show thumbnail, title, creator, duration, publication date, available view count and last refresh. Aim for hourly refresh while active within quota. Handle stale data, offline use, quota exhaustion and unavailable items. Apply provider retention and refresh rules. Only display views per hour when supplied and permitted by the data source. Follow [YouTube developer guidance](https://developers.google.com/youtube/terms/developer-policies-guide).
3. Save a reference, mark it as used, or open a linked project. Deduplicate by platform ID and match imported files by fingerprint. Let the user attach their own or licensed recording and confirm the source and credit details. A pasted link alone does not authorize a download.
4. Send the selected source through the same import and clipping workflow as a local upload. If discovery is unavailable, local projects continue to work.

**Pass when** a saved channel can be found again, a duplicate source points to the existing project, attached footage reaches Review with attribution intact and offline users can still import a recording. Test missing metadata and stale results. Verify that local filenames, footage and transcripts stay out of discovery requests.

## Phase 4 · Lightweight Video Editor

**Milestone** — Correct a suggestion or mark a clip manually, preview the exact revision and export a playable file with its original sound.

| Work package | Deliverable |
| --- | --- |
| WP-012 · Edit | Trim using transcript selections or timeline handles, scrub and step frames, inspect surrounding footage, adjust framing and subject position, correct subtitle text and timing, set gain or mute. Add undo, redo, autosave, named versions and reusable layout and caption presets. |
| WP-013 · Render | Resolve the approved revision against the original. Use the same source intervals, crop, captions and audio settings for preview and export. Offer H.264 MP4 at 1080 × 1920 for 9:16, a 4:5 option, AAC for sources with audio and optional SRT or burned-in captions. Default to a clean picture. Validate a temporary file before publishing it and recording the export. |
| WP-014 · Release checks | Run the pilot comparison, offline end-to-end test, recovery and cancellation tests, accessibility checks and M3 Pro benchmarks. Compare VideoToolbox and software encoding for quality, speed and memory. Document installation, upgrades, backups and recovery. |

Store immutable source references, rational time values, framing keyframes, caption cues and audio choices in each revision. A queued export always uses the chosen revision even if the user keeps editing. Retrying the same export reuses its validated result. A deliberate new revision gets its own file.

**Pass when** the preview and export agree on the first and last frames within one output frame, sound stays synchronized, the file decodes fully and subtitles match the chosen mode. Test landscape, portrait, variable-frame-rate and silent inputs. Cancel a render and verify that no partial file appears as finished. Complete a full local run with the network disabled.

## Release scorecard

Use Kixy as the comparison baseline. Use the [M3 Pro clean-cut timings](file:///Users/huzaifa/Movies/YouTube%20Pilot%20-%20M3%20Pro/Clean%20cuts/Timings.csv) as render-only baselines. For selection, supply the longest available original recording and keep the manual cut hidden until review. If only a short excerpt exists, label the result as a boundary or framing test. It cannot establish discovery quality on a full recording.

| Reference cut | Length | Prior render | Editorial check |
| --- | ---: | ---: | --- |
| Mera Dance Dekh Lo | 25.1 s | 1.40 s | Hindi rejection, audition and callback stay together. |
| Let Them Guess | 20.8 s | 1.92 s | The storytelling advice makes sense without the interviewer. |
| One More Spin | 32.8 s | 1.56 s | The explanation and physical demonstration line up. |
| Red or Black? | 15.3 s | 1.82 s | Both cars and the outcome remain visible. |

**Proposed pilot targets** — At least one of the top three drafts is usable with minor trims, caption or crop adjustments on three of four full sources, including both speech examples. Manual reselection counts as a miss. Use Kixy as the product baseline. Compare its public examples and features first. Reserve same-input review time and quality claims for matching Kixy exports. Record misses and time spent on rejected drafts. Four pilots guide iteration. Repeat with unseen recordings before making broader claims.

Track time to first preview, total processing time by stage, peak memory, swap, disk growth, caption corrections, framing errors and recovery outcomes. Separate setup and model loading from warm runs. If clips are later published, compare [stayed to watch and average percentage viewed](https://support.google.com/youtube/answer/12220281?hl=en) across similar Shorts. Treat audience response as a separate evaluation.

## Delivery order and scope boundary

**First working build** — WP-001 through WP-003, then a minimal project screen and WP-005/006 import workflow. Finish WP-004 and WP-007 around that working path. Use the interview pilots to tune WP-008 through WP-010 before broadening discovery. WP-011 depends on project and asset identity. WP-012 and WP-013 share the edit description introduced in WP-010. Start collecting WP-014 measurements in Phase 1.

**Phase 5 · WP-015** — Add a `providers` module for external models, starting with a capability and access review for Seedance, Gemini and the other desired models. Store credentials in macOS Keychain. Require explicit selection, disclose the data sent and cost estimate, set spending limits and reconcile ambiguous paid operations before retrying. Keep local processing the default. No automatic cloud fallback.

**Later** — Automation Studio can schedule saved workflows and queue drafts for review. Cinematic video and Animation Studio can reuse projects, assets, jobs and the editor for generated shots and recurring characters such as Furri and Peepu. AI Wizard stays on hold. Multitrack production and automatic publishing are outside the first release.
