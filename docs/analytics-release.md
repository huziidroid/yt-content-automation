# Analytics Studio verification

Local build checked on 27 December 2026. See the [six-phase plan](analytics-plan.md) for design goals and [Automation Studio](automation-studio.md) for publishing setup.

## Using reports

Select the intended niche, then open **Settings → Connectors → Analytics access**. Grants are separate from upload credentials. Google needs YouTube Data API v3, YouTube Analytics API and the two read-only scopes in the existing desktop client. Meta uses Unified Login with Instagram basic and Insights access. Its existing configuration includes publishing and required messaging permissions. Reporting never calls message endpoints. Account secrets stay in macOS Keychain.

A confirmed Studio delivery records the reviewed revision, destination binding, export checksum, packaging and available editorial details. Scheduled or uncertain uploads do not start reporting. Use **Automations → View performance** for a specific upload. **Analytics → Overview** shows up to eight recent publications per account in the active niche. Use **YouTube** or **Instagram** for the full list and account refresh controls. Filter by content setting, time since publication or project name. Select a reported YouTube retention point to seek in the local export when available. Public counters and time-bounded Analytics results are labeled separately. Instagram measurements are snapshots of lifetime metrics. Missing values stay absent.

**Same clip on both platforms** requires the same project, revision and export checksum. Titles and captions may differ. The overview selects the latest successful upload per account for each matching export, ten matches per page, even if the original has fallen off the recent list. Each side retains its own dates, units and access checks. There is no pooled total or automatic winner.

**Charts** compare up to eight clips with a reported value for the selected metric on the current page. The picker appears when more than one measurement is available on at least two clips. Select a bar or expand the values list to open a report. YouTube shows daily views and retention when supplied. Instagram shows lifetime views at each available check up to the selected snapshot. Time between checks varies. The Recharts bundle loads on demand. Public counters stay separate.

Reports refresh after delivery and around 24, 48 and 72 hours, 7 days and 28 days, then every 25 days while eligible. The Mac and worker must be running. A late check uses the time actually observed. The worker processes one publication per activity with account-level coalescing, paced requests and jittered backoff. A manual refresh has a two-minute cooldown. Reads hide observations after 30 days. Worker maintenance removes expired rows. Pausing hides measurements. Clearing locally invalidates outstanding work and removes access and observations, leaving the local delivery receipt and online post. Use provider controls for remote withdrawal. Revoking shared provider access can affect publishing.

**Clip preferences** lets you choose a niche or account, content setting and preference. In **Get clips**, keep **Learning → Your reviews** on and choose that same destination and format. Auto is a distinct setting. Switching a rule off removes its influence on future rankings. Local votes require three distinct source recordings for a hook preference. Optional reasons record what worked or failed.

**Automatic feedback** uses comparable day-three reports from one eligible account to rank checked clips alongside Keep and Reject. Strong watch evidence can outweigh the local review model. Creator rules still take precedence. YouTube requires separate derived-use approval. See [controls, policy limits and benchmarks](local-feedback.md). No automatic publishing or verified engagement gain.

## Verification by phase

1. **Isolation.** PostgreSQL migration a018 adds forced row security, ownership history, composite references and generation-bound grants. The app refuses startup with an unsafe role. Tests exercised simultaneous owner claims, reconnection, pooled connections, foreign keys, wrong callbacks, late results, reset, archive and deletion. Browser tests included pinned tabs, a delayed response during a switch, back navigation and a foreign publication link. Opposite-niche reads returned 404. A trusted single operator can deliberately switch niches. These checks do not establish a multi-user access boundary against someone with control of this Mac or database.
2. **Attribution.** A replayed delivery produced one record per destination, preserving the original title and checksum across later changes. No test uploaded a video. Projects and history cleared earlier stayed empty.
3. **YouTube.** The authorized channel and video owner matched. Two user-selected public Shorts matched YouTube Studio's content table for views and comments. YouTube Analytics returned no daily rows yet. Public counts are stored in separate observation slots so a delayed report cannot replace an existing retention curve. Pacific reporting dates, missing rows and replays above 100% passed fixture tests. A live daily watch-time and retention comparison remains open.
4. **Instagram.** The authorized profile and Reel owner matched. Views, likes, saves, comments and shares agreed with native Insights. The adapter also received reach, viewers, skip rate and watch times. Sibling profiles, revoked permissions and missing media fields were tested offline.
5. **Product and feedback.** Studio shows the selected niche and account, per-clip native results, daily views where reported and explicit reversible preferences. Per-account rules apply only with the matching period and format. Production history received no comparison samples.
6. **Release.** Independent engineering reviews found and prompted fixes for account reassignment, wrong publication links, transient grant failures, stale reports, delayed work and replacement of retention by public counters. The disposable restore drill verified the absence of reporting credentials, runs and observations. Always run [the post-restore cleanup](../infra/after-restore.sql) before starting a restored installation. The browser rehearsal schema was removed.

## Performance and limitations

Apple M3 Pro, 11 logical cores, 18 GiB RAM, macOS 27.2.1, local Docker PostgreSQL 16.16. Synthetic database load used 12 niches, 24 accounts, 10,000 one-minute publications, 1 million observations and 12,000 runs, with half the publications in one niche. Measurements are individual rehearsals during development.

