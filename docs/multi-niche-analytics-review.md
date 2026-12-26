# Reel Studio research and independent design review

26 December 2026 · Planning only

**Recommendation.** Build destination-specific editing and authorized reporting in parallel after fixing account isolation. Keep performance-based ranking disabled until each platform permits the intended use and an experiment demonstrates a benefit for that audience. Creator decisions can improve local recommendations independently.

## What the three reviews changed

| Independent review | Finding | Decision |
|---|---|---|
| Repository and reliability | Global preference history can change another account's clips. A later edit can replace the story metadata used to explain an older post. | Isolate history before adding data. Preserve the approved edit and destination for every publication. |
| Evaluation and research | Published clips are a selected sample. Multiple posts from the same recording are related observations. | Remove the 20/50/100-post rules. Compare on unseen recordings, then run appropriately sized experiments where permitted. |
| Platform permissions | Reading an account's reports and using the results to change rankings require separate checks. | Offer native reports per account. Keep API data out of model prompts, training, derived ranking and experimental scoring until the exact use is cleared. |

The reviews covered code, research and platform documentation. They did not test live grants or certify compliance.

## What exists today

The read-only database check found **five completed delivery records** across four recordings and five revisions. Four were YouTube uploads and one was an Instagram Reel. All five have platform IDs and matching revision rows. Only two current drafts have a hook label. Of 27 drafts, none has a linked analytics video, stored retention or an explicit keep or reject decision. This is enough to test linking once authorized. It cannot establish an audience preference. A completed upload also needs a visibility and availability check.

| Code path | Risk or opportunity |
|---|---|
| [Ranking worker](../backend/app/entrypoints/worker/runner.py) and [feedback](../backend/app/modules/clipping/feedback.py) | The worker supplies audience adjustments regardless of the personalization switch. No eligible retention rows were present in this snapshot. |
| [Preferences](../backend/app/modules/clipping/preferences.py) and [quality](../backend/app/modules/clipping/quality.py) | Opt-in keep and reject votes, skipped moments and repeated endings lack destination boundaries. A matching ending can cost 15 ranking points. |
| [Analytics](../backend/app/modules/clipping/analytics.py) and [API startup](../backend/app/entrypoints/api/main.py) | One Google grant, one link per draft, a rolling 28-day report and an in-process poller cannot represent multiple destinations or publication ages. |
| [Approval](../backend/app/modules/automations/api/v1/router.py) and [delivery](../backend/app/modules/automations/activities.py) | Existing jobs preserve account, revision, draft, asset and returned platform IDs. Use those identifiers for verified backfill. |
| [Clip settings](../backend/app/modules/projects/api/v1/router.py) | The existing genre list mixes topics and formats. Keep it compatible while adding an optional audience profile. |

## What the creator sees

1. **Settings → Connectors → Content profile.** Choose an optional audience brief, interests, exclusions, language and goal. An account can have several series. Two accounts can reuse an explicit brief without sharing history. A new profile starts from the brief and optional creator-provided examples.
2. **Get clips → Target audience.** Keep Automatic as the default. A specific account and series apply their saved settings. Automatic can suggest suitable audiences from authorized local content and stays neutral when uncertain. It never chooses a publishing destination or changes the user's explicit settings.
3. **Clip details → Why this moment?** Show the evidence for the selection and the chosen framing. Offer one-click corrections such as “Wrong audience”, “Missing setup” or “Screen unreadable”. Skipping a clip is not a rejection.
4. **Automations → Published post → Performance.** Display the exact published revision and platform, reporting period, last successful refresh and availability. A top-level Analytics page opens on one selected account. Use the existing ShadCN controls. Keep permission management in Connectors.

## How the same footage should produce different choices

The model should distinguish subject, format and audience intent. A technology interview can include a demonstration, a business story and a joke. A gaming tutorial may need slower pacing than a product launch. Analyze the recording once on the M3 Pro. Reuse the transcript, scene boundaries, screen text and visual observations. Apply the chosen brief during candidate discovery, before the shortlist, and again during ranking, framing and packaging. Render only requested outputs.

