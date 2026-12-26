import { test, expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

async function select(page: Page, name: string, option: string | RegExp) {
  const scope = (await page.getByRole("dialog").isVisible())
    ? page.getByRole("dialog")
    : page;
  await scope.getByRole("combobox", { name, exact: true }).click();
  await page.getByRole("option", { name: option }).click();
}

test("Source error, project menu and keyboard recovery", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Source link").fill("bad link");
  await page.getByRole("button", { name: /Get (streaming )?clips/ }).click();
  await expect(page.getByRole("alert")).toContainText("YouTube");
  const actions = page.getByRole("button", { name: /Actions for/ }).first();
  await actions.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("menuitem", { name: "Open project" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(actions).toBeFocused();
});

test("Live YouTube pilot through ten local clips and verified download", async ({
  page,
}, testInfo) => {
  test.skip(
    !process.env.STUDIO_PILOT,
    "Opt in with the licensed, imported interview fixture.",
  );
  test.setTimeout(360000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.getByRole("button", { name: "Clip settings" }).click();
  await select(page, "Target length", "20 seconds");
  await select(page, "Clip count", "Up to 10");
  await select(page, "Spoken language", "English");
  await page.getByRole("button", { name: "Done" }).click();
  const start = Date.now();
  const prior = await (await page.request.get("/api/v1/jobs")).json();
  await page.getByLabel("Source link").fill("https://youtu.be/1EQ7PzTgEMY");
  await page.getByRole("button", { name: /Get (streaming )?clips/ }).click();
  await page
    .getByRole("button", { name: "Generate clips", exact: true })
    .click();
  await page.waitForURL(/\/projects\/[a-f0-9]+$/, { timeout: 20000 });
  await expect(
    page.getByRole("heading", { level: 1, name: /Backroom Comics/ }),
  ).toBeVisible({ timeout: 20000 });
  const path = page.url().split("/projects/")[1];
  const project = async () =>
    (await page.request.get("/api/v1/projects/" + path)).json();
  const before = await project();
  expect(before.origin.info.duration).toBeGreaterThan(590);
  await expect(page.getByLabel("Select recording")).toHaveCount(0);
  await expect(page.locator(".run-config")).toBeAttached({ timeout: 180000 });
  expect((await project()).media.duration).toBeCloseTo(596, -1);
  await page.getByRole("button", { name: "Project details" }).click();
  await select(page, "Source permissions", "Licensed for editing");
  await page
    .getByLabel("Attribution")
    .fill(
      "Spencer Fornaciari · CC BY 3.0 · https://youtu.be/1EQ7PzTgEMY · excerpt, cropped and captioned",
    );
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const job = (await project()).jobs.find(
    (j: { kind: string }) => j.kind === "clip",
  );
  expect(job.id).toBeTruthy();
  expect(prior.some((j: { id: string }) => j.id === job.id)).toBe(false);
  await expect(page.locator(".job [role=progressbar]").first()).toBeVisible({
    timeout: 10000,
  });
  await expect
    .poll(
      async () =>
        (await project()).jobs.find((j: { id: string }) => j.id === job.id)
          .state,
      { timeout: 255000, intervals: [1500] },
    )
    .toBe("done");
  const data = await project();
  const clips = data.drafts
    .filter((d: { job: string }) => d.job === job.id)
    .map((d: { info: any }) => d.info);
  console.log(
    "Generation",
    path,
    job.id,
    clips.length,
    (Date.now() - start) / 1000,
  );
  expect(clips).toHaveLength(10);
  for (const clip of clips) {
    expect(clip.captions).toBe("word");
    expect(clip.motion).toBe("pop");
    expect(clip.end).toBeLessThanOrEqual(data.media.duration);
    expect(clip.start).toBeGreaterThanOrEqual(0);
    expect(clip.end - clip.start).toBeGreaterThan(7);
    for (const other of clips)
      if (clip !== other)
        expect(
          Math.min(clip.end, other.end) - Math.max(clip.start, other.start),
        ).toBeLessThanOrEqual(2);
  }
  expect(
    clips.some((c: { note: string }) => c.note.includes("Estimated speaker")),
  ).toBe(true);
  await expect(page.locator('.draft video[src*="' + job.id + '"]')).toHaveCount(
    10,
    { timeout: 12000 },
  );
  const top = page.locator(".draft").first();
  await expect(top.locator("h3")).toHaveText(
    clips.find((clip: { editorialOrder: number }) => clip.editorialOrder === 1)
      .title,
  );
  await top.locator("video").evaluate(async (v: HTMLVideoElement) => {
    v.muted = true;
    await v.play();
  });
  await expect
    .poll(() =>
      top.locator("video").evaluate((v: HTMLVideoElement) => v.currentTime),
    )
    .toBeGreaterThan(0.1);
  await top.getByRole("button", { name: "keep", exact: true }).click();
  await page.getByRole("radio", { name: "Kept · 1" }).click();
  await expect(page.locator(".draft")).toHaveCount(1);
  await top.getByRole("button", { name: /Clip details/ }).click();
  await page
    .getByRole("dialog", { name: "Clip details" })
    .getByText("Watch in context")
    .click();
  await expect
    .poll(() =>
      top.locator("video").evaluate((v: HTMLVideoElement) => v.paused),
    )
    .toBe(true);
  await page.screenshot({ path: testInfo.outputPath("review.png") });
  await top.getByText("Edit clip").click();
  await expect(
    page.getByRole("combobox", { name: "Captions", exact: true }),
  ).toContainText("Highlight words");
  await expect(page.getByRole("combobox", { name: "Framing" })).toContainText(
    clips.find((clip: { editorialOrder: number }) => clip.editorialOrder === 1)
      .layout === "fill"
      ? "Fill and crop"
      : "Stack two speakers",
  );
  await expect
    .poll(() =>
      page
        .locator(".screen video")
        .evaluate((v: HTMLVideoElement) => v.readyState),
    )
    .toBeGreaterThan(1);
  await page.getByRole("button", { name: "Keyboard shortcuts" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator("h3").filter({ hasText: "Inspector" }).click();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("i");
  await page.keyboard.press("Meta+z");
  await page.screenshot({ path: testInfo.outputPath("editor.png") });
  const draft = data.drafts.find(
    (d: { id: string }) =>
      d.id === new URL(page.url()).searchParams.get("draft"),
  ).info;
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByLabel("Name")
    .fill("Verified portrait · " + job.id.slice(0, 8));
  const exporting = page.waitForResponse(
    (r) => r.url().endsWith("/export") && r.request().method() === "POST",
  );
  const renderStart = Date.now();
  await page.getByRole("button", { name: "Start export" }).click();
  const result = await (await exporting).json();
  expect(result.id).toBeTruthy();
  const link = page
    .locator('.job a[href*="' + result.id + '"]')
    .filter({ hasText: "MP4" });
  await expect(link).toBeVisible({ timeout: 65000 });
  const file = testInfo.outputPath("download.mp4");
  const download = page.waitForEvent("download");
  await link.click();
  await (await download).saveAs(file);
  const meta = JSON.parse(
    execFileSync(
      "ffprobe",
      ["-v", "error", "-show_streams", "-of", "json", file],
      { encoding: "utf8" },
    ),
  );
  const [video, audio] = meta.streams;
  expect(video).toMatchObject({
    codec_name: "h264",
    width: 1080,
    height: 1920,
  });
  expect(audio.codec_name).toBe("aac");
  expect(Math.abs(+video.duration - (draft.end - draft.start))).toBeLessThan(
    0.06,
  );
  expect(Math.abs(+audio.duration - +video.duration)).toBeLessThan(0.09);
  console.log(
    "Export",
    result.id,
    video.duration,
    audio.duration,
    (Date.now() - renderStart) / 1000,
  );
  writeFileSync(
    testInfo.outputPath("review.json"),
    JSON.stringify({ path, job: job.id, clips, exportId: result.id }),
  );
  expect(errors).toEqual([]);
});

test("Recover from unavailable settings and validate local connection errors", async ({
  page,
}) => {
  await page.route("**/api/v1/status", (route) =>
    route.fulfill({ status: 503, json: { detail: "Offline" } }),
  );
  await page.goto("/settings#youtube");
  await expect(page.getByRole("alert")).toContainText("local API");
  await page.unroute("**/api/v1/status");
  await page.getByRole("button", { name: "Retry" }).click();
  const form = page.locator("#youtube");
  await expect(form).toBeInViewport();
  await form.locator("input").fill("invalid");
  await form.getByRole("button").click();
  await expect(form.getByRole("alert")).toContainText("API key");
});

test("Live YouTube search, dropdown navigation and phone layouts", async ({
  page,
}, testInfo) => {
  test.skip(!process.env.STUDIO_PILOT, "Requires a connected local studio.");
  await page.goto("/explore");
  await expect(
    page.getByRole("tab", { name: "YouTube", exact: true }),
  ).toHaveAttribute("aria-selected", "true");
  await page.getByRole("combobox", { name: "Region" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("listbox")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("combobox", { name: "Region" })).toBeFocused();
  const results = page.waitForResponse((r) =>
    r.url().includes("provider=youtube&q=storytelling"),
  );

  await page.getByLabel("Find a video or creator").fill("storytelling");
  expect((await results).ok()).toBeTruthy();
  await expect(page.locator(".catalog .card").first()).toBeVisible({
    timeout: 25000,
  });
  await page.setViewportSize({ width: 390, height: 840 });
  const check = async (name: string) => {
    await page.screenshot({ path: testInfo.outputPath(name + ".png") });
    expect
      .soft(
        await page.evaluate(() => document.documentElement.scrollWidth),
        name,
      )
      .toBeLessThanOrEqual(390);
  };
  await check("discover");
  await page.goto("/projects");
  await page
    .getByText(/Backroom Comics Podcast|The art of storytelling/)
    .first()
    .click();
  const settings = page.getByRole("button", {
    name: "Original video & clip settings",
  });
  await settings.press("Enter");
  await expect(settings).toHaveAttribute("aria-expanded", "true");
  await settings.press("Space");
  await expect(settings).toHaveAttribute("aria-expanded", "false");
  await expect(settings).toBeFocused();
  await settings.click();
  await expect(
    page.getByRole("combobox", { name: "Clip count" }),
  ).toBeVisible();
  await check("review");
  await page.getByText("Edit clip", { exact: true }).first().click();
  await expect(page.getByRole("combobox", { name: "Canvas" })).toBeVisible();
  await expect(page.locator(".buffer")).toHaveCount(0);
  await select(page, "Framing", "Stack two speakers");
  await expect(page.locator(".screen canvas")).toBeVisible();
  await select(page, "Framing", "Blurred background");
  await expect(page.locator(".screen canvas")).toBeVisible();
  await check("edit");
  await page.goto("/queue");
  await page.getByRole("radio", { name: /Completed ·/ }).click();
  await expect(page.locator(".job").first()).toBeVisible();
  await check("queue");
  for (const route of [
    "",
    "projects",
    "saved",
    "templates",
    "models",
    "settings",
  ]) {
    await page.goto("/" + route);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await check(route || "home");
  }
});
