import { test, expect } from "@playwright/test";

test("Open a local recording, choose a clip, adjust it and export a named revision", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "127.0.0.1"
      ? route.continue()
      : route.abort(),
  );
  await page.goto("/projects");
  await expect(page.locator(".card").first()).toBeVisible();
  await page
    .getByText(
      process.env.STUDIO_INTERVIEW_TITLE || "The art of storytelling",
      { exact: true },
    )
    .first()
    .click();
  await expect(page.locator(".run-config")).toBeAttached();
  await page.getByText("Edit clip", { exact: true }).first().click();
  await expect(page.locator(".lines button").first()).toBeVisible();
  await expect
    .poll(() =>
      page.locator("video").evaluate((v: HTMLVideoElement) => v.readyState),
    )
    .toBeGreaterThan(0);
  const captions = page.getByRole("combobox", {
    name: "Captions",
    exact: true,
  });
  const initial = await captions.textContent();
  for (const [name, option] of [
    ["Caption style", "Editorial · serif"],
    ["Canvas", "4:5"],
    ["Framing", "Fill and crop"],
    ["Captions", "Separate SRT file"],
  ]) {
    await page.getByRole("combobox", { name, exact: true }).click();
    await page.getByRole("option", { name: option }).click();
  }
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(captions).toHaveText(initial!);
  await page.getByRole("button", { name: "Redo" }).click();
  const zoom = page.getByRole("switch", { name: /Slow zoom in/ });
  if (!(await zoom.isChecked())) await zoom.click();
  await expect(zoom).toBeChecked();
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByLabel("Name")
    .fill("Podcast · export check " + Date.now());
  const revision = page.waitForRequest(
    (r) => r.url().endsWith("/revisions") && r.method() === "POST",
  );
  const submitted = page.waitForResponse(
    (r) => r.url().endsWith("/export") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Start export" }).click();
  expect((await revision).postDataJSON().edit.pushIn).toBe(true);
  const { id } = await (await submitted).json();
  expect(id).toBeTruthy();
  await expect(page.getByText("Processing queue")).toBeVisible({
    timeout: 8000,
  });
  const item = page
    .locator(".job")
    .filter({ has: page.locator('a[href*="' + id + '"]') })
    .first();
  await expect(item.getByText("MP4")).toBeVisible({ timeout: 55000 });
  await expect(item.getByText("SRT")).toBeVisible();
  expect(errors).toEqual([]);
});

test("Browse discovery, navigate and inspect status", async ({ page }) => {
  await page.goto("/explore");
  await expect(page.locator(".catalog .card").first()).toBeVisible({
    timeout: 35000,
  });
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByRole("tab", { name: "System", exact: true }).click();
  await expect(page.getByText("Apple M3 Pro")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 840 });
  await page.goto("/");
  await expect(page.getByText("Recent projects")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});

test("Import corrected SRT and undo without an upload", async ({ page }) => {
  await page.goto("/projects");
  await page
    .getByText(process.env.STUDIO_HINDI_TITLE || "Remo D’Souza on dance", {
      exact: true,
    })
    .click();
  await expect(page.locator(".run-config")).toBeAttached();
  if (!(await page.getByText("Trim manually", { exact: true }).isVisible()))
    await page
      .getByRole("button", { name: "Original video & clip settings" })
      .click();
  await page.getByText("Trim manually", { exact: true }).click();
  await page.getByLabel("Import source subtitles").setInputFiles({
    name: "review.srt",
    mimeType: "application/x-subrip",
    buffer: Buffer.from(
      "1\n00:00:02,000 --> 00:00:05,000\nCorrected subtitle\n",
    ),
  });
  await expect(page.getByText("Corrected subtitle")).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("Corrected subtitle")).not.toBeVisible();
});
