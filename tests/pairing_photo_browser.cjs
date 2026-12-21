// Reads a real photo of the Smart's pairing QR (red on a grey LCD, moiré) with www/pairing.js.
// The photo holds pairing data, so it never lives in the repository: set MC_QR_PHOTO to its path.
// Without it the test is skipped (CI). tools/browser_tests.sh uses ~/.config/mc-dev/qr-test/ if present.
// Only field names and lengths are asserted and printed, never the decoded text.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { chromium } = require("playwright");

const PHOTO = process.env.MC_QR_PHOTO;
const WWW = path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www");

test("pairing.js reads a real photo of the Smart's QR code", {skip: !PHOTO || !fs.existsSync(PHOTO) ? "MC_QR_PHOTO not set" : false}, async t => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_FOR_TESTING});
  t.after(() => browser.close());
  const page = await browser.newPage();
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("pageerror", e => errors.push(String(e).slice(0, 150)));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.host !== "pair.test") return route.abort();
    if (url.pathname === "/photo.jpg") return route.fulfill({path: PHOTO, contentType: "image/jpeg"});
    if (url.pathname === "/pairing.js") {
      // readCode is not exported: expose it for this probe without changing the source file.
      return route.fulfill({contentType: "text/javascript",
        body: fs.readFileSync(path.join(WWW, "pairing.js"), "utf8") + "\nglobalThis.__readCode = readCode;"});
    }
    if (url.pathname === "/jsQR-1.4.0.js") return route.fulfill({path: path.join(WWW, "jsQR-1.4.0.js"), contentType: "text/javascript"});
    return route.fulfill({contentType: "text/html", body: '<script type="module" src="/pairing.js"></script>'});
  });
  await page.goto("http://pair.test/");
  await page.waitForFunction(() => typeof globalThis.__readCode === "function");
  const result = await page.evaluate(async () => {
    const blob = await (await fetch("/photo.jpg")).blob();
    const raw = await globalThis.__readCode(new File([blob], "photo.jpg", {type: "image/jpeg"}), () => {});
    let fields = null;
    try {
      const data = JSON.parse(raw);
      fields = ["deviceID", "aesKey", "iv", "cipherText"].filter(k => typeof data[k] === "string" && data[k].length > 0);
    } catch { /* not JSON */ }
    return {found: Boolean(raw), length: raw ? raw.length : 0, fields};
  });
  assert.deepEqual(errors, []);
  assert.equal(result.found, true, "the QR code must be found in the photo");
  assert.deepEqual(result.fields, ["deviceID", "aesKey", "iv", "cipherText"]);
});
