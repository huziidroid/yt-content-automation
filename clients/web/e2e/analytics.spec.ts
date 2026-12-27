import { test, expect } from "@playwright/test";

test.use({ hasTouch: true });
test("Only the selected niche sees its post, metrics and preferences", async ({
  page,
  context,
  baseURL,
}, info) => {
  test.skip(
    baseURL !== "http://127.0.0.1:4317",
    "Run with analytics_browser.py only",
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Gaming", exact: true }).click();
  await page.getByRole("link", { name: "Analytics", exact: true }).click();
  await expect(page.getByText("Gaming creator")).toBeVisible();
  await expect(page.getByRole("tab", { name: "Overview" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByText(/Local feedback · 0 of 6/)).toHaveCount(2);
  await page
    .getByRole("button", {
      name: "About automatic feedback for Gaming creator",
    })
    .tap();
  await expect(page.getByRole("tooltip")).toContainText(
    "average percentage viewed",
  );
  await page.keyboard.press("Escape");
  await expect(page.locator(".recharts-bar-rectangle")).toHaveCount(4);
  await page.screenshot({
    path: info.outputPath("overview.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("combobox", { name: "Instagram metric" }).click();
  await page.getByRole("option", { name: "Saves" }).click();
  await expect(
    page
      .locator(".recent-views strong")
      .filter({ hasText: "Instagram · saves by clip" }),
  ).toBeVisible();
  const comparison = page.getByRole("button", {
    name: /Last second save.*YouTube.*Instagram/,
  });
  await comparison.click();
  await expect(page.locator(".match-side")).toHaveCount(2);
  await expect(page.locator(".match-side").first()).toContainText("0");
  await expect(page.locator(".match-side").last()).toContainText("12.4 s");
  await page.screenshot({
    path: info.outputPath("comparison.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Open Instagram report" }).click();
  await expect(page.getByRole("dialog")).toContainText(
    "Lifetime views at each check",
  );
  await expect(
    page.getByRole("dialog").locator(".recharts-bar-rectangle"),
  ).toHaveCount(3);
  await page.keyboard.press("Escape");
  await comparison.click();
  await page.locator(".recharts-bar-rectangle").first().click();
  await expect(page.getByRole("dialog")).toContainText("Overtime");
  await page.keyboard.press("Escape");
  await page.getByRole("tab", { name: "Instagram" }).click();
  await expect(page.getByText("Gaming Reels")).toBeVisible();
  await expect(page.getByText("Last second save")).toHaveCount(0);
  await page.getByRole("tab", { name: "YouTube" }).click();
  await expect(page.getByText("Gaming Reels")).toHaveCount(0);
  await page.getByRole("button", { name: /Last second save.*0 views/ }).click();
  const modal = page.getByRole("dialog");
  await expect(modal.locator(".recharts-area-curve")).toBeVisible();
  await page.screenshot({ path: info.outputPath("detail.png") });
  await modal.getByText("Retention by position").click();
  await expect(modal.getByText("123% retention")).toBeVisible();
  await modal.getByText("Daily view counts").click();
  await expect(modal.getByText("2026-12-01", { exact: true })).toBeVisible();
  await modal.getByRole("button", { name: "Clip preferences" }).click();
  const action = page.getByRole("switch", { name: "Open on the action" });
  if (!(await action.isChecked())) await action.click();
  await expect(action).toBeChecked();
  await expect(action).toBeEnabled();
  await page.screenshot({
    path: info.outputPath("preferences.png"),
    animations: "disabled",
  });
  const audience = page.getByRole("combobox", { name: "Audience" });
  await audience.click();
  await page.getByRole("option", { name: /Instagram · Gaming Reels/ }).click();
  await expect(action).not.toBeChecked();
  await audience.click();
  await page.getByRole("option", { name: /YouTube · Gaming creator/ }).click();
  await expect(action).toBeChecked();
  const other = await context.newPage();
  await other.goto("/");
  await other.getByRole("button", { name: "Technology", exact: true }).click();
  await other.goto("/analytics");
  await expect(other.getByText("Technology creator")).toBeVisible();
  await expect(other.getByText(/Last second save/)).toHaveCount(0);
  await other.getByRole("button", { name: /Battery benchmark/ }).click();
  await expect(other.getByRole("dialog")).toContainText("Saves");
  await expect(other.getByRole("dialog")).not.toContainText(
    "Audience retention",
  );
  await other.keyboard.press("Escape");
  await other.getByRole("button", { name: "Clip preferences" }).click();
  await expect(
    other.getByRole("switch", { name: "Open on the action" }),
  ).not.toBeChecked();
  await action.click();
  await expect(action).not.toBeChecked();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.getByRole("tab", { name: "Overview" }).click();
  await expect(comparison).toBeVisible();
  await page.setViewportSize({ width: 390, height: 850 });
  await comparison.click();
  await page.screenshot({
    path: info.outputPath("mobile.png"),
    fullPage: true,
    animations: "disabled",
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1440, height: 920 });
  await page.getByRole("button", { name: "Switch niche, Gaming" }).click();
  await page.getByRole("menuitem", { name: "Technology" }).click();
  await expect(
    page.getByRole("button", { name: "Switch niche, Technology" }),
  ).toBeVisible();
  await page.goBack();
  await expect(page.getByText(/Last second save|Gaming creator/)).toHaveCount(
    0,
  );
});

test("A delayed response and a previous job link cannot follow a niche switch", async ({
  page,
  baseURL,
  request,
}) => {
  test.skip(
    baseURL !== "http://127.0.0.1:4317",
    "Run with analytics_browser.py only",
  );
  const list = await (await request.get("/api/v1/niches")).json();
  const gaming = list.find((row: { name: string }) => row.name === "Gaming");
  const home = await (
    await request.get("/api/v1/analytics", {
      headers: { "X-Studio-Niche": gaming.id },
    })
  ).json();
  const link = "/analytics?job=" + home.posts[0].job;
  await page.goto("/");
  await page.getByRole("button", { name: "Gaming", exact: true }).click();
  await page.goto("/settings/automations");
  await page
    .locator(".publish-row")
    .filter({ hasText: "Last second save" })
    .getByRole("link", { name: "View performance" })
    .click();
  await expect(page.getByRole("dialog")).toContainText("Last second save");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tab", { name: "YouTube" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.goto("/projects");
  let release!: () => void, started!: () => void;
  const wait = new Promise<void>((r) => {
    release = r;
  });
  const intercepted = new Promise<void>((r) => {
    started = r;
  });
  await page.route(
    "**/api/v1/analytics?*",
    async (route) => {
      const response = await route.fetch();
      started();
      await wait;
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  await page.getByRole("link", { name: "Analytics", exact: true }).click();
  await intercepted;
  await page.getByRole("button", { name: "Switch niche, Gaming" }).click();
  await page.getByRole("menuitem", { name: "Technology" }).click();
  await expect(
    page.getByRole("button", { name: "Switch niche, Technology" }),
  ).toBeVisible();
  release();
  await page.goto("/analytics");
  await expect(page.getByText("Technology creator")).toBeVisible();
  await expect(page.getByText(/Gaming creator|Last second save/)).toHaveCount(
    0,
  );
  const denial = page.waitForResponse((r) =>
    r.url().includes("/analytics/publications/"),
  );
  await page.goto(link);
  expect((await denial).status()).toBe(404);
  await expect(page.getByText(/Gaming creator|Last second save/)).toHaveCount(
    0,
  );
});

test("Connectors explains permissions before risky actions and opens linked tools", async ({
  page,
  baseURL,
}, info) => {
  test.skip(
    baseURL !== "http://127.0.0.1:4317",
    "Run with analytics_browser.py only",
  );
  await page.route("**/api/v1/automations/connectors", async (route) => {
    const response = await route.fetch();
    const json = await response.json();
    json.youtube.configured = true;
    json.instagram.configured = true;
    await route.fulfill({ json });
  });
  const writes: string[] = [];
  page.on("request", (r) => {
    if (r.method() !== "GET") writes.push(r.method());
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Gaming", exact: true }).click();
  await page.goto("/settings/connectors");
  await expect(
    page.getByRole("link", { name: "View analytics" }).first(),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("connectors.png"),
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Reconnect YouTube" }).click();
  await expect(page.getByRole("dialog")).toContainText("clears this account");
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: "Manage analytics for Gaming creator" })
    .click();
  await page.getByRole("menuitem", { name: "Clear local reports" }).click();
  await expect(page.getByRole("dialog")).toContainText("stay online");
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "About analytics access" }).click();
  await expect(page.getByRole("tooltip")).toContainText("separate sign-in");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 850 });
  await page.screenshot({
    path: info.outputPath("phone.png"),
    fullPage: true,
    animations: "disabled",
  });
  for (const [hash, text] of [
    ["youtube", "YouTube Data API"],
    ["models", "Local models"],
    ["external", "External models and spending"],
  ]) {
    await page.goto("/settings/connectors#" + hash);
    await expect(
      page.getByRole("button", { name: new RegExp(text) }).first(),
    ).toHaveAttribute("aria-expanded", "true");
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
  }
  expect(writes).toEqual([]);
});

test("Analytics explains metrics on touch screens and shows the next step for an empty account", async ({
  page,
  baseURL,
}, info) => {
  test.skip(
    baseURL !== "http://127.0.0.1:4317",
    "Run with analytics_browser.py only",
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Technology", exact: true }).click();
  await page.goto("/analytics");
  await page.getByRole("button", { name: "About Saves" }).tap();
  await expect(page.getByRole("tooltip")).toContainText("saved this Reel");
  await page.screenshot({
    path: info.outputPath("report.png"),
    animations: "disabled",
  });
  await page.keyboard.press("Escape");
  await page.route("**/api/v1/analytics?*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ json: { ...(await response.json()), posts: [] } });
  });
  await page.reload();
  await expect(
    page.getByRole("link", { name: "Choose a clip" }),
  ).toHaveAttribute("href", "/projects");
  await page.screenshot({
    path: info.outputPath("empty.png"),
    animations: "disabled",
  });
});

test("Pausing one account in another tab hides its numbers without affecting the other", async ({
  page,
  context,
  baseURL,
}) => {
  test.skip(baseURL !== "http://127.0.0.1:4317", "Disposable accounts only");
  await page.goto("/");
  await page.getByRole("button", { name: "Gaming", exact: true }).click();
  await page.goto("/analytics");
  const match = page.locator(".match-title");
  await expect(match).toContainText("1,290 views");
  await match.click();
  await expect(page.locator(".match-side").last()).toContainText("12.4 s");
  const other = await context.newPage();
  await other.goto("/");
  await other.getByRole("button", { name: "Gaming", exact: true }).click();
  await other.goto("/settings/connectors#reports");
  const ig = other
    .locator(".report-connect")
    .filter({ hasText: "Gaming Reels" });
  await ig.getByRole("button", { name: "Pause", exact: true }).click();
  try {
    await expect(match).toContainText("Reports off");
    await expect(match).toContainText("0 views");
    await expect(page.locator(".recharts-bar-rectangle")).toHaveCount(0);
    await expect(page.getByText(/12.4 s|1,290/)).toHaveCount(0);
  } finally {
    await ig.getByRole("button", { name: "Resume reports" }).click();
  }
  await expect(match).toContainText("1,290 views");
});

test("Shared clips default to no cross-account feedback", async ({
  page,
  baseURL,
}) => {
  test.skip(baseURL !== "http://127.0.0.1:4317", "Disposable accounts only");
  await page.goto("/");
  await page.getByRole("button", { name: "Gaming", exact: true }).click();
  await page.getByRole("button", { name: "Clip settings" }).click();
  const dialog = page.getByRole("dialog");
  const select = dialog.getByRole("combobox", { name: "Audience" });
  await expect(select).toContainText("niche only");
  await select.click();
  await expect(page.getByRole("option", { name: /Technology/ })).toHaveCount(0);
  await page.getByRole("option", { name: /Instagram · Gaming Reels/ }).click();
  await dialog
    .getByRole("button", { name: /Your reviews .* watch data/i })
    .click();
  await expect(select).toContainText("Instagram · Gaming Reels");
  const watch = dialog.getByRole("switch", { name: "Watch data" });
  const local = dialog.getByRole("switch", { name: "Your reviews" });
  await expect(watch).toBeChecked();
  await expect(local).toBeChecked();
  await local.click();
  await expect(watch).toBeChecked();
  await expect(select).toContainText("Instagram · Gaming Reels");
  await dialog.getByRole("tab", { name: "Setup" }).click();
  await expect(select).toContainText("Instagram · Gaming Reels");
});
