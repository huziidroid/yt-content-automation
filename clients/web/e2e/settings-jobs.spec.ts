import { test, expect } from "@playwright/test";

test("Automations opens the right clip picker and distinguishes accounts without posting", async ({
  page,
}) => {
  const entries = ["first", "second"].map((id, i) => ({
    id,
    project: "p",
    platform: "youtube",
    accountId: id,
    account: "Daily",
    title: "Post " + id,
    at: new Date().toISOString(),
    mode: "schedule",
    state: i ? "scheduled" : "done",
    stage: i ? "Scheduled" : "Published",
  }));
  await page.route("**/api/v1/automations", (r) =>
    r.fulfill({ json: entries }),
  );
  await page.route("**/api/v1/automations/**", (r) => {
    if (!r.request().url().endsWith("/connectors")) return r.abort();
    return r.fulfill({
      json: {
        instagram: { accounts: [] },
        youtube: {
          accounts: [
            {
              id: "first",
              name: "Daily",
              slots: { days: [1, 3], zone: "UTC", time: "18:00" },
            },
            { id: "second", name: "Daily" },
          ],
        },
      },
    });
  });
  await page.goto("/settings/automations");
  for (const name of ["Publish now", "Schedule", "Next available slot"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.getByRole("dialog", { name, exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
  }
  await expect(page.getByText("Tue, Thu · 18:00 UTC")).toBeVisible();
  await page
    .getByRole("button", { name: "Set schedule for Daily · second" })
    .click();
  await expect(page.getByRole("dialog")).toContainText("Daily · second");
  await page.keyboard.press("Escape");
  await page.getByRole("combobox", { name: "Account" }).click();
  await page.getByRole("option", { name: /second/ }).click();
  await expect(page.locator(".publish-row")).toHaveCount(1);
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Daily · second");
  await page.getByRole("button", { name: "Keep upload" }).click();
});

test("Queue prioritizes active work and exposes search, history, progress, warnings and retry", async ({
  page,
}) => {
  const job = {
    created: new Date().toISOString(),
    project: "project",
    kind: "export",
    stage: "Complete",
    progress: 100,
    state: "done",
    title: "Demo",
  };
  const jobs = [
    {
      ...job,
      id: "1",
      result: {
        video: "/sample",
        subtitles: "/sample.srt",
        review: { frames: 15, notes: ["Check the final caption"] },
      },
    },
    {
      ...job,
      id: "2",
      title: "Failed import",
      state: "failed",
      kind: "download",
      error: "Network interrupted",
    },
    {
      ...job,
      id: "3",
      title: "Current video",
      state: "running",
      kind: "clip",
      progress: 55,
      stage: "Finding highlights",
    },
  ];
  let retries = 0;
  await page.route("**/api/v1/jobs", (r) => r.fulfill({ json: jobs }));
  await page.route("**/api/v1/jobs/1/history", (r) =>
    r.fulfill({
      json: [{ id: "first", created: job.created, message: "Export saved" }],
    }),
  );
  await page.route("**/api/v1/jobs/2/retry", (r) => {
    retries++;
    return r.fulfill({ json: job });
  });
  await page.goto("/settings/queue");
  const rows = page.locator(".job");
  await expect(rows.first()).toContainText("Current video");
  await expect(rows.first().getByRole("progressbar")).toHaveAttribute(
    "aria-valuenow",
    "55",
  );
  await expect(
    rows.first().getByRole("button", { name: "Cancel" }),
  ).toBeVisible();
  await expect(page.getByText("Network interrupted")).toBeVisible();
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("This retry already completed")).toBeVisible();
  expect(retries).toEqual(1);
  const search = page.getByRole("searchbox", { name: "Search jobs" });
  await search.fill("Demo");
  await expect(rows).toHaveCount(1);
  await rows.getByRole("button", { name: "1 note" }).click();
  await expect(rows).toContainText("Check the final caption");
  await expect(rows).toContainText("Export saved");
  await expect(rows.locator("a[download]")).toHaveCount(2);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await search.fill("");
  await page.getByRole("radio", { name: /^Failed/ }).click();
  await expect(rows).toHaveCount(1);
  await expect(rows).toContainText("Network interrupted");
});
