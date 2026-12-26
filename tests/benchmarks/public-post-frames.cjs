const { chromium } = require(process.cwd() + "/node_modules/@playwright/test");
const fs = require("node:fs");
(async () => {
  const directory = process.argv[2];
  if (!directory)
    throw Error("Provide a destination folder for the public sample frames");
  let b = await chromium.launch({ channel: "chrome" });
  try {
    for (let row of fs
      .readFileSync("../../docs/automatic/review.csv", "utf8")
      .split("\n")
      .filter((r) => r.includes(",Kixy,"))) {
      let [id, _, genre, url] = row.split(",");
      if (!url.startsWith("https://kixy.ai/"))
        throw Error("Unexpected sample URL");
      let p = await b.newPage({ viewport: { width: 270, height: 480 } });
      p.setDefaultTimeout(8000);
      try {
        await p.setContent(
          '<body style="margin:0;background:black"><video style="width:100%;height:100%;object-fit:contain" muted playsinline src="' +
            url +
            '"></video></body>',
          { waitUntil: "domcontentloaded" },
        );
        let v = p.locator("video");
        await p.waitForFunction(
          () => document.querySelector("video").readyState >= 2,
        );
        console.log(
          id,
          genre,
          url,
          await v.evaluate((e) => [e.duration, e.videoWidth, e.videoHeight]),
        );
        for (let t of [0.35, 1.5, 2.9]) {
          await v.evaluate(
            (v, t) =>
              new Promise((resolve) => {
                v.onseeked = () => resolve();
                v.currentTime = t;
              }),
            t,
          );
          await v.screenshot({
            path: directory + "/" + genre + "-" + id + "-" + t + ".jpg",
          });
        }
      } catch (e) {
        console.log(id, e.message.slice(0, 120));
      } finally {
        await p.close();
      }
    }
  } finally {
    await b.close();
  }
})();
