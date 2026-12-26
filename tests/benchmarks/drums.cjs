// Offline Magenta DrumsRNN benchmark. Only the supplied local files are routed.
const { chromium } = require("../../clients/web/node_modules/@playwright/test");
const { join } = require("node:path");
const root = process.argv[2];
const simple = process.argv.includes("--simple");
async function run() {
  const browser = await chromium.launch({ headless: true, channel: "chrome" });
  try {
    const page = await browser.newPage();
    await page.route("**/*", (route) => {
      const { pathname, origin } = new URL(route.request().url());
      if (origin !== "http://localhost") return route.abort();
      if (pathname === "/")
        return route.fulfill({
          contentType: "text/html",
          body: "<!doctype html>",
        });
      if (
        !/^\/(weights_manifest.json|config.json|group1-shard[123]of3)$/.test(
          pathname,
        )
      )
        return route.abort();
      return route.fulfill({ path: join(root, pathname) });
    });
    await page.goto("http://localhost/");
    await page.addScriptTag({ path: join(root, "magenta.js") });
    const result = await page.evaluate(async (simple) => {
      const begin = performance.now();
      await mm.tf.setBackend("cpu");
      const model = new mm.MusicRNN("http://localhost");
      await model.initialize();
      const loaded = performance.now() - begin;
      const seed = {
        notes: [
          [0, 36],
          [0, 42],
          [3, 42],
          [4, 38],
          [6, 42],
          [7, 36],
          [8, 42],
          [10, 36],
          [12, 38],
          [14, 46],
          [15, 42],
        ].map(([i, pitch]) => ({
          pitch,
          isDrum: true,
          quantizedStartStep: i,
          quantizedEndStep: i + 1,
        })),
        quantizationInfo: { stepsPerQuarter: 4 },
        totalQuantizedSteps: 16,
        tempos: [{ time: 0, qpm: 120 }],
      };
      if (simple)
        seed.notes = seed.notes.filter(
          (note) =>
            [36, 38].includes(note.pitch) && note.quantizedStartStep % 4 === 0,
        );
      const trials = [];
      for (const temperature of [0.8, 0.95, 1.1]) {
        const t = performance.now();
        const seq = await model.continueSequence(seed, 128, temperature);
        trials.push({
          temperature,
          ms: Math.round(performance.now() - t),
          events: seq.notes.map((n) => [n.quantizedStartStep, n.pitch]),
        });
      }
      model.dispose();
      return { loaded, trials };
    }, simple);
    console.log(JSON.stringify(result));
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
