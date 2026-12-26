import { expect, test } from "./workspace";

test("Cancel, change clip settings, return during processing and verify English output", async ({
  page,
  request,
}, info) => {
  const fixture = process.env.STUDIO_LOOP_PROJECT;
  test.skip(
    !fixture,
    "Requires a local Hindi interview with a repeating 55-second section.",
  );
  const api = request;
  const base = "/api/v1/projects/";
  const original = await (await api.get(base + fixture)).json();
  const project = await (
    await api.post("/api/v1/projects", {
      data: { title: "Studio test · Repeat detection " + Date.now() },
    })
  ).json();
  const path = base + project.id;
  const detail = async () => await (await api.get(path)).json();
  const choose = async (name: string, option: string) => {
    await page.getByRole("combobox", { name, exact: true }).click();
    await page.getByRole("option", { name: option, exact: true }).click();
  };
  try {
    expect(
      (await api.post(path + "/attach/" + original.asset)).ok(),
    ).toBeTruthy();
    await page.goto("/projects/" + project.id);
    const generate = page.getByRole("button", {
      name: "Generate clips",
      exact: true,
    });
    await generate.click();
    await page
      .getByRole("button", { name: "Cancel", exact: true })
      .first()
      .click();
    await expect
      .poll(async () => (await detail()).generation.state)
      .toBe("cancelled");
    await choose("Content", "Comedy");
    await choose("Spoken language", "Hindi · Enhanced");
    await choose("Caption language", "English translation");
    await choose("Clip count", "Up to 5");
    await choose("Target length", "60 seconds");
    await choose("Framing", "Blurred background");
    await generate.click();
    await expect
      .poll(async () => (await detail()).generation.options.limit)
      .toBe(5);
    await page.goto("/projects");
    await page.goto("/projects/" + project.id);
    await expect(page.locator(".run-summary")).toContainText("Comedy");
    await expect(page.locator(".run-summary")).toContainText(
      "English captions",
    );
    await expect
      .poll(async () => (await detail()).generation.state, { timeout: 90000 })
      .toBe("done");
    await page.reload();
    await page
      .getByRole("button", { name: "Original video & clip settings" })
      .click();
    for (const [name, value] of [
      ["Content", "Comedy"],
      ["Spoken language", "Hindi"],
      ["Caption language", "English translation"],
      ["Target length", "60 seconds"],
      ["Clip count", "Up to 5"],
      ["Framing", "Blurred background"],
    ]) {
      await expect(
        page.getByRole("combobox", { name, exact: true }),
      ).toContainText(value);
    }
    const result = await detail();
    expect(result.media.loopSeconds).toBeCloseTo(55.45);
    expect(result.drafts.length).toBeGreaterThan(0);
    expect(result.drafts.length).toBeLessThan(5);
    const cues = await (
      await api.get(path + "/transcript?job=" + result.generation.id)
    ).json();
    expect(cues.length).toBeGreaterThan(5);
    expect(cues.map((c: { text: string }) => c.text).join(" ")).not.toMatch(
      /[\u0900-\u097f]/,
    );
    for (const d of result.drafts) {
      expect(d.info.end).toBeLessThanOrEqual(55.46);
      expect(d.info.captionLanguage).toBe("en");
    }
    await page.goto("/projects/" + fixture);
    await expect(page.getByText(/This source repeats/)).toBeVisible();
    if (process.env.STUDIO_YOUTUBE_PROJECT)
      await page.goto("/projects/" + process.env.STUDIO_YOUTUBE_PROJECT);
    await expect(page.locator(".yt-counters")).toContainText("views");
    await expect(page.getByText("Add audience results")).toHaveCount(0);
    await page.screenshot({ path: info.outputPath("source.png") });
    await page.goto("/explore");
    await expect(page.getByRole("tab", { name: "YouTube" })).toBeVisible();
    await expect(page.getByText("Tracking", { exact: true })).toHaveCount(0);
    await page.setViewportSize({ width: 390, height: 840 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(390);
  } finally {
    const p = await detail();
    for (const j of p.jobs ?? [])
      if (["running", "queued"].includes(j.state))
        await api.post("/api/v1/jobs/" + j.id + "/cancel");
    await api.delete(path);
  }
});
