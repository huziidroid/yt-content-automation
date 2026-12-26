import { test as base } from "@playwright/test";
export { expect, type Page } from "@playwright/test";

// Existing studio tests target a specific disposable niche. Never select an owner's first account.
const id = process.env.STUDIO_TEST_NICHE;
export const test = base.extend({
  page: async ({ page, baseURL }, use) => {
    if (!id)
      throw new Error(
        "Set STUDIO_TEST_NICHE to a disposable workspace ID for studio tests.",
      );
    await page.addInitScript(
      ({ id, origin }) => {
        if (
          location.origin === origin &&
          !sessionStorage.getItem("studio.niche")
        )
          sessionStorage.setItem("studio.niche", id);
      },
      { id, origin: new URL(baseURL!).origin },
    );
    await use(page);
  },
  request: async ({ playwright, baseURL }, use) => {
    if (!id) throw new Error("Set STUDIO_TEST_NICHE for local API requests.");
    const api = await playwright.request.newContext({
      baseURL,
      extraHTTPHeaders: { "X-Studio-Niche": id },
    });
    try {
      await use(api);
    } finally {
      await api.dispose();
    }
  },
});
