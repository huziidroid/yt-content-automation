# Reel Studio

A local browser workspace for discovering sources, finding highlights in existing recordings, editing and exporting Shorts and Reels. The first development build targets the M3 Pro. See [what works and the Kixy comparison](docs/release-checks.md), the [delivery plan](docs/phases-1-4.md) and the [Phase 5 provider plan](docs/phase-5.md).

[Six long-form milestones, M3 Pro measurements and Kixy comparison](docs/long-form-trials.md)

[Five clipping milestones, local setup, public YouTube sample and M3 Pro benchmarks](docs/clipping-milestones.md)

## Start the studio

Use Docker Desktop with Compose, Python 3.12 through uv, Node 24, pnpm 10, FFmpeg and ffprobe. The tested Mac has all prerequisites installed. Run from the repository root.

```sh
make setup
make dev
```

Setup installs locked dependencies and downloads verified Whisper Small, Large v3 Turbo, multilingual MiniLM and YuNet weights. On later launches run only `make dev`. This starts PostgreSQL and Temporal, applies migrations and runs the native API, worker and Vite. Open [Reel Studio](http://127.0.0.1:4310). Stop native processes with Control-C from the launching terminal. Use `make stop` to stop the two infrastructure services without deleting their volume. `make ui` starts the optional [Temporal console](http://127.0.0.1:18233).

The local [API reference](http://127.0.0.1:8310/docs) lists all commands. The development servers bind to loopback for one local user. Do not expose them to a network. The application is a development build with no multiuser access controls.

## Choose an audience

Create a [niche workspace](docs/niche-workspaces.md) before importing footage. Use **Settings → Niche → Review inbox** to assign existing projects and accounts. Each niche can have one YouTube channel and one Instagram professional profile. Use the sidebar to switch or create a niche.

## Try a project

1. Paste a public video URL on **Create clips** and choose **Get clips**. Alternatively select **Upload video** or drop a recording. **Clip settings** is optional. Uploads support MP4, MOV, WebM, MKV, AVI, OGV and M4V.
2. Watch **Settings → Queue** for download, import, analysis and previews. Review up to ten suggestions, check the transcript and use **Watch in context**. Scores are estimates of editorial fit. You can change settings and regenerate without downloading again.
3. **Edit clip** opens the transcript, canvas, crop, captions, audio and trim controls. Use **Trim manually** to bypass the suggestions. **Import SRT** accepts UTF-8 subtitles timed to the source recording. Save a named revision for durable history. Unsaved changes are local to the browser profile.
4. Choose **Export**. Download MP4 and optional SRT from **Queue** or the project's export history. For publishing, choose **Upload** from a saved clip or its **Post** panel. See [Automation Studio](docs/automation-studio.md) for account setup, scheduling and delivery checks.
5. **Explore** browses Internet Archive metadata without a key. Connect YouTube in [Settings → Connectors](http://127.0.0.1:4310/settings/connectors) with a YouTube Data API v3 restricted key. The studio tests a public chart before replacing a key. It stores the verified `YOUTUBE_API_KEY` in the ignored root `.env` with mode 0600. It falls back to the process environment and then the legacy key file. Select a thumbnail to play in the studio or **Get clips** to process the video. The Data API provides metadata. A separate local worker uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) or streamed HTTPS and FFmpeg to import available recordings. Only use permitted downloads, including any required platform authorization. Public visibility alone does not establish permission. The [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies) require prior written approval for audiovisual downloads by API clients. Confirm rights for linked recordings before export. Avoid links containing secrets. The database holds the URL to support retry while the download is pending or failed.
6. **Delete project** moves the project to **My projects → Trash**. Restore from there. Media remains on disk.
7. **Settings → Connectors** manages optional external operations. By default the spending allowance is zero. See [provider qualification](docs/phase-5.md) for limits.

See [the YouTube pilot and UX review](docs/youtube-pilot.md) for the tested workflow, results and gaps. In the editor, press **?** to see shortcuts. On a wide two-person interview, try **9:16** and **Stack two speakers**. Use **Fit full frame** if either face is cut off.

[Studio interface, local model setup, retention and measured results](docs/studio-quality.md)

[Current verification and performance results](docs/release-checks.md)

## Review openings and check exports

Use **Why this moment?** on a Studio draft to preview available openings. **Use this opening in editor** carries that starting time into the edit. The queue shows export review notes after verification. See the [editorial trials](docs/editorial-trials.md) for measured results and limits.

## Audio and silent recordings

For an eligible silent project, **Restore audio** checks the original source and generates clips in a separate project. For any draft, **Edit clip → Sound & voiceover** lets you add local narration, music or an effect and preview the mix. See the [audio and visual trials](docs/audio-and-visual-trials.md) for the public score, model comparisons, rendered clips and limitations.

## Video-only imports and Explore

Use **Get clips** from either a YouTube result or a pasted link. For items labeled as music by YouTube or the extractor, the worker requests a separate video stream with no audio. The same applies to the Music preset for supported platform links. The worker stops when it cannot find an eligible stream. This detection uses source metadata and cannot identify every copyrighted soundtrack. Uploaded videos retain their existing audio.

**Video only · No audio** marks silent sources. These use movement and scene changes to select excerpts and skip speech recognition. The automatic layout keeps the full image on wide, silent music videos. The project can reuse the same source for later runs.

Explore loads another page as you scroll through YouTube or Internet Archive. If a filter hides a whole page, select **Load more videos** to keep looking. **Retry** preserves the videos above. If YouTube expires a search, **Restart results** refreshes it with the same filters.

Explore remembers the selected region in this browser. The default YouTube feed promotes videos lasting 8–12 minutes from that region's popular chart. It can supplement sparse results with regional category charts. Choose **10+ min** to exclude shorter recordings. Text searches use YouTube relevance. Displayed view counts are global totals.

## Creating stronger clips locally

[Clipping engine research, workflow and benchmarks](docs/clipping-engine.md)

Open **Clip settings** before using **Get clips** to choose a caption style, describe a moment or enable reversible pause and filler removal. Paste a finished Twitch, Kick or Dailymotion video link into the same source field. Host restrictions and stream availability still apply.

For each generated clip, open **Clip details → Post** to copy the title and social caption or save the full-size JPEG. The post describes the automatic cut. Check it again after changing the edit. Use **Local editorial review** for model-written posts and **Analyze scenes locally** for silent footage. Fast mode uses available source text.

In Review, open **Clip details → Overview** to see how a candidate opens and ends, what appeared on screen and where activity peaked. Use **Edit clip → Pacing** to restore cuts. For new batches, **Editor’s picks** balances quality and variety. In **Edit clip → Inspector → Opening**, try another source sentence and undo the trim if you prefer the original. The control appears only for eligible speech clips. The project shows public YouTube views, likes and comments for the original video. Saving a YouTube video or creating a project for it enables hourly checks while the local API runs. Expand the original video's history to see up to seven days of readings.

Review reloads the latest submitted settings from the job, including after cancellation. **Generation** switches between completed batches. **Spoken language** describes the audio. For Hindi or mixed Hindi and English, choose **Hindi · Enhanced** and set **Caption language** to **English translation** for English subtitles with the original speech. Reattach any corrected SRT if you want to use it for another run. A successful loop check limits new suggestions to the first cycle.

On an Apple Silicon Mac, `make models` installs Qwen3 4B for optional editorial review, Qwen3 ASR 1.7B for Hindi, SmolVLM for scene descriptions and Light-ASD for active speaker detection. Clip settings let you switch off editorial review for faster runs. With review enabled, the model compares a shortlist using the surrounding conversation. It can reorder the proposed cuts and flag weak ones. It cannot invent footage. Use **Find a moment** to ask for a topic. Treat the scores as relative rankings.

For Hindi and mixed Hindi-English speech choose **Hindi · Enhanced** explicitly, especially when automatic language detection mistakes the language for Urdu. Optional comma-separated spelling hints help with names. Use heard=preferred for explicit corrections such as रीया=Riya. Check names, English terms and caption timing. In **Find moments**, **Use corrected SRT for clip selection** replaces speech recognition for that run, including the words used to find moments.

For wide interviews, choose 9:16, Interview or Podcast, and **Follow the speaker**. The studio uses local Light-ASD with synchronized sound and face crops. It falls back to mouth motion and speech energy or a wider layout when needed. Check cuts when the participants talk over one another. Try the speaker and full-scene layout in the editor. Word emphasis uses recognized timing where available and estimated timing otherwise.

Keep clips on the latest run and choose **Export kept previews** for full-size copies of the suggestions. Edited revisions have a separate export in the editor. Linked footage requires permission confirmation. Progress and verified files appear in **Queue**.

## Ownership and storage

| Path | Purpose |
| --- | --- |
| `backend/app/modules/` | Domain data and Python services. API routes live under each feature's `api/v1`. |
| `backend/app/entrypoints/` | FastAPI on port 8310 and the Temporal worker. Long activities run in supervised native processes. |
| `clients/web/` | React app, six Nx libraries, typed inputs, pnpm lockfile and browser tests. |
| `infra/` | Postgres on 16432 and Temporal on 17233. Generated `infra/.env` is private. |
| `tests/` | Module boundaries, pilot driver, repeatable benchmarks and isolated database restore check. |
| `~/Movies/Reel Studio` | Managed originals, analysis checkpoints, job artifacts, logs, proxies and exports. Override with `STUDIO_DATA` for both API and worker before first use. |
| `~/Library/Application Support/ReelStudio/models` | Local transcription, editorial, semantic search and face model files. Set `STUDIO_MODELS` consistently before setup and startup to change this. |

Use `make check` for backend tests, architecture checks, formatting, TypeScript and the production build. Use `make benchmark` for read-only job timing reports and a rollback-only PostgreSQL benchmark. The real-footage tests described in the [release checks](docs/release-checks.md) create local drafts, revisions and exports.

## Analytics

Open **Settings → Connectors → Analytics access** for the current niche. Enable reporting for each desired account. Confirmed Studio posts appear in **Analytics**. Choose **Clip preferences** to set a preference, then select that same audience and format under personalization in **Get clips**. See [setup, privacy and test results](docs/analytics-release.md).

New clips use [your reviews](docs/niche-ranker.md) and [watch data](docs/local-feedback.md) together by default. Adjust either in **Clip settings → Learning**. A single account is selected automatically. For a niche with multiple accounts, choose one in Setup to include its eligible watch data. Consistent performance can outweigh reviews. YouTube stays in reporting mode until derived use is approved. See the [dual-niche benchmark](docs/dual-niche-improvements.md).

## Backup and recovery

Stop the API and worker before running `make backup`. This stops the Temporal service temporarily, dumps all three databases, copies managed media and credentials into a private timestamped directory beneath `~/Movies/Reel Backups` and restarts Temporal. Protect that backup like your original footage and keep a copy off the computer. If a custom backup path is used, choose one outside the media directory.

For recovery, use an empty installation with matching container versions. Restore the private credentials file to `infra/.env`. Start only PostgreSQL, run `docker compose -f infra/compose.yaml exec -T postgres bash < infra/postgres/init.sh`, then restore each dump with `docker compose -f infra/compose.yaml exec -T postgres pg_restore --exit-on-error -U postgres -d DATABASE < DATABASE.dump` using the matching database names. Before starting the app, run `docker compose -f infra/compose.yaml exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d studio < infra/after-restore.sql` on the restored database. This removes any backed-up analytics grants and cached reports. Reauthorize analytics separately. Copy the backup's media contents to the configured media directory and run `make dev`. Verify a project, transcript and completed export before resuming work. The database-only restore check in `tests/benchmarks/restore.sh` always uses a separate disposable container.
