import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";

test("File selection automatically clips, moves to Trash and restores", async ({
  page,
}, info) => {
  const name = "studio-test-" + Date.now();
  const path = info.outputPath(name + ".mp4");
  execFileSync("ffmpeg", [
    "-loglevel",
    "error",
    "-f",
    "lavfi",
    "-i",
    "testsrc2=s=640x360:r=24:d=18",
    "-c:v",
    "libx264",
    "-preset",
    "ultrafast",
    path,
  ]);
  await page.goto("/");
  await page.getByLabel("Select recording").setInputFiles(path);
  await page.waitForURL(/projects\/[a-f0-9]+$/);
  const url = page.url();
  await expect(page.locator(".draft video").first()).toBeVisible({
    timeout: 70000,
  });
  const first = page.locator(".draft").first();
  await first.getByText(/Why this moment/).click();
  await expect(
    first.getByRole("button", { name: /Watch peak activity/ }),
  ).toBeVisible();
  await expect(first.getByText("Add audience results")).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("auto.png") });
  for (const restore of [true, false]) {
    await page.getByRole("button", { name: "Delete project" }).click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Delete project" })
      .click();
    await page.waitForURL("**/projects");
    await page.getByRole("radio", { name: "Trash" }).click();
    const card = page.locator("article").filter({ hasText: name });
    await expect(card).toBeVisible();
    if (restore) {
      await card.getByRole("button", { name: "Restore" }).click();
      await expect(card).toHaveCount(0);
      await page.goto(url);
      await expect(page.locator(".draft video").first()).toBeVisible();
    }
  }
});
test("Explore sends the chosen video straight to the download queue", async ({
  page,
}) => {
  const v = {
    url: "https://www.youtube.com/watch?v=6EJWMnV4b9E",
    creator: "Kixy",
    title: "Studio test walkthrough",
    duration: 40,
    chapters: [
      { title: "Get clips", start: 3 },
      { title: "Review", start: 20 },
    ],
  };
  await page.route("**/api/v1/explore?*", (r) =>
    r.fulfill({
      json: { items: [v], updated: new Date().toISOString(), stale: false },
    }),
  );
  await page.route("**/api/v1/explore/save", (r) =>
    r.fulfill({ json: { id: "source", info: v, url: v.url } }),
  );
  const p = {
    id: "temporary",
    title: v.title,
    source: "source",
    origin: { info: v, url: v.url },
    jobs: [
      {
        kind: "download",
        state: "running",
        stage: "Downloading source video",
        id: "job",
        created: new Date().toISOString(),
        progress: 10,
      },
    ],
    drafts: [],
    revisions: [],
  };
  await page.route("**/api/v1/projects", (r) =>
    r.request().method() === "POST" ? r.fulfill({ json: p }) : r.continue(),
  );
  await page.route("**/api/v1/projects/temporary/clip?*", (r) =>
    r.fulfill({ json: p.jobs[0] }),
  );
  await page.route("**/api/v1/projects/temporary", (r) =>
    r.fulfill({ json: p }),
  );
  await page.goto("/explore");
  await page
    .locator(".catalog .card")
    .getByRole("button", { name: "Get clips", exact: true })
    .click();
  await expect(page.getByText(/Downloading source video/)).toBeVisible();
  await expect(page.getByLabel("Select recording")).toHaveCount(0);
  await expect(page.getByText("Use this recording")).toHaveCount(0);
});
