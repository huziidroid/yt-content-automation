import { test, expect } from "@playwright/test";

test("Preview a public score on a silent draft without changing the project", async ({
  page,
}) => {
  const id = process.env.STUDIO_SOUND_PROJECT;
  test.skip(!id, "Use a local picture-only benchmark with completed previews");
  await page.goto("/projects/" + id);
  await expect(
    page.getByRole("heading", { name: "No original sound" }),
  ).toBeVisible();
  await page.getByText("Edit clip", { exact: true }).first().click();
  await page.getByRole("button", { name: "Sound & voiceover" }).click();
  await page.getByRole("combobox", { name: "Background music" }).click();
  await page.getByRole("option", { name: /Soft keys/ }).click();
  await page.getByRole("switch", { name: "Opening sweep effect" }).click();
  await page.getByRole("button", { name: /Preview first/ }).click();
  const player = page.getByLabel("Mix preview");
  await expect(player).toBeVisible({ timeout: 10000 });
  await expect
    .poll(() => player.evaluate((a: HTMLAudioElement) => a.readyState))
    .toBeGreaterThan(0);
  await page.getByRole("switch", { name: "Opening sweep effect" }).click();
  await expect(player).not.toBeAttached();
  let release!: () => void;
  const resume = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/sound/narration", async (route) => {
    await resume;
    await route.continue();
  });
  await page.getByLabel("Voiceover script").fill("A short local voiceover.");
  await page.getByRole("button", { name: "Create voiceover" }).click();
  const exportButton = page.getByRole("button", {
    name: "Export",
    exact: true,
  });
  try {
    await expect(exportButton).toBeDisabled();
    await page
      .getByLabel("Opening headline", { exact: true })
      .fill("A late edit");
  } finally {
    release();
  }
  await expect(exportButton).toBeEnabled();
  await expect(page.getByLabel("Voiceover", { exact: true })).toBeVisible();
  await expect(
    page.getByLabel("Opening headline", { exact: true }),
  ).toHaveValue("A late edit");
  await exportButton.click();
  await expect(page.getByLabel("Export voiceover")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 840 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
