import { expect, test, type Page } from "./workspace";

function batch(first: number, nextCursor: string | null, duration = 60) {
  return {
    items: Array.from({ length: 24 }, (_, i) => ({
      title: "Video " + (first + i),
      creator: "Channel",
      url:
        "https://www.youtube.com/watch?v=" +
        String(first + i).padStart(11, "0"),
      date: "2026-01-01",
      duration,
    })),
    updated: new Date().toISOString(),
    nextCursor,
  };
}

async function start(page: Page) {
  await page.route("**/api/v1/status", (r) =>
    r.fulfill({
      json: {
        niche: {
          id: process.env.STUDIO_TEST_NICHE,
          name: "Test",
          profile: { category: "Custom" },
        },
        youtube: true,
        worker: true,
        memory: { percent: 40 },
        settings: {},
      },
    }),
  );
  await page.goto("/explore");
  await expect(page.locator(".catalog .card")).toHaveCount(24);
}

async function bottom(page: Page) {
  await page.evaluate(() =>
    window.scrollTo(0, document.documentElement.scrollHeight),
  );
}

test("Explore appends unique videos, stops repeated cursors and resets on search", async ({
  page,
}) => {
  const calls: string[] = [];
  await page.route("**/api/v1/explore?*", (r) => {
    const params = new URL(r.request().url()).searchParams;
    const cursor = params.get("cursor") || "";
    calls.push(cursor);
    return r.fulfill({
      json: params.get("q") ? batch(100, null) : batch(cursor ? 24 : 1, "a+/="),
    });
  });
  await start(page);
  expect(calls).toEqual([""]);
  await bottom(page);
  await expect(page.locator(".catalog .card")).toHaveCount(47);
  expect(calls).toEqual(["", "a+/="]);
  await page.getByRole("button", { name: "Back to top" }).click();
  const input = page.getByRole("searchbox", {
    name: "Find a video or creator",
  });
  await input.fill("game");
  await input.press("Enter");
  await expect(page.locator(".catalog h3").first()).toHaveText("Video 100");
  await expect(page.locator(".catalog .card")).toHaveCount(24);
  expect(calls).toEqual(["", "a+/=", ""]);
});

test("Explore keeps results on errors, retries and restarts an expired page", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  let attempt = 0;
  await page.route("**/api/v1/explore?*", (r) => {
    if (!new URL(r.request().url()).searchParams.has("cursor"))
      return r.fulfill({ json: attempt ? batch(40, null) : batch(1, "next") });
    return r.fulfill({
      status: ++attempt === 1 ? 503 : 410,
      json: { detail: "These results expired." },
    });
  });
  await start(page);
  await bottom(page);
  await expect(page.getByText(/video source is unavailable/)).toBeVisible();
  await expect(page.locator(".catalog .card")).toHaveCount(24);
  await page.getByRole("button", { name: "Retry" }).click();
  await page.getByRole("button", { name: "Restart results" }).click();
  await expect(page.locator(".catalog h3").first()).toHaveText("Video 40");
  expect(attempt).toEqual(2);
});

test("Explore avoids a loop with sparse filters and keeps manual loading available", async ({
  page,
}) => {
  await page.route("**/api/v1/explore?*", (r) => {
    const p = Number(
      new URL(r.request().url()).searchParams.get("cursor") || 1,
    );
    return r.fulfill({
      json: batch(p * 24, p === 3 ? null : String(p + 1), p === 3 ? 1300 : 60),
    });
  });
  await start(page);
  const filteredPage = page.waitForResponse((r) =>
    r.url().includes("cursor=2"),
  );
  await page.getByRole("combobox", { name: "Duration" }).click();
  await page.getByRole("option", { name: "20+ min" }).click();
  await filteredPage;
  await expect(
    page.getByText("No matches in these results yet."),
  ).toBeVisible();
  const more = page.getByRole("button", { name: "Load more videos" });
  await expect(more).toBeVisible();
  await more.click();
  await expect(page.locator(".catalog h3").first()).toHaveText("Video 72");
});

test("Explore live YouTube and Archive return more unique videos on scroll", async ({
  page,
}) => {
  test.skip(!process.env.STUDIO_TEST_EXPLORE_LIVE);
  await page.route("https://**/*", (r) => r.abort());
  await page.addInitScript(
    (id) => localStorage.setItem("studio.explore.region." + id, "PK"),
    process.env.STUDIO_TEST_NICHE,
  );
  await page.goto("/explore");
  for (const name of ["YouTube", "Internet Archive"]) {
    await page.getByRole("tab", { name }).click();
    await expect(
      page.getByRole("button", { name: "Load more videos" }),
    ).toBeVisible({ timeout: 30000 });
    const cards = page.locator(".catalog .card");
    const count = await cards.count();
    const first = await cards.first().locator("h3").innerText();
    await bottom(page);
    await expect
      .poll(() => cards.count(), { timeout: 30000 })
      .toBeGreaterThan(count);
    expect(await cards.first().locator("h3").innerText()).toBe(first);
    console.log(name, count, "to", await cards.count());
  }
});

test("Explore keeps loading during fast scrolling through 25 pages", async ({
  page,
}) => {
  let calls = 0;
  await page.route("**/api/v1/explore?*", (r) => {
    calls++;
    const n = Number(
      new URL(r.request().url()).searchParams.get("cursor") || 1,
    );
    return r.fulfill({ json: batch(n * 24, n < 25 ? String(n + 1) : null) });
  });
  await start(page);
  for (let n = 2; n <= 25; n++) {
    await bottom(page);
    await page
      .locator(".catalog .card")
      .nth(n * 24 - 1)
      .waitFor({ timeout: 4000 });
  }
  expect(calls).toBe(25);
  await expect(page.locator(".catalog .card")).toHaveCount(600);
});
