"""Temporal receives only an opaque run ID. No credentials or results in history."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy


@workflow.defn
class RefreshReports:
    @workflow.run
    async def run(self, run_id: str):
        for _ in range(25):
            again = await workflow.execute_activity(
                "refresh_report",
                run_id,
                start_to_close_timeout=timedelta(minutes=4),
                retry_policy=RetryPolicy(maximum_attempts=3, initial_interval=timedelta(seconds=5)),
            )
            if not again:
                return
            await workflow.sleep(1)
        workflow.continue_as_new(run_id)
