import { test, expect } from "./workspace";

test("Get clips reuses a silent source without any audio or file prompt", async ({
  page,
  request,
}) => {
  const id = process.env.STUDIO_SILENT_PROJECT;
  test.skip(!id, "Supply an existing silent local YouTube project");
  const project = async () =>
    (await request.get("/api/v1/projects/" + id)).json();
  const before = await project();
  expect(before.media.audio).toBeNull();
  expect(before.origin.info.music).toBe(true);
  await page.goto("/");
  await page.getByLabel("Source link").fill(before.origin.url);
  const submission = page.waitForResponse(
    (r) =>
      r.url().includes("/projects/" + id + "/clip?") &&
      r.request().method() === "POST",
  );
  await page.getByRole("button", { name: /Get (streaming )?clips/ }).click();
  await page
    .getByRole("button", { name: "Generate clips", exact: true })
    .click();
  const response = await submission;
  expect(response.ok()).toBe(true);
  const j = await response.json();
  expect(j.kind).toBe("clip");
  await page.waitForURL("**/projects/" + id);
  await expect(
    page.getByText("Video only · No audio", { exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("Select recording")).toHaveCount(0);
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect
    .poll(
      async () =>
        (await project()).jobs.find((row: { id: string }) => row.id === j.id)
          ?.state,
      { timeout: 75000, intervals: [1000] },
    )
    .toBe("done");
  const p = await project();
  const rows = p.drafts.filter((d: { job: string }) => d.job === j.id);
  expect(rows.length).toBeGreaterThan(0);
  expect(p.asset).toBe(before.asset);
  for (const d of rows) {
    expect(d.info.captions).toBe("off");
    if (p.media.width / p.media.height >= 1.55)
      expect(d.info.layout).toBe("blur");
  }
  await expect(page.locator('.draft video[src*="' + j.id + '"]')).toHaveCount(
    rows.length,
    { timeout: 8000 },
  );
  console.log("Silent run", j.id, rows.length);
});

test("Regional music results keep Get clips and duration filters", async ({
  page,
}) => {
  const rows = [592, 601, 690, 960, 50].map((duration, i) => ({
    url: "https://www.youtube.com/watch?v=abcdefghij" + i,
    creator: "Example",
    title: "Sample " + i,
    duration,
    music: true,
  }));
  await page.route("**/api/v1/explore?*", (r) =>
    r.fulfill({
      json: { items: rows, updated: new Date().toISOString(), stale: false },
    }),
  );
  await page.goto("/explore");
  await page.getByRole("tab", { name: "YouTube", exact: true }).click();
  const button = page.getByRole("button", { name: "Get clips", exact: true });
  await expect(button).toHaveCount(5);
  await page.getByRole("combobox", { name: "Duration" }).click();
  await page.getByRole("option", { name: /Around 10/ }).click();
  await expect(button).toHaveCount(3);
  await page.getByRole("combobox", { name: "Duration" }).click();
  await page.getByRole("option", { name: "10+ min", exact: true }).click();
  await expect(button).toHaveCount(3);
  await expect(page.getByRole("heading", { name: "Sample 0" })).toHaveCount(0);
  await page.getByRole("combobox", { name: "Region" }).click();
  await page.getByRole("option", { name: "IN", exact: true }).click();
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Region" })).toContainText(
    "IN",
  );
});
