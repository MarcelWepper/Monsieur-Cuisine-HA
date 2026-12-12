// The kitchen status card: browsing steps while the Smart cooks, step settings, and coming back.
// Run with Playwright available to Node (see tools/browser_tests.sh); CHROME_FOR_TESTING is optional.
const assert = require("node:assert/strict");
const path = require("node:path");
const { test } = require("node:test");
const { chromium } = require("playwright");

const STEPS = [
  {text: "2 halbierte Zwiebeln zugeben.", mode: null},
  {text: "Zwiebeln zerkleinern", mode: "customized", time: 5, speed: 5, temperature: 0, reverse: false},
  {text: "2 EL Öl zugeben.", mode: null},
  {text: "Hack anbraten", mode: "roasting", time: 420, temperature: 130},
  {text: "400 g Gemüsebrühe einwiegen.", mode: "scale", weight: 400},
];

for (const language of ["en", "de"]) {
  test("kitchen card step browsing: " + language, async t => {
    const de = language === "de";
    const browser = await chromium.launch({executablePath: process.env.CHROME_FOR_TESTING});
    t.after(() => browser.close());
    const page = await browser.newPage({viewport: {width: 390, height: 800}});
    page.setDefaultTimeout(15000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.host !== "card.test") return route.abort();
      if (url.pathname === "/kitchen.js") {
        return route.fulfill({path: path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www/kitchen.js"),
          contentType: "text/javascript"});
      }
      return route.fulfill({contentType: "text/html",
        body: '<mc-kitchen-view id="card"></mc-kitchen-view><script type="module" src="/kitchen.js"></script>'});
    });
    await page.goto("http://card.test/");
    await page.evaluate(() => customElements.whenDefined("mc-kitchen-view"));

    // The Smart is on step 4 (roasting) of 5.
    const show = (step, extra = {}) => page.evaluate(([lang, steps, step, extra]) => {
      const state = {state: "running", attributes: {recipe: "Käse-Lauch-Suppe", step, steps: steps.length,
        instruction: steps[step - 1].text, all_steps: steps, remaining_seconds: 125, ...extra}};
      document.getElementById("card").view = {hass: {language: lang, states: {"sensor.kitchen": state}},
        entity: "sensor.kitchen", diagnostic: null};
    }, [language, STEPS, step, extra]);
    const text = id => page.evaluate(id => {
      const element = document.getElementById("card").shadowRoot.getElementById(id);
      return element.hidden ? null : element.textContent;
    }, id);
    const click = id => page.evaluate(id => document.getElementById("card").shadowRoot.getElementById(id).click(), id);
    const disabled = id => page.evaluate(id => document.getElementById("card").shadowRoot.getElementById(id).disabled, id);

    // All ingredients stay one tap away in every step, folded until asked for.
    await show(4, {ingredients: [{amount: "200", unit: "g", name: "Babyspinat"}, {amount: "200", unit: "g", name: "Feta"},
      {amount: "2", unit: "", name: "Zwiebeln"}]});
    assert.equal(await text("ingredientsTitle"), (de ? "Zutaten (3)" : "Ingredients (3)"));
    assert.equal(await page.evaluate(() => document.getElementById("card").shadowRoot.getElementById("ingredients").open), false);
    await page.evaluate(() => { document.getElementById("card").shadowRoot.getElementById("ingredients").open = true; });
    assert.deepEqual(await page.evaluate(() => [...document.getElementById("card").shadowRoot.querySelectorAll("#ingredientList li")]
      .map(li => li.textContent)), ["200 g Babyspinat", "200 g Feta", "2 Zwiebeln"]);
    await show(5, {ingredients: [{amount: "200", unit: "g", name: "Babyspinat"}, {amount: "200", unit: "g", name: "Feta"},
      {amount: "2", unit: "", name: "Zwiebeln"}]});
    assert.equal(await page.evaluate(() => document.getElementById("card").shadowRoot.getElementById("ingredients").open), true,
      "the list stays open when the Smart moves to the next step");
    await show(4);
    assert.equal(await page.evaluate(() => document.getElementById("card").shadowRoot.getElementById("ingredients").hidden), true);
    assert.equal(await text("step"), (de ? "Schritt 4 von 5" : "Step 4 of 5"));
    assert.equal(await text("instruction"), "Hack anbraten");
    assert.equal(await text("setting"), (de ? "Anbraten · 7:00 min · 130 °C" : "Roast · 7:00 min · 130 °C"));
    assert.equal(await text("timer"), (de ? "Restzeit 2:05" : "Remaining 2:05"));
    assert.equal(await text("now"), null);

    // Back two steps: the text step before it, then the chopping step with its settings.
    await click("back");
    assert.equal(await text("instruction"), "2 EL Öl zugeben.");
    assert.equal(await text("setting"), null);
    assert.equal(await text("now"), (de ? "Zurück zu Schritt 4" : "Back to step 4"));
    await click("back");
    assert.match(await text("setting"), /0:05 min/);
    await click("back");
    assert.equal(await text("step"), (de ? "Schritt 1 von 5" : "Step 1 of 5"));
    assert.equal(await disabled("back"), true);

    // Back to the current step, then ahead to the last one.
    await click("now");
    assert.equal(await text("instruction"), "Hack anbraten");
    await click("next");
    assert.equal(await text("setting"), (de ? "Waage 400 g" : "Scale 400 g"));
    assert.equal(await disabled("next"), true);

    // When the Smart moves on, the card follows it.
    await show(5, {remaining_seconds: null});
    assert.equal(await text("now"), null);
    assert.equal(await text("step"), (de ? "Schritt 5 von 5" : "Step 5 of 5"));
    await page.screenshot({path: path.join(process.env.SCREENSHOT_DIR || require("node:os").tmpdir(),
      `kitchen-card-${language}.png`)});
  });
}
