# Niche workspaces

Open [Reel Studio](http://127.0.0.1:4310) and name the audience you create for. Choose a category or use **Custom**. Topics, intended audience, spoken language, editorial goal and local model instructions are optional. You can make clips before connecting an account.

## Six phases

1. **Ownership and migration.** Migration `a017_niches` requires idle jobs and an ordinary PostgreSQL role. It leaves existing projects and recordings in a reserved inbox and existing publishing profiles unassigned. Keep the pre-upgrade backup. A downgrade after creating workspaces requires restoring the backup because an automatic merge could expose content.
2. **Setup and switching.** The sidebar shows the current niche. Switch there to start a separate audience. A tab keeps its own selection. Switching reloads the document and discards the old query cache, editor state, player and event stream. Save edits before switching. In **Settings → Niche**, update the profile, reset local learning or archive. Only empty archived niches can be deleted.
3. **Library and media.** Open **Review inbox** in the intended niche. Select projects and accounts explicitly. Items sharing a recording or source move together, including items in Trash. The optional remaining library selection includes standalone saved sources, creators, templates and defaults. Assignment is permanent. Conflicting assignments roll back as a unit. Do this before adding new copies of old sources.
4. **Accounts and durable workflows.** A niche can connect one YouTube channel and one Instagram professional profile. Each platform identity has at most one owner. A schedule stays with that account. Pending uploads block disconnection and pending work blocks archiving. The worker resolves the owner from the persisted job and checks the approved account before sending. It never chooses a replacement. Migrated upload receipts are shown only with the matching connected account. See [Automation Studio](automation-studio.md).
5. **Local editorial behavior.** Clip jobs carry the profile version, instructions, creator style and a snapshot of review preferences. Selection combines normal story scoring with a bounded topic and goal adjustment. A specific moment search takes precedence. For general search the optional multilingual model gives the niche a small share of relevance while preserving coverage of the recording. Gameplay and demonstration layouts favor keeping the action visible. Category changes and resets start a new learning period. Skip kept moments remains a separate deduplication option. Older clips keep their original settings. See [local ranking](niche-ranker.md) for creator decisions and [automatic feedback](local-feedback.md) for how watch data settles close calls.
6. **Verification and recovery.** Test the real migrations and the browser flows on a disposable database before release. Use a separate Temporal queue and media directory. Never let a rehearsal worker service a live queue. Startup checks on both API and worker verify active PostgreSQL row security on every registered table.

## Boundary

This is a single-owner application on one Mac. The owner can deliberately switch niches, review the inbox, or restore archived niches. This provides separation within the studio. It provides no separate user logins or protection from someone with access to the Mac, its database or the owner's browser.

Requests carry a workspace identifier. Playback and events include it in the URL. PostgreSQL enforces row security for scoped transactions. Composite foreign keys reject cross-workspace links, including background work. Scoped transactions hold a shared lock on the active niche until they finish. Workspace changes take an exclusive row lock. The dispatcher, migration inbox and directory use explicit administrative access.

Projects, saved sources, creator voices, templates, decisions, drafts, schedules, provider operations and jobs are scoped. Byte-identical originals can reuse physical storage, with separate access records. Analysis caches use separate directories. Local models, installed tools, public discovery credentials, the worker, external provider credentials and the device spending cap and total are shared. Public Explore counters are separate from private channel analytics.

## Verification on Apple M3 Pro with 18 GiB memory

The rehearsal used a local PostgreSQL copy containing nine projects in six linked groups, 27 drafts, 36 jobs and two connections. Distributing all groups and accounts across two disposable niches emptied the rehearsal inbox. The live migration left every item unassigned. No publishing or new platform authorizations took place.

- The database tests cover simultaneous account claims, a competing archive and job submission, pooled connections, cross-niche mutations, media, review history, retry snapshots, pending uploads and sign-in choices. Run `make types` and `STUDIO_TEST_POSTGRES=1 STUDIO_TEST_TEMPORAL=1 STUDIO_TEST_INSTAGRAM_LOOPBACK=1 make check`. The final run passed 174 tests and the web build.
- The Chrome run passed 17 tests across creation, editing, Explore, switching, publishing controls and the queue. Two optional browser tests were skipped for live public discovery and the installed certificate redirect. Separate backend loopback tests ran. Publishing was simulated. Browser fixtures use `STUDIO_WEB_URL`, `STUDIO_TEST_NICHE` and `STUDIO_POST_PROJECT` for a disposable environment. The two-tab scenario expects a Technology niche at port 4317.
- Three independent reviews covered database and workflow safety, local editorial behavior, and browser state. Fixes included transaction locking, account history filtering, per-tab selection, pinned review history, better Hindi token boundaries and an optional semantic preference. A worker shutdown race during an initial edit test triggered a Temporal retry. The repeat passed without worker errors. The legacy SQL benchmark needed column defaults copied into its temporary tables. It passed after that correction.

### Database and workflow timings

The rollback-only [workspace queue benchmark](../tests/benchmarks/workspace_queue.py) inserted 15,000 jobs for 600 projects across 12 niches. Each query ran 50 times after plan inspection on a warm connection. The initial queue plan scanned job history sequentially and measured 6.10 ms median. The final plan used the niche index for history, the active job index and a scan of the small projects table. The median was 2.71 ms and p95 was 3.30 ms. Latest-event lookup used the niche and update-time index at 0.55 ms median and 1.08 ms p95. These exclude HTTP and browser rendering.

An isolated Temporal worker processed the same 90-second local gameplay excerpt in two niches using independent cold analysis directories, local H.264 video at 960 pixels wide, no audio, no generative review and one requested 20-second clip. Imports took 1.02 and 0.96 seconds. Clip workflows took 5.33 and 5.34 seconds. Both produced playable previews. Each owner received HTTP 206 for a range request and the opposite niche received 404. These numbers exclude transcription and full model review.

### Local selection timings

The [ranking benchmark](../tests/benchmarks/niches.py) reads cached signals and transcripts. It runs balanced selection with multilingual embeddings, three requested 60-second clips and no generative review or rendering. Each cell is the median of three passes in milliseconds. The baseline ran first. Filesystem caches were left in place. All 45 passes completed.

| Recording | Input length | Baseline | Gaming | Technology |
| --- | ---: | ---: | ---: | ---: |
| Podcast | 30m 15s | 2,863 | 2,672 | 2,643 |
| Auto genre | 10m 28s | 1,945 | 2,063 | 1,998 |
| Gameplay | 15m 00s | 2,694 | 2,710 | 2,877 |
| Gameplay | 11m 24s | 2,456 | 2,503 | 2,486 |
| Gameplay | 10m 56s | 2,431 | 2,591 | 2,972 |

For the podcast, Gaming selected the opening at 51 seconds first and Technology selected the moment at 523 seconds. The 628-second input retained the same three selections across both niches. These trials measure ranking behavior and cost. They establish no audience engagement or comparative quality claim.

