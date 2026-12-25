# ADR 0001 — Self-hosted Temporal and PostgreSQL

**Selected for Phase 1.** Implemented in the local development build. See [benchmark results](../release-checks.md).

## Decision

Use a single Python backend with separate FastAPI and worker entrypoints, following the AgentSpaces module pattern. Run both natively on macOS. Start with one self-hosted Temporal Server process and one PostgreSQL instance on the Mac, following [Temporal's small deployment guide](https://docs.temporal.io/self-hosted-guide/small-deployment). Start the Temporal Web UI on demand. Bind local services to loopback.

| Store | Owner and contents |
| --- | --- |
| `studio` | Application modules own projects, assets, job status, stop requests, pending workflow starts, artifact records and provider receipts. Use SQLAlchemy, Psycopg and Alembic. |
| `temporal` | Temporal owns durable execution state, history, timers and task dispatch. |
| `temporal_visibility` | Temporal owns workflow search and filtering. |
| Local filesystem | Keep media, model weights, renders and temporary files outside the repository. |

Use separate application and Temporal database roles. Use Temporal's matching schema tools for its two databases. Keep application migrations independent. The studio reads job state through its own API. It never queries Temporal's internal tables.

## Module ownership

- `backend/app/modules/jobs/` records user intent, progress, cancellation and request identity. A job and its pending start are saved in one transaction.
- `backend/app/entrypoints/worker/` delivers pending starts using stable workflow IDs, registers handlers and polls Temporal task queues. Retry handoff until confirmed. Reject duplicate starts for the same job, including after a fast completion. Check the application record before redelivery so history expiry cannot restart completed work.
- `backend/app/modules/jobs/workflows.py` uses one short workflow definition for import, clipping and export runs. Each export resolves one immutable edit revision. Workflow code stays deterministic. Keep large inputs, secrets, prompts and transcripts out of event history.
- Each owning module implements its own activities. The worker registers these at startup. Modules expose data and actions through public interfaces. Database access, MLX inference, FFmpeg and external calls happen inside activities. Temporal owns execution retries after handoff.
- `backend/app/modules/runtime/` enforces one shared slot for memory-intensive operations across inference and rendering on the 18 GB Mac. The API stays responsive while this slot is occupied.

## Recovery and cancellation

Give each step a stable operation ID tied to the job, inputs and settings. Validate each output before publishing it under a stable name and recording its completion. On retry, verify existing artifacts before repeating work. [Temporal activities can run more than once](https://docs.temporal.io/develop/python/best-practices/error-handling).

For long work, split at safe media boundaries. Save completed segments and [heartbeat progress](https://docs.temporal.io/encyclopedia/detecting-activity-failures). A new attempt verifies the segment manifest before resuming. A single uninterrupted encode restarts from the beginning of that encode. Temporal cannot recover FFmpeg's in-memory state.

Use bounded retries with backoff for transient errors. Stop for invalid input, missing models or insufficient space and display the remedy. Persist a stop request before notifying Temporal. Workers check it before starting expensive work, terminate active subprocesses on cancellation and prevent stale attempts from publishing results.

In Phase 5, save the provider operation ID before dispatch. Use provider idempotency keys where supported. Reconcile missing responses against provider records. If the outcome is unknowable, hold for review before spending again.

## Trade-off and Phase 1 checks

The additional services take memory and require upgrades and backups. In exchange, we can reuse the AgentSpaces execution pattern for retries, cancellation, timers and future approvals. One Mac remains a single failure domain. Jobs pause while the Mac is off. Back up the three databases and the corresponding media together.

Before accepting the foundation, test the following with a small local source.

1. Stop Temporal, submit a job, restore Temporal and verify one run starts. Replay the same start after completion and verify no duplicate export.
2. Kill the worker halfway through a segmented job. Restart it and verify the transcript and completed segments are reused. Check the final duration, frame count and audio sync.
3. Cancel during rendering. Verify the child process exits and no partial output is presented as complete.
4. Measure idle memory, peak memory, swap and API responsiveness with a heavy local job running. Compare with the existing M3 Pro pilot.
5. Simulate a lost paid response with a test provider before enabling external generation. Verify no second charge is attempted.
