# Automation Studio

## Publish a saved clip

1. Open [Settings → Connectors](http://127.0.0.1:4310/settings/connectors). Connect a channel or profile. Use **Add YouTube channel** or **Add Instagram account** to add more. Signing in to the same account refreshes its access and keeps its schedule.
2. Choose **Upload** on the clip or open **Post** first to choose the generated title and copy. Select the accounts to receive the clip. Selected accounts on one platform share the post copy and visibility options. Review the names and count before confirming. Use separate submissions for different copy. The video uses the saved edits, including any on-screen subtitles. The post description or caption is separate.
3. Choose **Publish now**, **Schedule**, or **Next available slot**. For weekly slots, choose the days and one local time per account in [Automations](http://127.0.0.1:4310/settings/automations). Each submission books one free slot per destination. Changing posting days affects future bookings only.
4. Confirm the upload. Open **View jobs** to check progress, cancel a pending destination or visit the published post. To change an approved post, cancel it before delivery and submit the edited version again.

YouTube defaults to private. Choose an audience and check visibility, synthetic media, subscriber notifications and the optional Studio thumbnail. [Google may restrict uploads to private](https://developers.google.com/youtube/v3/docs/videos/insert) for unaudited API projects. If YouTube rejects a thumbnail, check YouTube Studio before retrying. The video may already have uploaded.

Instagram posts a public Reel. Choose a cover frame and whether to share to the feed. Using a frame lets the app avoid staging a public cover image. The [Instagram media API](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media) uses a timestamp for this option.

### Connect Instagram without a Facebook Page

Choose **Continue with Instagram** in Connectors. Sign-in runs in your current browser tab. Meta returns you to Connectors on the same local Studio address. If you go back before finishing, choose **Cancel sign-in** before retrying. On Meta’s login screen choose Instagram, then the business portfolio and the Instagram account to share. This route uses [Instagram Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/). It requires a public Instagram Creator or Business profile. If your personal profile is private, use a separate professional profile to keep existing posts private.

Reel Studio requests profile and publishing access. Meta’s configuration also requires messaging permission. The connector never fetches or sends messages. It reads the assigned profiles and checks the selected profile’s publishing quota endpoint before saving the grant in macOS Keychain. Choose a profile within five minutes if several are shared. Only one is saved. Unselected options expire. Reconnect after the 60-day grant expires or if access changes.

### Manage accounts

Open the menu next to an account to make it the default for new uploads, edit its weekly schedule, view the profile, or disconnect it. The first connected account for each platform starts as its default. Changing the default never redirects an existing job. If the default is removed the next account becomes the default for new uploads. A disconnected account loses its weekly schedule. Reconnect it before delivery or cancel its pending jobs. An upload already in progress may finish.

A desktop Google login selects one channel at a time. Repeat sign-in to connect a second channel. Add one Instagram profile at a time using the profile picker. Filter Automations by platform, account and status.

## Local scheduling

Keep the Mac awake with Studio, PostgreSQL, Temporal, and the worker running. The scheduled time is the earliest upload start. Platform processing can delay visibility. A delay of over 15 minutes before delivery requires fresh approval.

The request locks the saved revision, post copy and destination account. All destinations share one local export. Each has a separate publishing job and a durable Temporal timer. The worker checks the account, project, export permissions and file hashes before sending. An uncertain outcome stops automatic resubmission. Check the destination first to avoid creating a duplicate. [Queue](http://127.0.0.1:4310/settings/queue) puts active processing jobs first and keeps the last 100 finished jobs. Search by title, task or stage. Select **Details** or the amber note count to see history and export checks. **Automations** lists all active deliveries and the latest 200 finished jobs.

## Connector setup for developers

Use the ignored repository-root `.env` with owner-only permissions. Leave existing values intact. See [the example](../.env.example). Keep account grants in macOS Keychain. Disconnect removes the local grant. Revoke provider-side access in the provider's own account settings if needed.

- YouTube discovery uses `YOUTUBE_API_KEY`. Publishing uses a Google Desktop OAuth client with `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET`. Enable YouTube Data API v3 and add the channel owner as a test user during development. The app requests upload and read-only channel access when you connect. YouTube Analytics is independent.
- For [Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started), use the business portfolio’s Instagram-compatible system-user configuration with Instagram accounts required and the three approved permissions. Set `META_APP_ID`, `META_APP_SECRET`, `META_UNIFIED_CONFIG_ID`, and `META_UNIFIED_REDIRECT=https://reel-studio.localhost:4312/callback`. Register the exact callback in the app dashboard. Use an authorized Instagram tester in development mode. The HTTPS listener runs only during login. The local certificate and key are `reel-studio.localhost.pem` and `reel-studio.localhost-key.pem` under `~/Library/Application Support/ReelStudio/`. Use a certificate limited to this one DNS name and trust just that certificate for SSL in the current user Keychain. A hostname-filtered macOS trust rule is ignored by Chrome. Renew it before expiry. No app-wide or system-wide CA is needed.
- Keep the app on loopback. No public video hosting service is required for the [resumable Instagram upload](https://developers.facebook.com/documentation/instagram-platform/content-publishing). Only approve media you have permission to publish.

## Local verification

Run `STUDIO_TEST_POSTGRES=1 STUDIO_TEST_TEMPORAL=1 make check` with the local services running. Set `STUDIO_TEST_INSTAGRAM_LOOPBACK=1` as well to exercise the real HTTPS listener with a simulated provider on a Mac with the local certificate. The test uses a temporary local port so it can run while sign-in is active. The publishing tests use isolated schemas and task queues. The browser suite exercises the composer with mocked accounts. To check Chrome’s certificate validation on this Mac, run \`STUDIO_TEST_INSTAGRAM_LOOPBACK=1 pnpm test e2e/automations.spec.ts\` from \`clients/web\` with Studio running and no login in progress. The test intercepts the outbound Meta navigation and redirects to the real local TLS listener with a cancellation. It does not request a live grant.

A four-account run on the M3 Pro with 18 GB memory used an existing 54.04-second 360 × 640 preview (2,663,455 bytes). It used local PostgreSQL, Temporal, a new test schema and queue, and a warm file cache after copying the source. The four scheduled jobs took 36.2 ms to submit. Two simulated YouTube and two Instagram destinations each read the whole file and all finished within 126 ms of the target. A second run with separate simulated credentials and the defaults changed between submission and delivery took 30.3 ms to submit and finished within 97 ms of target. All four jobs used their original account and credential. There were no failed jobs in either run. In the first run, fifty warm history reads took 2.63 ms median and 4.52 ms p95. This excludes rendering, provider network time and authorization. To repeat, set \`STUDIO_TEST_UPLOAD_MP4\` to a local MP4 path when running the Temporal test.

The Apple M3 Pro database benchmark used 15,000 temporary jobs across 250 projects, including 5,000 publishing jobs. Over 100 reads after five warmups, the queue query took 0.92 ms median and 1.27 ms p95. PostgreSQL merged the active index with recent history. The project query took 0.39 ms median and 0.54 ms p95. Booking queries used the active index at 0.30 ms median and 0.37 ms p95. The replay lookup used the project index at 0.29 ms median and 0.41 ms p95. All reads succeeded. These measurements include local database transfer and exclude media processing. No recording is required. Run `tests/benchmarks/database.py` to repeat.

In a previous test on the M3 Pro with 18 GB memory, two jobs took 29.1 ms to submit and finished 88 ms after the target in one warm run. The test used a pre-rendered five-second 1080 × 1920 H.264 MP4 at 24 fps, 3,209,313 bytes. Both local test destinations consumed the full file. The job list took 2.12 ms median and 3.13 ms p95 across 50 warm reads with two jobs. These numbers exclude encoding, internet transfer and platform processing.

A second PostgreSQL test used a temporary table with the jobs indexes and 50,000 synthetic rows, including 5,000 publishing jobs. Fifty warm SQL reads including row transfer took 11.16 ms median and 13.32 ms p95. The query returned 50 active jobs and 200 recent terminal jobs. The plan used an index scan for recent history, a sequential scan for the outer filter and a 140 kB in-memory sort. Recheck the outer scan as history grows.

Tests cover cancellation, duplicate submissions, changed accounts and media, missing schedules, partial delivery errors and interrupted delivery. They do not certify live authorization or publication.

### Live Instagram verification

Safari completed a same-tab sign-in and returned to Connectors. Chrome completed the real local TLS callback with an intercepted cancellation and normal certificate checks. A second sign-in preserved a single account. The profile and publishing limit reads succeeded from the saved Keychain grant.

On the M3 Pro with a warm local session, a fresh 5-second 720 × 1280 H.264 test pattern with silent AAC (1,977,611 bytes) went through the real Instagram container creation, resumable upload and status check. Both requests returned HTTP 200 and Meta reported \`FINISHED\` after 28.94 seconds including network and polling. The test adapter intercepted the publish call before it reached the network. The account’s published media count stayed at zero. No user footage was used. Public posting was not tested.