| Audience and format | Evidence for selection | Failure to catch |
|---|---|---|
| Gaming highlight | A goal, change in game state, consequence or reaction | A color change or ordinary object appears without a meaningful event |
| Gaming tutorial | An understandable action followed by a visible result | Cropped inventory, omitted step or unreadable HUD |
| Tech demonstration | A problem, visible operation and verifiable result | A face crop hides the screen, a caption obscures code, or a number changes |
| Tech interview | A specific claim, its reasoning and necessary qualification | An exciting quote reverses the speaker's meaning |
| New or mixed niche | Match to the creator's brief and evidence in the moment | Forced classification, invented assumptions or irrelevant clips to fill the requested count |

Query-conditioned selection is supported by [QVHighlights](https://proceedings.neurips.cc/paper/2021/hash/62e0973455fd26eb03e91d5741a4a3bb-Abstract.html). [Personalized highlight detection](https://arxiv.org/abs/2007.09598) motivates learning from creator choices. Neither paper establishes an increase in social reach for this product.

## Implementation order and release tests

| Step | Deliverable | Acceptance test |
|---|---|---|
| 1. Isolation | Scope every preference, exclusion and history lookup to platform, stable account ID and series. Save the profile version, engine version and selected options with each generation. Unassigned history stays neutral. | With fixed candidates, opposite gaming and tech histories never affect each other. Changing the default account during a retry has no effect. Turning learning off reproduces baseline ranking. |
| 2. Attribution | Record the shown candidates, ranks, editorial choices and final revision separately. Freeze approved features at upload approval. Link the remote ID in the delivery completion transaction. | Publish a simulated revision to four destinations, edit it and republish. Old records remain intact. Backfill the five known receipts once. Missing historical features remain unknown. |
| 3. Account permissions | Reuse existing connectors and Keychain storage. Verify platform account ID, requested scopes and access before replacing a grant. Separate pause, deletion and revoke controls. | A declined or wrong-channel sign-in cannot overwrite a working publishing connection. Verify actual effects of revocation and reconnect. |
| 4. Reliable collection | Replace the analytics API poller with short Temporal workflows for due accounts, with bounded batches, per-account backoff and checkpoints. Keep publishing independent. | Worker restart, Mac sleep, overlapping refresh, quota errors, deletion and revoked credentials cause neither duplicate observations nor republishing. |
| 5. Reporting | Backfill authorized metrics, then add per-account reporting and the revision-specific player. Show native retention points where supported. | Compare each supported measure against the matching platform report, period, visibility and time zone. Handle late and empty reports without losing earlier values. |
| 6. Niche-aware generation | Reuse local analysis, apply the brief before shortlisting, and add content-specific framing checks. Start with gaming and tech, then other formats and languages. | Test both audiences on the same mixed recordings. Verify that changing the audience can change the selected moment and framing. |
| 7. Creator personalization | Use explicit choices in a bounded, reversible ranking adjustment. Distinguish approval, edit and publication. A corrected caption is not a vote against the hook. | Evaluate on unseen sources per niche. Retain baseline where the evidence is inconclusive. Reset removes the adjustment. |
| 8. Audience experiments | Only after applicable permissions are verified, test a single change per trial and version the result. | No production change without adequate independent observations, measurable improvement and passing quality checks. Restore the previous version on regression. |

### Storage and synchronization

Keep publishing in Automations, editorial choices in Clipping and provider reports in Analytics. Follow the [existing Temporal and PostgreSQL decision](decisions/0001-temporal-and-postgresql.md). Use Alembic migrations. No new service is needed.

- Store profile revisions, account assignments, local candidate decisions and approved features separately from revocable provider data. Maintain a unique publishing job reference and a unique platform, account and remote media ID combination. Track intended audience separately from the account that actually published.
- Save the actual publication time when obtainable, requested date range, provider reporting period, observation time, metric name, unit and availability. A cumulative Instagram reading cannot be summed across refreshes. A late report cannot reconstruct an exact first-hour snapshot.
- Schedule a lightweight availability check after delivery. Revisit at roughly 24, 48 and 72 hours, then 7 and 28 days. Adjust to quota and reporting completeness. Batch YouTube summaries by channel and request individual retention reports only when useful. Coalesce missed runs on wake.
- Pass opaque local IDs to Temporal. Keep tokens and raw reports out of logs and workflow history. Check the current grant version, publication ownership and deletion status again before saving a delayed response. A refresh must never call an upload endpoint.
- Benchmark account history, due work, backfill and deletion against skewed account sizes with 100,000 observations. Inspect query plans and report median and p95 for cold and warm runs. Measure full generation time, peak memory and failures on the same M3 Pro recordings, including input lengths, languages, model versions and cache state. These are planned tests.

## Platform constraints

**YouTube.** Request read-only channel and analytics access for the selected channel. Desktop clients do not support incremental OAuth. Verify all required scopes and channel identity before switching credentials. Warn that revoking a combined grant can also affect publishing. Check whether the project is still in external testing, where refresh tokens for these scopes can expire in seven days. See [report authorization](https://developers.google.com/youtube/analytics/reference/reports/query), [installed app consent](https://developers.google.com/identity/protocols/oauth2/native-app), [combined grants](https://developers.google.com/identity/protocols/oauth2/web-server#tokenrevoke) and [token expiration](https://developers.google.com/identity/protocols/oauth2).

Start with views, engaged views, average duration, percentage viewed and shares. Request [retention reports](https://developers.google.com/youtube/analytics/channel_reports) for one video at a time. Retention points measure viewing at relative positions. Replays can increase them. Treat changes around an edit as observations, not proof of cause.

Keep channels separate. A shared operator does not establish YouTube's licensed content-owner exception. Use creator-supplied briefs and independently authorized source material for niche classification. Keep API metadata out of automatic niche inference. The [developer policies](https://developers.google.com/youtube/terms/developer-policies), [policy guide](https://developers.google.com/youtube/terms/developer-policies-guide) and [derived metrics amendment](https://developers.google.com/youtube/terms/derived-metrics-policy) require checking the exact approved use before calculating additional scores. Recheck authorization and video existence every 30 days for retained authorized statistics. Revoke tokens immediately on in-app revocation and delete associated authorized data as soon as possible within seven days. Handle external Google revocation within 30 days. Check for overdue deletions before displaying cached data after sleep.

**Instagram.** Retain Unified Login and verify `instagram_basic` and `instagram_manage_insights`. Non-role clients require the appropriate Advanced Access and Live mode. Check views, viewers or reach, average watch time, saves, shares and estimated three-second skips individually. Reports can lag up to 48 hours. Empty means unavailable. Do not fabricate a second-by-second retention chart. See [Unified Login permissions](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/permissions) and [media insights](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media/insights). Full Meta terms for learning from these observations remain unverified. Keep this use disabled pending confirmation.

## How to establish improvement

1. Compare the current engine, a profile-only engine and a profile with local preferences on identical unseen recordings. Include mixed-niche footage, Hindi and Hinglish, and a new custom niche. Keep all versions of one recording in the same split and use only prior history. [Research on time leakage](https://arxiv.org/abs/2010.11060) explains why.
2. Generate every clip automatically. Blind reviewers to engine version and randomize display order. Evaluate top-three audience relevance, story completeness, screen legibility, captions, duplication and unusable outputs. Report missing results and failures. A gain in gaming cannot mask a regression in tech. Existing [Kixy comparisons](automatic/README.md) cover public openings only and do not establish audience uplift.
3. A clip that was never published has no audience outcome. A new ranking on historical clips can demonstrate changed choices, not how audiences would have reacted. See [selection bias in recommendation](https://proceedings.mlr.press/v48/schnabel16.html) and [duration bias](https://arxiv.org/abs/2206.06003).
4. For a permitted live trial, choose one platform, account, series and hypothesis. Fix the primary outcome, reporting age, smallest worthwhile effect and stopping rule in advance. Use pilot variation to size the experiment. Randomize by independent recording within comparable formats, keep related revisions together and avoid duplicate posts. Track approvals and exclusions. Require separate publishing approval. Report uncertainty and retain the baseline when inconclusive. See [Microsoft's experiment design guidance](https://www.microsoft.com/en-us/research/articles/patterns-of-trustworthy-experimentation-pre-experiment-stage/).
