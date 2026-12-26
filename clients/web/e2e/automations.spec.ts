import { test, expect } from "@playwright/test";

test("One settings entry, five deep links and old routes", async ({
  page,
}, info) => {
  await page.goto("/settings");
  await expect(
    page.locator("aside").getByRole("link", { name: "Settings" }),
  ).toHaveCount(1);
  await expect(page.locator("aside").getByText(/^(Models|Queue)$/)).toHaveCount(
    0,
  );
  await expect(
    page.getByRole("tablist", { name: "Settings sections" }).getByRole("tab"),
  ).toHaveCount(5);
  await expect(page.getByText("Publishing accounts")).toBeVisible();
  await page.screenshot({ path: info.outputPath("connections.png") });
  await page.getByRole("tab", { name: "Automations" }).click();
  await expect(
    page.getByText("Next available slot", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Publishing jobs")).toBeVisible();
  await page.screenshot({ path: info.outputPath("automations.png") });
  await page.getByRole("tab", { name: "Project", exact: true }).click();
  await expect(page.getByText("New project defaults")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  for (const tab of ["System", "Queue", "Connectors", "Automations"]) {
    await page.getByRole("tab", { name: tab, exact: true }).click();
    await expect(
      page.getByRole("tab", { name: tab, exact: true }),
    ).toHaveAttribute("aria-selected", "true");
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
  }
  await page.screenshot({ path: info.outputPath("phone.png") });
  await page.goto("/models");
  await expect(page).toHaveURL(/settings\/connectors#models/);
  await page.goto("/queue");
  await expect(page.getByText("Processing queue")).toBeVisible();
});

test("Review platform metadata and schedule both destinations without publishing", async ({
  page,
}, info) => {
  const id = process.env.STUDIO_POST_PROJECT;
  test.skip(!id, "Requires local project with generated posts");
  const requests: any[] = [];
  await page.route("**/api/v1/automations/**", (route) => {
    if (route.request().url().endsWith("/connectors")) {
      return route.fulfill({
        json: {
          youtube: {
            configured: true,
            accounts: [
              { id: "YT", name: "Studio channel" },
              { id: "YT2", name: "Second channel" },
            ],
          },
          instagram: {
            configured: true,
            accounts: [
              { id: "IG", name: "@studio" },
              { id: "IG2", name: "@second" },
            ],
          },
        },
      });
    }
    if (route.request().method() === "POST")
      requests.push(route.request().postDataJSON());
    return route.fulfill({ json: [] });
  });
  await page.goto("/projects/" + id);
  const card = page.locator("article.draft").first();
  await card.getByRole("button", { name: "Upload", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Upload clip" });
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(requests.length).toBe(0);
  await card.getByRole("button", { name: /Clip details/ }).click();
  await page.getByRole("tab", { name: "Post", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Upload", exact: true })
    .click();
  await dialog.getByText(/Instagram · @studio/).click();
  await dialog
    .getByText("YouTube · Second channel", { exact: true })
    .first()
    .click();
  await dialog
    .getByText("Instagram · @second", { exact: true })
    .first()
    .click();
  await expect(dialog.getByText("Destinations · 4 selected")).toBeVisible();
  await dialog.getByRole("combobox", { name: "Audience" }).click();
  await page.getByRole("option", { name: "Not made for kids" }).click();
  await dialog.getByLabel("Title", { exact: true }).fill("A test title");
  await dialog
    .getByRole("textbox", { name: "Caption", exact: true })
    .fill("The Reel caption");
  await dialog.getByRole("radio", { name: "Schedule", exact: true }).click();
  await dialog.locator("input[type=datetime-local]").fill("2032-04-15T16:10");
  await page.screenshot({ path: info.outputPath("composer.png") });
  expect(requests.length).toBe(0);
  await dialog.getByRole("button", { name: /Schedule · Public Reel/ }).click();
  await expect(page.getByText("Upload queued", { exact: true })).toBeVisible();
  expect(requests).toHaveLength(1);
  expect(requests[0].mode).toBe("schedule");
  expect(requests[0].targets[0]).toMatchObject({
    account: "YT",
    kids: false,
    privacy: "private",
    title: "A test title",
  });
  expect(
    requests[0].targets.map((t: { account: string }) => t.account),
  ).toEqual(["YT", "YT2", "IG", "IG2"]);
  expect(requests[0].targets[2]).toMatchObject({
    account: "IG",
    privacy: "public",
    caption: "The Reel caption",
  });
});

test("Never switch an offline YouTube post to a public Reel", async ({
  page,
}) => {
  const id = process.env.STUDIO_POST_PROJECT;
  test.skip(!id, "Requires local project with generated posts");
  await page.setViewportSize({ width: 390, height: 844 });
  const posts: string[] = [];
  await page.route("**/api/v1/automations/**", (route) => {
    if (route.request().method() === "POST") posts.push(route.request().url());
    return route.fulfill({
      json: {
        youtube: { configured: false, accounts: [] },
        instagram: {
          configured: true,
          accounts: [
            {
              id: "IG",
              name: "@studio",
              slots: {
                days: [0, 1, 2, 3, 4],
                time: "18:00",
                zone: "America/New_York",
              },
            },
          ],
        },
      },
    });
  });
  await page.goto("/projects/" + id);
  await page
    .locator("article.draft")
    .first()
    .getByRole("button", { name: /Clip details/ })
    .click();
  await page.getByRole("tab", { name: "Post", exact: true }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Upload", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Upload clip" });
  await expect(
    dialog.getByRole("button", { name: "Choose a destination" }),
  ).toBeDisabled();
  await dialog.getByText("Instagram · @studio").click();
  await dialog.getByRole("radio", { name: "Next available slot" }).click();
  await expect(dialog.getByText(/America\/New_York/)).toBeVisible();
  expect(
    await dialog.evaluate((d) => d.scrollWidth - d.clientWidth),
  ).toBeLessThanOrEqual(1);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect(posts).toEqual([]);
});

test("Accounts have separate defaults, schedules and disconnect actions", async ({
  page,
}, info) => {
  const profiles = [
    { id: "A", name: "@first" },
    { id: "B", name: "@second" },
  ];
  const calls: string[] = [];
  await page.route("**/api/v1/automations/**", async (route) => {
    const req = route.request();
    if (req.method() === "GET")
      return route.fulfill({
        json: {
          youtube: {
            configured: true,
            accounts: [{ id: "channel", name: "My channel" }],
          },
          instagram: { configured: true, accounts: profiles },
        },
      });
    const action = req.url().split("/").pop()!;
    calls.push(action);
    if (action === "default") {
      expect(req.postDataJSON().account).toBe("B");
      profiles.reverse();
    } else if (action === "disconnect") {
      expect(req.postDataJSON().account).toBe("A");
      profiles.pop();
    } else expect(action).toBe("instagram?account=B");
    return route.fulfill({ json: {} });
  });
  await page.goto("/settings/connectors");
  await expect(
    page.getByRole("button", { name: "Add YouTube channel" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Add Instagram account" }),
  ).toBeVisible();
  const manage = async (name: string) =>
    page.getByRole("button", { name: "Manage " + name }).click();
  await manage("@second");
  await page.getByRole("menuitem", { name: "Make default" }).click();
  await expect(
    page.locator(".profile-entry").filter({ hasText: "@second" }),
  ).toContainText("Default");
  await manage("@second");
  await page.getByRole("menuitem", { name: "Posting schedule" }).click();
  await page.getByRole("button", { name: "Save schedule" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await manage("@first");
  await expect(
    page.getByRole("menuitem", { name: "Disconnect" }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("manage-accounts.png"),
    animations: "disabled",
  });
  await page.getByRole("menuitem", { name: "Disconnect" }).click();
  await page.getByRole("button", { name: "Keep connected" }).click();
  await manage("@first");
  await page.getByRole("menuitem", { name: "Disconnect" }).click();
  await page.getByRole("button", { name: "Disconnect account" }).click();
  await expect(page.getByText("@first", { exact: true })).toHaveCount(0);
  await expect(page.getByText("@second", { exact: true })).toBeVisible();
  expect(calls).toEqual(["default", "instagram?account=B", "disconnect"]);
});

test("Instagram offers direct sign-in and profile selection without a Page", async ({
  page,
}, info) => {
  const requests: unknown[] = [];
  const choices = [
    { key: "a", label: "@first" },
    { key: "b", label: "@second" },
  ];
  let state: Record<string, unknown> = {};
  await page.route("**/api/v1/automations/connectors**", async (route) => {
    const req = route.request();
    if (req.method() === "GET")
      return route.fulfill({
        json: {
          youtube: { configured: true, accounts: [] },
          instagram: {
            configured: true,
            accounts: [],
            ...state,
          },
        },
      });
    if (!req.url().endsWith("/instagram/connect")) return route.abort();
    requests.push(req.postData() ? req.postDataJSON() : null);
    state =
      req.postData() && req.postDataJSON().choice
        ? { accounts: [{ name: "@second", id: "2" }], name: "@second" }
        : { choices };
    return route.fulfill({ json: state });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/settings/connectors");
  await expect(page.getByText(/Facebook Page|In Safari/)).toHaveCount(0);
  await expect(
    page.getByText(/Choose Instagram, then select your business/),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Continue with Facebook" }),
  ).toBeHidden();
  const start = page.getByRole("button", { name: "Continue with Instagram" });
  await start.scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath("unified-login.png") });
  await start.click();
  await page.getByRole("button", { name: "Sign in again" }).click();
  await page.getByRole("button", { name: "@second" }).click();
  await expect(
    page.getByRole("button", { name: "Manage @second" }),
  ).toBeVisible();
  expect(requests).toEqual([null, null, { choice: "b" }]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});

test("Instagram sign-in can be cancelled after navigating back", async ({
  page,
}) => {
  let waiting: string | null = "attempt-id";
  await page.route("**/api/v1/automations/connectors", (route) =>
    route.fulfill({
      json: {
        youtube: { configured: true, accounts: [] },
        instagram: {
          configured: true,

          waiting,
          accounts: [],
        },
      },
    }),
  );
  await page.route(
    "**/api/v1/automations/instagram/cancel-login?attempt=attempt-id",
    (route) => {
      waiting = null;
      return route.fulfill({ json: { cancelled: true } });
    },
  );
  await page.goto("/settings/connectors");
  await page.getByRole("button", { name: "Cancel sign-in" }).click();
  await expect(
    page.getByRole("button", { name: "Continue with Instagram" }),
  ).toBeEnabled();
  expect(waiting).toBeNull();
});

test("Instagram opens in the initiating browser and returns to Connectors", async ({
  page,
}) => {
  const account = { id: "3", name: "@testprofile", slots: null };
  let connected = false;
  await page.route("**/api/v1/automations/connectors**", (route) => {
    if (route.request().method() === "GET")
      return route.fulfill({
        json: {
          youtube: { configured: true, accounts: [] },
          instagram: { configured: true, accounts: connected ? [account] : [] },
        },
      });
    return route.fulfill({
      json: { url: "https://www.facebook.com/dialog/oauth?state=test" },
    });
  });
  await page.route("https://www.facebook.com/dialog/oauth**", async (route) => {
    connected = true;
    return route.fulfill({
      status: 303,
      headers: { location: "http://127.0.0.1:4310/settings/connectors" },
    });
  });
  await page.goto("/settings/connectors");
  await page.getByRole("button", { name: "Continue with Instagram" }).click();
  await expect(
    page.getByRole("button", { name: "Manage @testprofile" }),
  ).toBeVisible();
  expect(page.context().pages()).toHaveLength(1);
});

test("Installed certificate returns an Instagram cancellation to the same tab", async ({
  page,
}) => {
  test.skip(
    !process.env.STUDIO_TEST_INSTAGRAM_LOOPBACK,
    "Requires a trusted local certificate",
  );
  await page.goto("/settings/connectors");
  const start = page.getByRole("button", {
    name: /Continue with Instagram|Add Instagram account/,
  });
  await expect(start).toBeEnabled();
  const before = await page
    .locator(".instagram .profile-entry strong")
    .allTextContents();
  // Intercept before leaving this Mac. Exercise the real local TLS listener without a grant.
  await page.route("https://www.facebook.com/dialog/oauth**", async (route) => {
    const params = new URL(route.request().url()).searchParams;
    const destination = new URL(params.get("redirect_uri")!);
    expect(destination.href).toBe(
      "https://reel-studio.localhost:4312/callback",
    );
    destination.searchParams.set("state", params.get("state")!);
    destination.searchParams.set("error", "access_denied");
    await route.fulfill({
      status: 303,
      headers: { location: destination.href },
    });
  });
  await start.click();
  await expect(
    page.getByText("Sign-in cancelled. Your accounts are unchanged."),
  ).toBeVisible();
  expect(page.url()).toEqual("http://127.0.0.1:4310/settings/connectors");
  expect(
    await page.locator(".instagram .profile-entry strong").allTextContents(),
  ).toEqual(before);
});