| Check | Result |
| --- | --- |
| Warm local API, 100 requests per route | Dashboard median 35.6 ms, p95 43.4 ms. Post median 7.8 ms, p95 8.9 ms. No HTTP failures. |
| Reopened SQL connections, 20 per route | Dashboard p95 47.9 ms and post 15.8 ms. OS and database caches remained warm. Process RSS ranged from 71.6 to 79.4 MB. |
| PostgreSQL plans | Latest observation index 1.52 ms, due index 0.49 ms, active run index 0.05 ms. Rollback-only purge of 250,000 scoped rows took 313 ms. |
| Temporal | One local fixture workflow reached the fetch in 55 ms and finished in 1.13 s including pacing. No dispatcher poll included. Live read-only rehearsals including fixture setup took 3.45 s for YouTube and 4.07 s for Instagram. |
| Concurrent rendering | 120 s 720p30 synthetic H.264 source with silent AAC. Same 11.35 s captioned 1080×1920 cut. Twelve alternating warm pairs plus warmup, median 1.189 s idle and 1.142 s during simulated refresh. One pair slowed by 12.5%. All 26 outputs validated byte-identical. No measured median slowdown or reliable speedup. |
| Local personalization | Signal extraction 2.01 s uncached. Rule lookup p95 3.14 ms enabled. Cached ranking p95 0.35 ms enabled and 0.30 ms off with fixed subtitles and embeddings disabled. |
| Independent blind check | Six synthetic transcript pairs, four preferences favored and two ties. Includes Hindi and Hinglish. These are deliberately small regression examples used in development, not held-out audience or footage results. |

The concurrent test used 128 publications, 12,800 prior observations, 100 ms simulated provider latency, one-second pacing and 18 successful refreshes. Live provider tests used temporary receipts with in-memory access to the approved accounts and real read-only worker calls. They exercised Temporal, storage and API reads separately from the live browser comparison. The actual upload-to-report handoff still needs the next normal Studio publication. No historical attribution was inferred. Independent full-footage trials with unseen recordings and matched-age reports remain future evaluation work. The worker currently issues per-video requests. Large-account batching and lazy retention fetching remain optimizations.

## Overview verification

The same M3 Pro and PostgreSQL setup above used a fresh synthetic schema with 12 niches, 24 accounts, 10,000 one-minute posts and 1 million observations. The busiest niche had 2,500 pairs. No footage was processed. All 360 measured reads succeeded. Database and OS caches remained warm.

| Local API | Warm median | Warm p95 | Reopened connection p95 |
| --- | ---: | ---: | ---: |
| Overview and first ten matches | 118.0 ms | 125.5 ms | 132.0 ms |
| One account’s posts | 44.4 ms | 49.0 ms | 65.6 ms |
| Clip report | 7.7 ms | 9.2 ms | 16.1 ms |

The first plan rejected 3,123,750 combinations while matching pairs. Grouping the latest upload per account by project, revision and checksum reduced warm overview p95 from 423.2 ms to 125.5 ms. The final matching query took 37.1 ms in EXPLAIN ANALYZE. The latest measurements used the observation index in 0.55 ms. Each route used 100 warm reads and 20 reopened connections.

Independent reviews prompted a second grant check when reading measurements, reliable chart selection, accessible text alternatives and pending-save handling. Browser tests exercised the publishing job link, different titles on identical exports, native reporting periods, chart and metric selection, account preferences, pausing and resuming across browser tabs, delayed responses, switching niches and mobile layout. Two-platform data came from disposable local receipts. The live niches each have one platform and no linked posts. No uploads were made.

## Reproduction

Run `make types` and `STUDIO_TEST_POSTGRES=1 STUDIO_TEST_TEMPORAL=1 STUDIO_TEST_INSTAGRAM_LOOPBACK=1 make check`. The checks include PostgreSQL isolation, Temporal, Ruff, TypeScript, formatting and the web build. Run `bash tests/benchmarks/restore.sh` with Docker. From backend, set `PYTHONPATH=.` and `STUDIO_TEST_POSTGRES=1` and run the scripts in [tests/benchmarks](../tests/benchmarks) using the local virtual environment. Use analytics.py, analytics_clipping.py and editorial_pairs.py. Pass `--reveal` only after scoring the pairs.

For browser tests run analytics_browser.py with a disposable STUDIO_DATA directory. From clients/web run `pnpm build`, then `STUDIO_API_TARGET=http://127.0.0.1:8317 pnpm exec vite preview --host 127.0.0.1 --port 4317 --strictPort`. In another shell there, run `STUDIO_WEB_URL=http://127.0.0.1:4317 pnpm exec playwright test analytics.spec.ts niches.spec.ts`. For the extended run, set STUDIO_TEST_NICHE to the disposable Gaming ID and include preferences.spec.ts, automations.spec.ts and clipping.spec.ts with `--grep-invert "Review platform metadata|Never switch|Installed certificate|Live YouTube|Source error"`. All 14 selected tests passed. Stop the rehearsal processes afterward.
