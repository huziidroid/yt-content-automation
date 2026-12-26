from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

STEPS = {
    "download": ["fetch", "inspect", "proxy"],
    "import": ["inspect", "proxy"],
    "clip": ["signals", "transcript", "rank", "previews"],
    "preview": ["revision"],
    "export": ["encode", "validate"],
}


@workflow.defn
class StudioRun:
    @workflow.run
    async def run(self, job: str, kind: str):
        try:
            if kind == "publish":
                while True:
                    delay = await workflow.execute_activity(
                        "publish_step",
                        job,
                        task_queue=workflow.info().task_queue + "-uploads",
                        start_to_close_timeout=timedelta(minutes=30),
                        retry_policy=RetryPolicy(maximum_attempts=3),
                    )
                    if not delay:
                        return
                    await workflow.sleep(delay)
            if kind == "external":
                while True:
                    status = await workflow.execute_activity(
                        "provider_step",
                        job,
                        start_to_close_timeout=timedelta(minutes=5),
                        retry_policy=RetryPolicy(maximum_attempts=3),
                    )
                    if status != "waiting":
                        return
                    await workflow.sleep(8)
            for step in STEPS[kind]:
                status = await workflow.execute_activity(
                    "stage",
                    args=[job, step],
                    start_to_close_timeout=timedelta(hours=8),
                    heartbeat_timeout=timedelta(seconds=25),
                    retry_policy=RetryPolicy(
                        maximum_attempts=3, initial_interval=timedelta(seconds=3)
                    ),
                )
                if status == "cancelled":
                    return
        except ActivityError:
            await workflow.execute_activity(
                "mark_failed", job, start_to_close_timeout=timedelta(seconds=20)
            )
            raise
