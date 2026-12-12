// Tapping a dish in the recipe list folds out its ingredients (own recipes and catalogue recipes).
// Run with Playwright available to Node (see tools/browser_tests.sh); CHROME_FOR_TESTING is optional.
const assert = require("node:assert/strict");
const path = require("node:path");
const { test } = require("node:test");
const { chromium } = require("playwright");

for (const language of ["en", "de"]) {
  test("recipe ingredients: " + language, async t => {
    const de = language === "de";
    const browser = await chromium.launch({executablePath: process.env.CHROME_FOR_TESTING});
    t.after(() => browser.close());
    const page = await browser.newPage({viewport: {width: 390, height: 800}});
    page.setDefaultTimeout(15000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.host !== "panel.test") return route.abort();
      if (["/recipes.js", "/kitchen.js", "/cover.js"].includes(url.pathname)) {
        return route.fulfill({path: path.join(__dirname, "../custom_components/monsieur_cuisine_cloud/www", url.pathname),
          contentType: "text/javascript"});
      }
      return route.fulfill({contentType: "text/html",
        body: '<mc-recipe-panel></mc-recipe-panel><script type="module" src="/recipes.js"></script>'});
    });
    await page.goto("https://panel.test/mc-recipes");
    await page.evaluate(() => customElements.whenDefined("mc-recipe-panel"));
    await page.evaluate(lang => {
      window.calls = [];
      window.ha = {language: lang, user: {id: "u"}, states: {}, callWS: async req => {
        calls.push(req);
        if (req.action === "accounts") return [{id: "A", name: "CY", write: true, devices: [], shopping_list: "todo.kuche"}];
        if (req.action === "shopping_add") return {local: {added: 5, updated: 0, unchanged: 0}};
        if (req.action === "search") return {items: [
          {id: 3, title: "Käse-Lauch-Suppe", status: "private-publish", source: "own"},
          {id: 12, title: "Kartoffelpuffer", source: "catalog"},
          {id: 13, title: "Leere Suppe", source: "catalog"}], total: 3};
        if (req.action === "recipe_get") return {options: {difficulties: [], categories: [], units: []}, editable: true,
          groups: [{name: "", ingredients: [{amount: "400", unit: "g", name: "Lauch"}, {amount: "2", unit: "", name: "Zwiebeln"}]}],
          steps: [], title: "Käse-Lauch-Suppe", servings: 4};
        if (req.action === "catalog_get") {
          if (req.recipe_id === 13) return {ingredients: []};
          return {servings: 4, ingredients: ["1000 g Kartoffeln", "30 g Speisestärke"],
            ingredient_rows: [{amount: "1000", unit: "g", name: "Kartoffeln"}, {amount: "30", unit: "g", name: "Speisestärke"}]};
        }
        if (req.action === "lists") return [];
        if (req.action === "list_memberships") return {};
        return {};
      }};
      document.querySelector("mc-recipe-panel").hass = ha;
    }, language);
    const el = id => page.locator("#" + id);
    await el("find").waitFor();
    await el("query").fill("");
    await el("find").locator("button").click();
    const open = async name => {
      await el("items").getByRole("button", {name: new RegExp(name)}).click();
      await el("recipeIngredients").waitFor();
    };
    const lines = () => el("recipeIngredientList").locator("li").allTextContents();

    // Own recipe: folded until asked, then its amounts in the editor's form.
    await open("Käse-Lauch-Suppe");
    assert.equal(await el("recipeIngredients").evaluate(d => d.open), false);
    assert.equal(await page.evaluate(() => calls.some(c => c.action === "recipe_get")), false, "nothing is fetched before it is opened");
    await el("recipeIngredients").locator("summary").click();
    await page.waitForFunction(() => document.querySelector("mc-recipe-panel").shadowRoot.querySelectorAll("#recipeIngredientList li").length === 2);
    assert.deepEqual(await lines(), ["400 g Lauch", "2 Zwiebeln"]);

    // + and − change the servings and every amount follows.
    const servings = () => el("servingsNow").textContent();
    assert.equal(await servings(), "4");
    await el("servingsMore").click();
    await el("servingsMore").click();
    assert.equal(await servings(), "6");
    assert.deepEqual(await lines(), ["600 g Lauch", "3 Zwiebeln"]);
    for (let i = 0; i < 3; i++) await el("servingsLess").click();
    assert.equal(await servings(), "3");
    assert.deepEqual(await lines(), ["300 g Lauch", de ? "1,5 Zwiebeln" : "1.5 Zwiebeln"]);
    for (let i = 0; i < 2; i++) await el("servingsLess").click();
    assert.equal(await servings(), "1");
    assert.equal(await el("servingsLess").isDisabled(), true);

    // The button puts the dish on the chosen shopping list, for the servings shown.
    await el("servingsMore").click();
    await el("servingsMore").click();
    await el("servingsMore").click();
    await el("addShopping").click();
    await page.waitForFunction(() => calls.some(c => c.action === "shopping_add"));
    const added = await page.evaluate(() => calls.find(c => c.action === "shopping_add"));
    assert.deepEqual([added.recipe_ids, added.targets, added.servings, added.account], [[3], ["local"], 4, "A"]);
    assert.match(await el("message").innerText(), de ? /Einkaufsliste gesetzt · 4 Portionen/ : /Put on the shopping list · 4 servings/);

    // Catalogue recipe: plain lines; another selection starts folded and loads its own list.
    await open("Kartoffelpuffer");
    assert.equal(await el("recipeIngredients").evaluate(d => d.open), false);
    await el("recipeIngredients").locator("summary").click();
    await page.waitForFunction(() => document.querySelector("mc-recipe-panel").shadowRoot.querySelectorAll("#recipeIngredientList li").length === 2);
    assert.deepEqual(await lines(), ["1000 g Kartoffeln", "30 g Speisestärke"]);
    assert.equal(await servings(), "4");
    await el("servingsMore").click();
    assert.deepEqual(await lines(), ["1250 g Kartoffeln", "37,5 g Speisestärke".replace(",", de ? "," : ".")]);

    // A recipe without ingredient lines says so.
    await open("Leere Suppe");
    await el("recipeIngredients").locator("summary").click();
    await page.waitForFunction(() => document.querySelector("mc-recipe-panel").shadowRoot.querySelector("#recipeIngredientList li")?.textContent.length > 10);
    assert.deepEqual(await lines(), [de ? "Für dieses Rezept sind keine Zutaten angegeben." : "No ingredients listed for this recipe."]);
    assert.equal(await el("servingsRow").isVisible(), false);
    await page.screenshot({path: path.join(process.env.SCREENSHOT_DIR || require("node:os").tmpdir(), `recipe-ingredients-${language}.png`)});
  });
}
