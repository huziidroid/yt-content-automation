import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";

test("Confirm a file, save an edit, reload the preview and restore the project", async ({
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
  await page
    .getByRole("button", { name: "Generate clips", exact: true })
    .click();
  await page.waitForURL(/projects\/[a-f0-9]+$/);
  const url = page.url();
  await expect(page.locator(".draft video").first()).toBeVisible({
    timeout: 70000,
  });
  const first = page.locator(".draft").first();
  const details = first.getByRole("button", { name: /Clip details/ });
  await details.click();
  const dialog = page.getByRole("dialog", { name: "Clip details" });
  await expect(
    dialog.getByRole("button", { name: /Watch peak activity/ }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(details).toBeFocused();
  await expect(first.getByText("Add audience results")).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("auto.png") });
  const old = await first.locator("video").getAttribute("src");
  await first.getByText("Edit clip", { exact: true }).click();
  const canvas = page.getByRole("combobox", { name: "Canvas", exact: true });
  await canvas.click();
  await page.getByRole("option", { name: /1:1/ }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  const response = page.waitForResponse(
    (r) => r.url().endsWith("/revisions") && r.request().method() === "POST",
  );
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Save", exact: true })
    .click();
  expect((await response).ok()).toBeTruthy();
  await page.goto(url);
  await expect(first.getByText("Edited", { exact: true })).toBeVisible();
  await expect(first.locator("video")).toHaveAttribute("src", /clip\.mp4/, {
    timeout: 35000,
  });
  expect(await first.locator("video").getAttribute("src")).not.toBe(old);
  await first.locator("video").evaluate((v: HTMLVideoElement) => v.play());
  expect(
    await first
      .locator("video")
      .evaluate((v: HTMLVideoElement) => [v.videoWidth, v.videoHeight]),
  ).toEqual([360, 360]);
  await page.reload();
  await first.getByText("Edit clip", { exact: true }).click();
  await expect(canvas).toContainText("1:1");
  await page.goto(url);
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
test("Explore waits for explicit settings confirmation before any writes", async ({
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
  const writes: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/api/v1/"))
      writes.push(r.url());
  });
  await page.goto("/explore");
  await page
    .locator(".catalog .card")
    .getByRole("button", { name: "Get clips", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Clip settings" });
  for (const [name, value] of Object.entries({
    Processing: "Balanced",
    Content: "Auto-detect",
    "Spoken language": "Auto-detect",
    "Target length": "60 seconds",
    "Clip count": "Up to 3",
    Layout: "9:16 · Vertical",
    Framing: "Automatic",
    Captions: "Animated words",
    "Caption language": "Original speech",
    "Caption style": "Classic · clean sans",
  }))
    await expect(
      dialog.getByRole("combobox", { name, exact: true }),
    ).toContainText(value);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(writes).toEqual([]);
  await page
    .locator(".catalog .card")
    .getByRole("button", { name: "Get clips", exact: true })
    .click();
  await dialog.getByRole("combobox", { name: "Target length" }).click();
  await page.getByRole("option", { name: "45 seconds" }).click();
  expect(writes).toEqual([]);
  const sent = page.waitForRequest((r) => r.url().includes("/temporary/clip?"));
  await dialog.getByRole("button", { name: "Generate clips" }).click();
  expect((await sent).postDataJSON()).toMatchObject({
    length: 45,
    limit: 3,
    genre: "Auto",
    motion: "pop",
  });
  await expect(page.getByText(/Downloading source video/)).toBeVisible();
  expect(writes.filter((w) => w.includes("/temporary/clip?"))).toHaveLength(1);
  await expect(page.getByLabel("Select recording")).toHaveCount(0);
  await expect(page.getByText("Use this recording")).toHaveCount(0);
});

test("Pasted links and dropped files can be cancelled before upload or download", async ({
  page,
}) => {
  const writes: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/api/v1/"))
      writes.push(r.url());
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const url = page.getByLabel("Source link");
  await url.fill("https://youtu.be/abcdefghijk");
  await url.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Clip settings" });
  await expect(
    dialog.getByRole("button", { name: "Generate clips" }),
  ).toBeInViewport();
  await dialog.getByRole("combobox", { name: "Clip count" }).click();
  await page.getByRole("option", { name: "Up to 5" }).click();
  await expect(
    dialog.getByRole("combobox", { name: "Clip count" }),
  ).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("combobox", { name: "Clip count" }),
  ).toContainText("Up to 3");
  const files = await page.evaluateHandle(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(["test"], "cancel.mp4", { type: "video/mp4" }));
    return dt;
  });
  await page
    .locator(".create-box")
    .dispatchEvent("drop", { dataTransfer: files });
  await expect(dialog.getByText("cancel.mp4")).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(writes).toEqual([]);
});
