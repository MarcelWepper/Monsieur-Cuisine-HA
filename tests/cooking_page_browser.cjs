// The "Kochen" page: it follows the Smart that is cooking and shows when nothing is.
// Run with Playwright available to Node (see tools/browser_tests.sh); CHROME_FOR_TESTING is optional.
const assert = require("node:assert/strict");
const path = require("node:path");
const { test } = require("node:test");
const { chromium } = require("playwright");

for (const language of ["en", "de"]) {
  test("cooking page: " + language, async t => {
    const de = language === "de";
    const browser = await chromium.launch({executablePath: process.env.CHROME_FOR_TESTING});
    t.after(() => browser.close());
    const page = await browser.newPage({viewport: {width: 390, height: 800}});
    page.setDefaultTimeout(15000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.host !== "page.test") return route.abort();
      if (["/cooking.js", "/kitchen.js"].includes(url.pathname)) {
        return route.fulfill({path: path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www", url.pathname),
          contentType: "text/javascript"});
      }
      return route.fulfill({contentType: "text/html",
        body: '<mc-cooking-panel></mc-cooking-panel><script type="module" src="/cooking.js"></script>'});
    });
    await page.goto("https://page.test/mc-cooking");
    await page.evaluate(() => customElements.whenDefined("mc-cooking-panel"));
    await page.evaluate(lang => {
      window.panel = document.querySelector("mc-cooking-panel");
      const steps = [{text: "Spinat einwiegen.", mode: "scale", weight: 200}, {text: "Feta einwiegen.", mode: "scale", weight: 200}];
      window.setState = (state, extra = {}) => {
        window.ha.states["sensor.kitchen"] = {state, attributes: state === "unavailable" ? {} : {recipe: "Spinatpfanne", step: 2, steps: 2,
          instruction: steps[1].text, all_steps: steps, remaining_seconds: 90,
          ingredients: [{amount: "200", unit: "g", name: "Babyspinat"}, {amount: "200", unit: "g", name: "Feta"}], ...extra}};
        panel.hass = {...window.ha};
      };
      window.ha = {language: lang, states: {}, callWS: async req => {
        if (req.action === "accounts") return [{id: "A", name: "CY", devices: [{id: "d1", kitchen: "sensor.kitchen", diagnostic: null}]}];
        throw new Error("Unexpected request");
      }};
      setState("running");
    }, language);
    const inside = fn => page.evaluate(fn);
    const kitchen = () => page.evaluate(() => {
      const card = panel.shadowRoot.getElementById("kitchen").shadowRoot;
      return {recipe: card.getElementById("recipe").textContent, step: card.getElementById("step").textContent,
        ingredients: [...card.querySelectorAll("#ingredientList li")].map(li => li.textContent),
        idleHint: !panel.shadowRoot.getElementById("idle").hidden};
    });

    await page.waitForFunction(() => panel.shadowRoot.getElementById("kitchen").shadowRoot.getElementById("recipe").textContent === "Spinatpfanne");
    let view = await kitchen();
    assert.equal(view.step, de ? "Schritt 2 von 2" : "Step 2 of 2");
    assert.deepEqual(view.ingredients, ["200 g Babyspinat", "200 g Feta"]);
    assert.equal(view.idleHint, false);
    assert.equal(await inside(() => panel.shadowRoot.getElementById("title").textContent), de ? "Kochen" : "Cooking");

    // When the Smart stops, the page says so and links back to the recipes.
    await inside(() => setState("unavailable"));
    view = await kitchen();
    assert.equal(view.idleHint, true);
    assert.equal(await inside(() => panel.shadowRoot.getElementById("back").getAttribute("href")), "/mc-recipes");
    await page.screenshot({path: path.join(process.env.SCREENSHOT_DIR || require("node:os").tmpdir(), `cooking-page-${language}.png`)});
  });
}
