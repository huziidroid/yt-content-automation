import { test, expect } from "./workspace";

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
  const tab = (name: string) => dialog.getByRole("tab", { name }).click();
  const toggle = (name: string) => dialog.getByRole("switch", { name });
  await choose("Processing", "Studio · in-depth");
  await choose("Spoken language", "Hindi · Enhanced");
  await tab("Captions");
  await choose("Caption language", "Roman Hindi · Hinglish");
  await tab("Editing");
  await expect(toggle("Balance speech volume")).toBeChecked();
  await toggle("Join interrupted stories").click();
  await tab("Learning");
  const reviews = toggle("Your reviews");
  const watch = toggle("Watch data");
  await expect(reviews).toBeChecked();
  await expect(watch).toBeChecked();
  await watch.click();
  await expect(reviews).toBeChecked();
  await expect(watch).not.toBeChecked();
  await tab("Setup");
  await choose("Content", "Music");
  await expect(dialog.getByRole("tab", { name: "Captions" })).toHaveCount(0);
  await tab("Editing");
  await expect(toggle("Balance speech volume")).toHaveCount(0);
  await tab("Setup");
  await choose("Content", "Gaming");
  await choose("Processing", "Fast · skip deep analysis");
  await tab("Editing");
  await expect(toggle("Balance speech volume")).not.toBeChecked();
  await expect(toggle("Analyze scenes")).toBeDisabled();
  await tab("Learning");
  await expect(reviews).toBeChecked();
  await expect(watch).not.toBeChecked();
  await dialog.getByRole("button", { name: "Reset" }).click();
  await expect(watch).toBeChecked();
  await expect(dialog.getByText(/After 12 matching recordings/)).toBeVisible();
  for (const name of ["Setup", "Learning", "Editing", "Captions"]) {
    await tab(name);
    expect(
      await dialog
        .getByRole("tabpanel")
        .evaluate((e) => e.scrollWidth - e.clientWidth),
    ).toBeLessThanOrEqual(1);
    await expect(dialog.getByRole("button", { name: "Done" })).toBeInViewport();
  }
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});

test("A clip generation explains its own local model status", async ({
  page,
}) => {
  const id = "8".repeat(32);
  let language = "hi";
  let changed = false;
  await page.route("**/api/v1/projects/" + id, (route) =>
    route.fulfill({
      json: {
        id,
        title: "Test recording",
        media: { duration: 60, playback: "fixture.mp4", cover: "fixture.jpg" },
        drafts: [],
        revisions: [],
        jobs: [
          {
            id: "latest",
            kind: "clip",
            state: "done",
            result: {
              rankLanguage: language,
              watchRanking: { ready: changed, changed: false },
              localRanker: {
                recordings: changed ? 13 : 5,
                minimum: 12,
                ready: changed,
                changed,
              },
            },
          },
        ],
      },
    }),
  );
  await page.goto("/projects/" + id);
  await expect(page.getByText(/5 of 12 matching/)).toBeVisible();
  changed = true;
  await page.reload();
  await expect(page.getByText(/moved a closely matched clip/)).toBeVisible();
  await expect(page.getByText(/Watch data didn’t change/)).toBeVisible();
  changed = false;
  language = "auto";
  await page.reload();
  await expect(page.getByText(/Language unclear/)).toBeVisible();
  await expect(page.getByText(/5 of 12 matching/)).toHaveCount(0);
});
