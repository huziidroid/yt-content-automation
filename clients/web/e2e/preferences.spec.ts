import { test, expect } from "@playwright/test";

test("Studio options keep speech processing separate from visual-only sources", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Clip settings" }).click();
  const dialog = page.getByRole("dialog");
  async function choose(name: string, option: string) {
    await dialog.getByRole("combobox", { name, exact: true }).click();
    await page.getByRole("option", { name: option, exact: true }).click();
  }
  await choose("Processing", "Studio · in-depth");
  await expect(
    dialog.getByRole("switch", { name: "Balance speech volume" }),
  ).toBeChecked();
  await choose("Spoken language", "Hindi · Enhanced");
  await choose("Caption language", "Roman Hindi · Hinglish");
  await dialog
    .getByRole("switch", { name: "Join interrupted stories" })
    .click();
  const preferences = dialog.getByRole("button", {
    name: "Selection preferences",
  });
  await preferences.press("Space");
  await dialog
    .getByRole("switch", { name: "Learn from Keep and Reject" })
    .click();
  await choose("Content", "Music");
  await expect(
    dialog.getByRole("switch", { name: "Balance speech volume" }),
  ).toHaveCount(0);
  await choose("Content", "Gaming");
  await expect(
    dialog.getByRole("switch", { name: "Balance speech volume" }),
  ).not.toBeChecked();
  await expect(
    dialog.getByRole("switch", { name: "Learn from Keep and Reject" }),
  ).toBeChecked();
  await choose("Processing", "Fast · skip deep analysis");
  await expect(
    dialog.getByRole("switch", { name: /Analyze scenes/ }),
  ).toBeDisabled();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
