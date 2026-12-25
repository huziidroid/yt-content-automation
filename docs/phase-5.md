# Phase 5 · Optional external models

## Available in the studio

The default pipeline runs on this Mac. [Models](http://127.0.0.1:4310/models) tests credentials without inference, stores them in macOS Keychain and sets a lifetime USD allowance. It starts at zero. Open **External models** in a project to preview the outgoing request. The provider receives the approved text. Local video, audio and image files stay on the Mac.

- **Review with Google Gemini 3.1 Flash-Lite** compares one to ten kept clips using their source transcript and an optional topic. A 24 KB limit bounds input. The response must rank the same IDs once each and include a reason, headline and caution. Sort the suggestions by **Gemini review**. It cannot move cut points.
- **Generate a shot through fal** creates a short video from a prompt and imports it as a separate project. Each model has a fixed preset. The worker requests silent output, disables audio when supported and strips any audio before saving. Model-specific quality settings, reference inputs and arbitrary durations are outside this implementation.

### Model coverage

| Family | Text-to-video presets |
| --- | --- |
| ByteDance | Seedance 2.5, 2, 2 Fast, 2 Mini, Pro |
| Google | Gemini Omni 1.1 Flash, Veo 3.1, Veo 3.1 Fast |
| Kling | 4.0, 3.0, 3.0 Pro, 3.0 Turbo, 2.6 Pro |
| MiniMax | H3 Max, Video 01 |
| Wan | 3.0, 2.2 |

Checked the 17 payloads against fal's published input fields, types, ranges, enums and video response fields. These cover the 11 video model names in the [public Kixy comparison](https://kixy.ai/compare/kixy-vs-everygen). This covers the names and a single preset each. Account eligibility, price availability, live inference, output quality and provider retention still need live qualification.

### Cost and recovery

Inspect the exact outgoing text and settings and approve once within ten minutes. PostgreSQL serializes the reservation. The worker rechecks account identity, endpoint and rate before submission. Temporal polls using the request ID. Cancellation before paid submission releases the reservation. A lost submission response is never retried automatically. Consult the provider's billing history for operations marked for review.

Google reserves two cents for bounded text and output. Review [Google pricing](https://ai.google.dev/gemini-api/docs/pricing) before using the integration. New shot presets require a complete, exact USD [fal estimate](https://fal.ai/docs/platform-apis/v1/models/pricing/estimate) for the fixed settings with a neutral placeholder. Older presets check fixed USD units. Unknown pricing blocks submission. The allowance limits local estimates. A provider's actual invoice can differ. Set any hard billing cap at the provider as well.

Completed and uncertain operations continue to count against the allowance. In **Models** enter the confirmed charge from the invoice to replace the reservation. Zero means a confirmed free operation. The local database stores approval records and outgoing text. Provider retention policies apply to approved inputs and results. The studio cannot remove copies retained by providers.

Run `STUDIO_TEST_POSTGRES=1 make check` to exercise concurrent approvals, overlapping deliveries, worker loss, price and credential changes, invoices, cancellation, polling and a mocked import. These tests do not make paid requests.

## Original acceptance plan

1. Open **Models → Connections**, connect a provider using an API key, test access without inference and see supported operations, region, limits and billing information.
2. Select **Local** or a qualified provider for one operation. Start with **Review moments** on selected transcript passages and **Generate shot** on a prompt and an optional approved reference image.
3. Inspect the exact text, time ranges, files, resolution, duration, destination, retention information and estimated maximum cost. Select what the provider may receive. Strip unrelated source metadata locally.
4. Approve a single immutable request. Follow the job in **Queue**, cancel when supported and see the final cost or a pending reconciliation state.
5. Bring the result back into the existing project. A reviewer accepts or rejects a new candidate. Generated footage becomes a separate asset with model, settings, cost and provenance. Preview, editing and final encoding remain local.

A user with no connections retains the entire first release. AI Wizard, scheduled generation and automatic publication stay outside this phase.

## Connection sequence

| Order | Target and first operation | Qualification check |
| --- | --- | --- |
| 1 | **Google Gemini** for transcript-only review of locally proposed moments | Validate structured time ranges against the source. Begin with text only. Review [video understanding](https://ai.google.dev/gemini-api/docs/video-understanding) separately for any future file upload. |
| 2 | **BytePlus Seedance** for one short image-to-video or text-to-video shot | Confirm [ModelArk task creation](https://docs.byteplus.com/pt/docs/modelark/create-video-generation-task-api), model ID, region, duration and account entitlements. Submit once, persist the task ID and poll to completion. |
| 3 | **Google video generation** via [Veo](https://ai.google.dev/gemini-api/docs/video) where available | Check its operations, accepted reference media, output resolution, price and usage rights independently. |
| 4 | **Kling, MiniMax, Wan and remaining Kixy variants** | Verify direct or authorized provider API access, model identifiers, pricing and output rights. Hide unsupported operations. |

Use [Kixy’s public model comparison](https://kixy.ai/compare/kixy-vs-everygen) as the coverage checklist. It lists four Seedance variants, Gemini Omni, four Kling variants, MiniMax and Wan. Compare each against the vendor catalog when implementing. A public product name does not establish API access. Keep Veo and Gemini Omni as separate qualification rows. Do not route through Kixy or reuse its session.

## Keep the architecture small

Add one Python `providers` module and matching views in the existing client. Continue using the existing PostgreSQL instance, Temporal worker and queue. No new services are needed.

```text
backend/app/modules/providers/
├── api/v1/router.py
├── public.py              # capabilities, quote and operation status
├── schemas.py             # request, decision and result
├── models.py              # connection, operation and spend records
├── services.py            # consent, limits and reconciliation
├── workflows.py           # durable task lifecycle
├── activities.py          # network and Keychain operations
└── adapters/
    ├── fake.py
    ├── google.py
    └── byteplus.py
```

Each adapter implements the operations it supports through a small interface for capabilities, estimate, submit, status, cancel and fetch. Let the provider's native task ID and response drive polling. Keep raw provider payloads out of UI components. The fake adapter is the first implementation.

| PostgreSQL record | Required fields and constraints |
| --- | --- |
| Connection | Provider, display name, region, Keychain reference, enabled state and last successful check. No raw key. |
| Operation | Existing job and project IDs, source revision, model, request digest, approval, destination, estimate, currency, provider task ID, current state and result asset. Unique request identity. |
| Spending ledger | Integer minor currency units for reservations, actual charges, refunds and releases. Unique provider receipt where one exists. Index by connection, period and operation. |

Use a transaction to lock the applicable budget, validate approval, reserve the quoted maximum and enqueue the job. Expire quotes when files, model, pricing or output settings change. Reject automatic execution if a cost ceiling cannot be established. Store keys in macOS Keychain. Keep raw credentials, media, prompts and expiring URLs out of Temporal history and logs.

## Durable execution and cost safety

```text
Quote → Review → Approve + reserve → Submit once → Poll
                                          ↓             ↓
                                  Reconcile if lost   Fetch locally
                                          ↓             ↓
                                    Hold if unclear   Verify → Save → Settle
```

- Carry one operation ID through all retries. Use an idempotency key where the provider supports it. Disable blind retries on a non-idempotent submission.
- If a response is lost, reconcile with provider records. When the outcome remains unknown, keep the reservation and show **Needs review**. Never silently spend again.
- Use Temporal timers for rate limits and long waits. Waiting for remote work must not occupy the Mac's heavy processing slot. Use that slot only for local media preparation and validation.
- Record cancellation requests promptly. Disclose any charge already incurred. Release unused reservations after confirming the final outcome.
- Download to temporary storage, validate codec, duration, audio and dimensions, strip unintended metadata and publish an immutable local asset. Remove provider copies where supported and record the cleanup result.

## Delivery and acceptance

| Package | Deliverable | Pass condition |
| --- | --- | --- |
| 015A | Fake adapter, capability contracts, migration and connection UI | Local mode makes zero provider requests. Disconnect removes credentials. Unsupported options remain disabled. |
| 015B | Quote, review, consent, spending limits and ledger | Two simultaneous requests competing for the last budget allowance cannot both reserve it. An edited input invalidates its approval. |
| 015C | Temporal lifecycle and fake-provider failure tests | Kill the worker before and after submission. Simulate a lost response, 429, expired link, cancellation and corrupt download. One approval cannot trigger a second unconfirmed charge. |
| 015D | Gemini transcript-only comparison | Verify only selected text leaves the Mac. Reject fabricated ranges. Compare usable top-three results and review minutes with local selection. |
| 015E | Seedance shot import and Google video path | With explicit approval and a defined budget, generate one test shot per qualified model. Reopen the local result and export through the Phase 4 editor. |
| 015F | Remaining providers and release review | Publish the tested capability matrix, cost per accepted shot, latency, failure rate and known limitations. Independently review privacy, queue load and database plans. |

**Benchmark before enabling each provider.** Reuse the local test harness and record p50 and p95 submission, queue and download times, cost per accepted output, hands-on correction time and failure recovery. Keep the public Kixy feature comparison separate from same-input output measurements. Do not claim quality parity without matching outputs.

Start with 015A–015C. They are testable without signing up for a provider or incurring a charge. Enable real adapters only for explicitly approved operations.
