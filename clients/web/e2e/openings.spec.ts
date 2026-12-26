import { expect, test } from "@playwright/test";

test("Quick settings and the dialog edit the same clip request", async ({
  page,
}) => {
  await page.goto("/");
  const length = page.getByRole("combobox", { name: "Target length" });
  await length.click();
  await page.getByRole("option", { name: "45 seconds", exact: true }).click();
  const settings = page.getByRole("button", { name: "Clip settings" });
  await settings.click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("combobox", { name: "Target length" }),
  ).toHaveText("45 seconds");
  await dialog.getByRole("combobox", { name: "Layout" }).click();
  await page.getByRole("option", { name: /Square/ }).click();
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(settings).toBeFocused();
  await expect(page.getByRole("combobox", { name: "Layout" })).toContainText(
    "Square",
  );
});

test("Try a real opening, restore the original, undo the change", async ({
  page,
}) => {
  const project = process.env.STUDIO_OPENINGS_PROJECT;
  test.skip(!project, "Supply a test project with multiple sentence starts.");
  const path = "/projects/" + project;
  await page.goto(path);
  await page
    .getByRole("button", { name: /Clip details/ })
    .first()
    .click();
  await page.getByRole("tab", { name: "Openings" }).click();
  await page.getByRole("link", { name: "Try another opening" }).first().click();
  const opening = page.getByRole("combobox", { name: "Opening", exact: true });
  const start = page.locator(".bounds [role=slider]").first();
  await expect(opening).toContainText("Original");
  await expect(opening).toBeFocused();
  const original = (await start.getAttribute("aria-valuenow"))!;
  await opening.click();
  await page.getByRole("option").nth(1).click();
  const alt = (await start.getAttribute("aria-valuenow"))!;
  expect(+alt).toBeGreaterThan(+original);
  await opening.click();
  await page.getByRole("option", { name: /Original/ }).click();
  await expect(start).toHaveAttribute("aria-valuenow", original);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(start).toHaveAttribute("aria-valuenow", alt);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(1440);
});
