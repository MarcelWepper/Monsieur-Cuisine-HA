// Playwright UI tests for Resteküche (pantry matching + add missing), 1-Tap AI Remix, and Photo-to-Recipe scan.
const assert = require("node:assert/strict");
const path = require("node:path");
const { test } = require("node:test");
const { chromium } = require("playwright");

for (const language of ["en", "de"]) {
  test("pantry match, add missing, remix with bot, and photo scan: " + language, async t => {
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
      window.ha = {
        language: lang,
        user: {id: "u-1"},
        states: {"conversation.koch": {entity_id: "conversation.koch", state: "unknown", attributes: {friendly_name: "Koch"}}},
        callWS: async req => {
          calls.push(req);
          if (req.type === "conversation/agent/list") return {agents: [{id: "conversation.koch", name: "Koch"}]};
          if (req.action === "accounts") return [{id: "A", name: "DE", write: true, admin: true, devices: [], shopping_list: "todo.bring", chat_agent: "conversation.koch"}];
          if (req.action === "search") return {items: [{id: 10, title: "Spinat-Feta-Orzo", status: "private-publish", source: "own"}], total: 1};
          if (req.action === "lists") return [];
          if (req.action === "list_memberships") return {};
          if (req.action === "pantry_match") return {
            indexed: 1, total: 1, have: ["spinat", "feta"],
            matches: [{
              id: 10, title: "Spinat-Feta-Orzo", source: "own", matched_count: 2, total_count: 3, ratio: 0.67,
              matched: ["Babyspinat", "Feta"],
              missing: [{name: "Orzo", amount: "250", unit: "g", label: "250 g Orzo"}],
            }],
          };
          if (req.action === "pantry_add_missing") return {added: 1, updated: 0, unchanged: 0};
          if (req.action === "recipe_note_get") return {note: "Extra Knoblauch", rating: 4};
          if (req.action === "recipe_note_set") return {note: req.note, rating: req.rating};
          if (req.action === "chats") return [];
          if (req.action === "skills_list") return {skills: []};
          if (req.action === "chat_send") return {
            id: "c-1", title: "Remix", agent_id: "conversation.koch", updated: Date.now() / 1000,
            messages: [{role: "user", text: req.text}, {role: "assistant", text: "Hier ist deine Variante!"}],
          };
          if (req.action === "recipe_new") return {
            serving_unit: "Portionen",
            options: {difficulties: [{id: 1, name: "Leicht"}, {id: 99, name: "Mittel"}], categories: [], units: ["g", "El", "Tl"]},
          };
          if (req.action === "recipe_from_photo") return {
            recipe: {
              title: "Omas Tomatensuppe", description: "Cremig", servings: 4, serving_unit: "Portionen",
              preparation_min: 10, ready_in_min: 25, complexity_id: 99, category_ids: [],
              groups: [{name: "Zutaten", ingredients: [{amount: "500", unit: "g", name: "Tomaten"}]}],
              steps: [{title: "Kochen", description: "15 Min. kochen.", setting: null}],
            },
            warnings: [],
          };
          return {};
        },
      };
      document.querySelector("mc-recipe-panel").hass = ha;
    }, language);

    const el = id => page.locator("#" + id);
    await el("pantryBox").waitFor();
    await page.waitForFunction(() => !document.querySelector("mc-recipe-panel").shadowRoot.getElementById("controls").disabled);
    assert.equal(await page.locator("h1").textContent(), "Monsieur Cooking");

    // 1. Resteküche: open box, search ingredients, verify match + add missing
    await el("pantryBox").locator("summary").click();
    await el("pantryInput").fill("Spinat, Feta");
    await el("pantryGo").click();
    await page.waitForFunction(() => calls.some(c => c.action === "pantry_match"));
    const card = el("items").getByRole("button", {name: /Spinat-Feta-Orzo.*2\/3.*Orzo/});
    await card.waitFor();

    // Verify no horizontal overflow on 390px mobile
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    assert.equal(overflow, false, "no horizontal overflow on 390px mobile");

    await card.click();
    await el("pantryAddMissing").waitFor();
    await el("pantryAddMissing").click();
    await page.waitForFunction(() => calls.some(c => c.action === "pantry_add_missing"));
    const addCall = await page.evaluate(() => calls.find(c => c.action === "pantry_add_missing"));
    assert.equal(addCall.recipe_id, 10);
    assert.equal(addCall.missing[0].name, "Orzo");

    // 1b. Personal notes & rating (v2.0)
    await el("noteBox").locator("summary").click();
    await page.waitForFunction(() => calls.some(c => c.action === "recipe_note_get"));
    await el("noteStars").locator('[data-star="5"]').click();
    await el("noteText").fill("17 Min., perfekt!");
    await el("noteSave").click();
    await page.waitForFunction(() => calls.some(c => c.action === "recipe_note_set"));
    const noteCall = await page.evaluate(() => calls.find(c => c.action === "recipe_note_set"));
    assert.equal(noteCall.rating, 5);
    assert.equal(noteCall.note, "17 Min., perfekt!");

    // 2. 1-Tap Remix with Bot using fridge ingredients
    await el("remixBox").locator("summary").click();
    await el("remixChips").locator('[data-remix="fridge"]').click();
    await page.waitForFunction(() => calls.some(c => c.action === "chat_send"));
    const chatCall = await page.evaluate(() => calls.find(c => c.action === "chat_send"));
    assert.match(chatCall.text, /Spinat-Feta-Orzo/);
    assert.match(chatCall.text, /Spinat, Feta/);

    // 3. Photo-to-Recipe scan inside New Recipe editor
    await el("views").locator('[data-page="title"]').click();
    await el("newRecipe").click();
    await el("scanPhotoInput").waitFor({state: "attached"});
    // Tiny valid 1x1 PNG buffer
    const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
    await el("scanPhotoInput").setInputFiles({name: "cookbook.png", mimeType: "image/png", buffer: png});
    await page.waitForFunction(() => calls.some(c => c.action === "recipe_from_photo"));
    const titleVal = await page.locator('#editor input[data-key="title"]').inputValue();
    assert.equal(titleVal, "Omas Tomatensuppe");
  });
}
