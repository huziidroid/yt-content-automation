import { test, expect } from "@playwright/test";

test("Compare rendered openings and carry the selection into the editor", async ({
  page,
}) => {
  const id = process.env.STUDIO_OPENING_PROJECT;
  test.skip(
    !id,
    "Requires a local clip with two rendered openings and the second recommended",
  );
  await page.goto("/projects/" + id);
  const card = page.locator("article.draft").first();
  const original = card.locator("video").first();
  await original.evaluate((v: HTMLVideoElement) => {
    v.muted = true;
    return v.play();
  });
  await card.getByRole("button", { name: /Clip details/ }).click();
  const dialog = page.getByRole("dialog", { name: "Clip details" });
  await dialog.getByRole("tab", { name: "Openings" }).click();
  await dialog.getByRole("button", { name: /^B ·/ }).click();
  const player = dialog.getByLabel("Opening preview");
  await expect(player).toBeVisible();
  await expect
    .poll(() => player.evaluate((el: HTMLVideoElement) => el.readyState))
    .toBeGreaterThan(1);
  await expect
    .poll(() => original.evaluate((v: HTMLVideoElement) => v.paused))
    .toBe(true);
  const link = dialog.getByRole("link", { name: /Use this opening/ });
  const start = Number(
    new URL(
      await link.evaluate((a: HTMLAnchorElement) => a.href),
    ).searchParams.get("opening"),
  );
  await link.click();
  await expect(
    page.getByRole("combobox", { name: "Opening", exact: true }),
  ).toContainText("Recommended");
  await expect
    .poll(() =>
      page
        .locator(".screen video")
        .evaluate(
          (v: HTMLVideoElement, s: number) => Math.abs(v.currentTime - s),
          start,
        ),
    )
    .toBeLessThan(0.15);
  await page.getByRole("button", { name: "Sound & voiceover" }).click();
  await page.getByRole("combobox", { name: "Background music" }).click();
  await page.getByRole("option", { name: /Grieg/ }).click();
  await expect(page.getByRole("link", { name: /1888/ })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 840 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});

test("Clip details keep analysis off the card and return to the source", async ({
  page,
}) => {
  const id = process.env.STUDIO_OPENING_PROJECT;
  test.skip(!id, "Requires a completed local project with rendered openings");
  await page.goto("/projects/" + id);
  const card = page.locator("article.draft").first();
  const trigger = card.getByRole("button", { name: /Clip details/ });
  const dialog = page.getByRole("dialog", { name: "Clip details" });
  await expect(card.getByText("Why this moment?")).toHaveCount(0);
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: width === 320 ? 568 : 850 });
    await trigger.click();
    await expect(
      dialog.getByRole("heading", { name: "Why this moment?" }),
    ).toBeVisible();
    for (const name of ["Overview", "Openings", "Production"]) {
      await dialog.getByRole("tab", { name }).click();
      const panel = dialog.getByRole("tabpanel");
      await expect(panel).toBeVisible();
      expect(await panel.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(
        true,
      );
      await expect(dialog.getByText("Watch in context")).toBeInViewport();
    }
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
  }
  await trigger.click();
  await dialog.getByText("Watch in context").click();
  await expect(dialog).toHaveCount(0);
  const source = page.locator(".split video").first();
  await expect(source).toBeFocused();
  await expect
    .poll(() => source.evaluate((el: HTMLVideoElement) => el.paused))
    .toBe(false);
});

