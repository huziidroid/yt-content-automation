import asyncio
import logging
import os
from datetime import timedelta

from sqlalchemy import select, text
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.worker import Worker

from app.core.db import ADMIN, Session, verify_isolation, workspace
from app.core.registry import metadata as metadata
from app.modules.analytics.activities import dispatch as sync_dispatch
from app.modules.analytics.activities import refresh_report
from app.modules.analytics.workflows import RefreshReports
from app.modules.automations.activities import publish_step
from app.modules.jobs.activities import mark_failed, stage
from app.modules.jobs.public import TERMINAL, Job
from app.modules.jobs.workflows import StudioRun
from app.modules.providers.activities import provider_step

QUEUE = "studio-native"


async def dispatch(client):
    while True:
        try:
            with workspace(ADMIN), Session.begin() as db:
                db.execute(
                    text(
                        "insert into settings(id,created,value) values('worker',now(), '{}') on conflict(id) do update set created=now() where settings.created < now()-interval '10 seconds'"
                    )
                )
                jobs = db.execute(
                    select(Job.id, Job.kind, Job.state)
                    .where(Job.pending.is_(True))
                    .order_by(Job.created)
                    .limit(20)
                ).all()
            for job in jobs:
                if job.state in TERMINAL:
                    continue
                try:
                    await client.start_workflow(
                        StudioRun.run,
                        args=[job.id, job.kind],
                        id="studio-" + job.id,
                        task_queue=QUEUE,
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                        rpc_timeout=timedelta(seconds=5),
                    )
                except WorkflowAlreadyStartedError:
                    pass
                with workspace(ADMIN), Session.begin() as db:
                    db.get(Job, job.id).pending = False
        except Exception:
            logging.exception("Workflow handoff pending")
        await asyncio.sleep(1.2)


async def main():
    verify_isolation()
    while True:
        try:
            client = await Client.connect(
                os.getenv("TEMPORAL_ADDRESS", "127.0.0.1:17233"), namespace="studio"
            )
            async with (
                Worker(
                    client,
                    task_queue="studio-analytics",
                    workflows=[RefreshReports],
                    activities=[refresh_report],
                    max_concurrent_activities=2,
                ),
                Worker(
                    client,
                    task_queue=QUEUE,
                    workflows=[StudioRun],
                    activities=[stage, mark_failed, provider_step],
                    max_concurrent_activities=3,
                ),
                Worker(
                    client,
                    task_queue=QUEUE + "-uploads",
                    activities=[publish_step],
                    max_concurrent_activities=2,
                ),
            ):
                async with asyncio.TaskGroup() as group:
                    group.create_task(sync_dispatch(client))
                    group.create_task(dispatch(client))
        except Exception:
            logging.exception("Retrying Temporal connection")
            await asyncio.sleep(4)


if __name__ == "__main__":
    asyncio.run(main())
