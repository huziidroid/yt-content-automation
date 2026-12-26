import { test, expect } from "@playwright/test";

test("Create a niche, switch and leave the other tab pinned", async ({
  page,
  context,
  request,
  baseURL,
}, info) => {
  test.skip(
    baseURL !== "http://127.0.0.1:4317",
    "Run against an isolated rehearsal database",
  );
  const name = "Studio test " + Date.now();
  await page.goto("/");
  await page.getByRole("button", { name: "New niche" }).click();
  await page.getByLabel("Niche name").fill(name);
  await page.getByRole("radio", { name: "Gaming" }).click();
  await page.screenshot({ path: info.outputPath("onboarding.png") });
  await page.getByRole("button", { name: "Create niche" }).click();
  await expect(
    page.getByRole("heading", { name: "Editorial profile" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Review inbox" }).click();
  await expect(page.getByRole("dialog")).toContainText("Assign to " + name);
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1440, height: 960 });
  const first = await page.evaluate(() =>
    sessionStorage.getItem("studio.niche")!,
  );
  const project = await request.post("/api/v1/projects", {
    headers: { "X-Studio-Niche": first },
    data: { title: "Visible only in " + name },
  });
  expect(project.ok()).toBeTruthy();
  const id = (await project.json()).id;
  await page.goto("/projects");
  await expect(page.getByText("Visible only in " + name)).toBeVisible();
  const other = await context.newPage();
  await other.goto("/");
  await other.getByRole("button", { name: "Technology", exact: true }).click();
  await expect(
    other.getByRole("button", { name: "Switch niche, Technology" }),
  ).toBeVisible();
  await other.goto("/projects");
  await expect(other.getByText("Visible only in " + name)).toHaveCount(0);
  const denied = other.waitForResponse((r) =>
    r.url().endsWith("/api/v1/projects/" + id),
  );
  await other.goto("/projects/" + id);
  expect((await denied).status()).toBe(404);
  await page.reload();
  await expect(page.getByText("Visible only in " + name)).toBeVisible();
  await page.getByRole("button", { name: "Switch niche, " + name }).click();
  await page.getByRole("menuitem", { name: "Technology" }).click();
  await expect(
    page.getByRole("button", { name: "Switch niche, Technology" }),
  ).toBeVisible();
  await page.goto("/projects");
  await expect(page.getByText("Visible only in " + name)).toHaveCount(0);
});