test("Copy a clip post and download its matching thumbnail", async ({
  page,
  context,
}) => {
  const id = process.env.STUDIO_POST_PROJECT;
  test.skip(!id, "Requires generated clip posts");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/projects/" + id);
  const cards = page.locator("article.draft");
  await cards.first().waitFor();
  const posters = new Set<string>();
  for (const card of await cards.all()) {
    const poster = (await card
      .locator("video")
      .first()
      .getAttribute("poster"))!;
    expect(poster).toMatch(/-poster\.jpg$/);
    expect(posters.has(poster)).toBe(false);
    posters.add(poster);
    const title = await card.locator("h3").innerText();
    const play = card.getByRole("button", { name: "Play clip · " + title });
    const video = card.locator("video").first();
    await video.evaluate((el: HTMLVideoElement) => {
      el.muted = true;
    });
    await play.click();
    await expect
      .poll(() =>
        video.evaluate(
          (el: HTMLVideoElement) => el.controls && el.currentTime > 0,
        ),
      )
      .toBe(true);
    await card.getByRole("button", { name: /Clip details/ }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("tab", { name: "Post", exact: true }).click();
    const panel = dialog.getByRole("tabpanel");
    for (const width of [1440, 390, 320]) {
      await page.setViewportSize({ width, height: 790 });
      for (const selector of [dialog.getByRole("tablist"), panel]) {
        expect(
          await selector.evaluate((el) => el.scrollWidth <= el.clientWidth),
        ).toBe(true);
      }
    }
    await expect(
      panel.getByRole("heading", { name: title, exact: true }),
    ).toBeVisible();
    const caption = await panel.locator(".post-copy p").innerText();
    expect(caption.length).toBeGreaterThan(12);
    for (const [key, text] of [
      ["title", title],
      ["caption", caption],
    ]) {
      await panel.getByRole("button", { name: "Copy " + key }).click();
      await expect(panel.getByRole("status")).toContainText("copied");
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
        text,
      );
    }
    await expect
      .poll(() =>
        panel
          .locator("img")
          .evaluate((el: HTMLImageElement) => el.naturalWidth),
      )
      .toBe(1080);
    const download = page.waitForEvent("download");
    await panel.getByRole("link", { name: "Save thumbnail" }).click();
    expect((await download).suggestedFilename()).toBe(
      poster.split("/").pop()!.replace("-poster", "-cover"),
    );
    await page.keyboard.press("Escape");
  }
});

test("Compare titles, switch captions and remember a creator voice", async ({
  page,
  request,
}) => {
  const id = process.env.STUDIO_POST_PROJECT;
  test.skip(!id, "Requires a project with ranked posts");
  const profile = "Trial " + Date.now();
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/projects/" + id);
  await page
    .locator("article.draft")
    .first()
    .getByRole("button", { name: /Clip details/ })
    .click();
  const dialog = page.getByRole("dialog");
  const post = dialog.getByRole("tab", { name: "Post", exact: true });
  await post.click();
  const first = await dialog.locator(".platform-caption").innerText();
  await dialog.getByRole("button", { name: "Teach a creator voice" }).click();
  await dialog.getByLabel("Creator name").fill(profile);
  const title = dialog.getByLabel("Example title");
  await title.fill("How did the race end?");
  await dialog.getByRole("combobox", { name: "Ranked titles" }).click();
  await page.getByRole("option").nth(1).click();
  const captions = new Set([first]);
  for (const name of ["Instagram Reels", "TikTok"]) {
    await dialog.getByRole("combobox", { name: "Platform" }).click();
    await page.getByRole("option", { name }).click();
    captions.add(await dialog.locator(".platform-caption").innerText());
  }
  expect(captions.size).toBe(3);
  await dialog.getByRole("tab", { name: "Overview" }).click();
  await post.click();
  await expect(title).toHaveValue("How did the race end?");
  await dialog
    .getByLabel("Example caption")
    .fill("Did you see the final turn?\nWhat a finish!");
  await dialog.getByText("Arcade", { exact: true }).click();
  try {
    await dialog.getByRole("button", { name: "Save example" }).click();
    await expect(
      dialog.getByText(/Select this voice in Clip settings/),
    ).toBeVisible();
    const voices = await (await request.get("/api/v1/creator-voices")).json();
    expect(
      voices.find((v: { name: string }) => v.name === profile),
    ).toMatchObject({
      count: 1,
      cover: "arcade",
      question: true,
      direct: true,
    });
    await page.setViewportSize({ width: 320, height: 650 });
    await dialog.getByRole("button", { name: "Remove voice" }).click();
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeVisible();
    await dialog.getByRole("button", { name: "Confirm removal" }).click();
    await expect(dialog.getByText(/Voice removed/)).toBeVisible();
  } finally {
    await request.delete("/api/v1/creator-voices", {
      params: { name: profile },
    });
  }
});
